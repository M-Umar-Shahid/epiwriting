"""
Script to load CSV data into Supabase with vector embeddings.

This script:
1. Reads the CSV file
2. For each row, creates a text representation
3. Generates embeddings using OpenAI (text-embedding-3-large, 256 dimensions)
4. Inserts records into Supabase with embeddings

Usage:
    python load_data.py --data-type hospitalizations
    python load_data.py --data-type outpatients
    python load_data.py --data-type outpatients_drug_distribution
    python load_data.py --data-type out_specialty
    python load_data.py --data-type ans_hospitalizations
"""

import os
import sys
import argparse
import pandas as pd
from openai import OpenAI
from supabase import create_client, Client
from dotenv import load_dotenv
from tqdm import tqdm
import time
from typing import List, Dict, Any
import unicodedata

# Load environment variables
load_dotenv()

# Configuration
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
EMBEDDING_MODEL = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-large")
EMBEDDING_DIMENSION = int(os.getenv("OPENAI_EMBEDDING_DIMENSION", "256"))
BATCH_SIZE = 200  # Process embeddings in batches to avoid rate limits

# Get the directory where this script is located
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
# Backwards-compatible default data dir (Crohn's). Can be overridden via CLI.
DEFAULT_DATA_SUBDIR = os.getenv("DATA_SUBDIR", "Crohn_s disease")
DATA_BASE_DIR = os.getenv("DATA_DIR_BASE", os.path.join(PROJECT_ROOT, "data"))

# Validate environment variables
if not OPENAI_API_KEY:
    raise ValueError("OPENAI_API_KEY environment variable is not set")
if not SUPABASE_URL:
    raise ValueError("SUPABASE_URL environment variable is not set")
if not SUPABASE_KEY:
    raise ValueError("SUPABASE_KEY environment variable is not set")

# Initialize clients
openai_client = OpenAI(api_key=OPENAI_API_KEY)
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# Utilities to support multiple diseases (table prefixing and data-dir selection)
def normalize_disease_name(disease_name: str) -> str:
    """
    Normalize disease name for table prefixing.
    Examples:
      "Crohn's Disease" -> "crohns"
      "Hepatitis B" -> "hepatitis_b"
      "Breast Cancer" -> "breast_cancer"
      "Asthma" -> "asthma"
    """
    if not disease_name:
        return ""
    name = disease_name.lower().strip()
    name = name.replace("'", "")
    for suffix in [" disease", " cancer", " disorder", " syndrome", " condition"]:
        if name.endswith(suffix):
            name = name[: -len(suffix)].strip()
    name = name.replace(" ", "_").replace("-", "_")
    while "__" in name:
        name = name.replace("__", "_")
    return name.strip("_")


def table_name_for(data_type: str, disease_prefix: str, table_suffix: str) -> str:
    """Build table name: {disease_prefix}_{table_suffix}"""
    return f"{disease_prefix}_{table_suffix}"


# Data type configurations (table_suffix is combined with disease prefix at runtime)
DATA_TYPE_CONFIGS = {
    'hospitalizations': {
        'table_suffix': 'hospitalizations',
        'csv_file': 'EW Hospitalizations - Doença de Alzheimer.csv',
        'embedding_column': 'procedure_embedding',
        'field_mapping': {
            'Year': {'db_field': 'year', 'type': 'int'},
            'Month': {'db_field': 'month', 'type': 'text'},
            'Region': {'db_field': 'region', 'type': 'text'},
            'State': {'db_field': 'state', 'type': 'text'},
            'Main Procedure': {'db_field': 'main_procedure', 'type': 'text'},
            'Number of hospitalizations': {'db_field': 'hospitalizations', 'type': 'int'},
            'Number of Patients': {'db_field': 'patients', 'type': 'int'},
            'Average Age': {'db_field': 'avg_age', 'type': 'float'},
            'Average Stay': {'db_field': 'avg_stay', 'type': 'float'},
            'Average Hospitalization Amount': {'db_field': 'avg_hosp_amount', 'type': 'float'},
            'Avergage ICU Amount': {'db_field': 'avg_icu_amount', 'type': 'float'},
            'Number of Deaths': {'db_field': 'deaths', 'type': 'float'},
            'Number of Readmissions': {'db_field': 'readmissions', 'type': 'int'},
        }
    },
    'outpatients': {
        'table_suffix': 'outpatients',
        'csv_file': 'EW Outpatients - Doença de Alzheimer.csv',
        'embedding_column': 'procedure_embedding',
        'field_mapping': {
            'Year': {'db_field': 'year', 'type': 'int'},
            'Month': {'db_field': 'month', 'type': 'text'},
            'Region': {'db_field': 'region', 'type': 'text'},
            'State': {'db_field': 'state', 'type': 'text'},
            'ICD Description': {'db_field': 'icd_description', 'type': 'text'},
            'Gender': {'db_field': 'gender', 'type': 'text'},
            'Procedure': {'db_field': 'procedure', 'type': 'text'},
            'Number of Patients': {'db_field': 'patients', 'type': 'int'},
            'Number of New Patients': {'db_field': 'new_patients', 'type': 'int'},
            'Number of Procedures': {'db_field': 'procedures', 'type': 'int'},
            'Average Age': {'db_field': 'avg_age', 'type': 'float'},
            'Approved Value': {'db_field': 'approved_value', 'type': 'float'},
        }
    },
    'outpatients_drug_distribution': {
        'table_suffix': 'outpatients_drug_distribution',
        'csv_file': 'EW Outpatients Drug Distribution - Doença de Alzheimer.csv',
        'embedding_column': 'procedure_embedding',
        'field_mapping': {
            'Year': {'db_field': 'year', 'type': 'int'},
            'Month': {'db_field': 'month', 'type': 'text'},
            'Region': {'db_field': 'region', 'type': 'text'},
            'State': {'db_field': 'state', 'type': 'text'},
            'ICD Description': {'db_field': 'icd_description', 'type': 'text'},
            'Drug': {'db_field': 'drug', 'type': 'text'},
            'SKU': {'db_field': 'sku', 'type': 'text'},
            'Gender': {'db_field': 'gender', 'type': 'text'},
            'Number of Patients': {'db_field': 'patients', 'type': 'int'},
            'Dispensed Units': {'db_field': 'dispensed_units', 'type': 'float'},
        }
    },
    'out_specialty': {
        'table_suffix': 'out_specialty',
        'csv_file': 'EW Out Specialty - Doença de Alzheimer.csv',
        'embedding_column': 'procedure_embedding',
        'field_mapping': {
            'Year': {'db_field': 'year', 'type': 'int'},
            'Month': {'db_field': 'month', 'type': 'text'},
            'Region': {'db_field': 'region', 'type': 'text'},
            'State': {'db_field': 'state', 'type': 'text'},
            'ICD Description': {'db_field': 'icd_description', 'type': 'text'},
            'Gender': {'db_field': 'gender', 'type': 'text'},
            'Specialty': {'db_field': 'specialty', 'type': 'text'},
            'Number of Patients': {'db_field': 'patients', 'type': 'int'},
            'Number of New Patients': {'db_field': 'new_patients', 'type': 'int'},
            'Number of Procedures': {'db_field': 'procedures', 'type': 'int'},
            'Average Age': {'db_field': 'avg_age', 'type': 'float'},
        }
    },
    'ans_hospitalizations': {
        'table_suffix': 'ans_hospitalizations',
        'csv_file': 'EW ANS Hospitalizations - Doença de Alzheimer.csv',
        'embedding_column': 'procedure_embedding',
        'field_mapping': {
            'Year': {'db_field': 'year', 'type': 'int'},
            'Month': {'db_field': 'month', 'type': 'text'},
            'Region': {'db_field': 'region', 'type': 'text'},
            'State': {'db_field': 'state', 'type': 'text'},
            'City': {'db_field': 'city', 'type': 'text'},
            'ICD Description': {'db_field': 'icd_description', 'type': 'text'},
            'Number of Hospitalizations': {'db_field': 'hospitalizations', 'type': 'int'},
            'Number of Procedures': {'db_field': 'procedures', 'type': 'int'},
            'Average Hospitalization Amount': {'db_field': 'avg_hosp_amount', 'type': 'float'},
        }
    }
}


def normalize_text(text: str) -> str:
    """
    Normalize text by:
    1. Converting to lowercase
    2. Removing diacritics/accents (e.g., "São Paulo" → "sao paulo", "Ubiratã" → "ubirata")
    3. Stripping whitespace
    
    This ensures consistent storage and querying regardless of case or accent variations.
    """
    if pd.isna(text) or text is None:
        return ""
    
    # Convert to string and strip
    text = str(text).strip()
    if not text:
        return ""
    
    # Normalize Unicode to NFD (decomposed form) to separate base characters from diacritics
    text = unicodedata.normalize('NFD', text)
    
    # Remove diacritics (combining characters) and keep only base characters
    text = ''.join(char for char in text if unicodedata.category(char) != 'Mn')
    
    # Convert to lowercase
    text = text.lower()
    
    # Strip again after normalization
    return text.strip()


def normalize_value(value: Any, field_type: str) -> Any:
    """
    Normalize a value based on its field type.
    - Text fields: normalized (lowercase, no diacritics)
    - Numeric fields: kept as-is (with proper type conversion)
    """
    if field_type == 'text':
        # Strip quotes and normalize text
        if pd.isna(value) or value is None:
            return ""
        text = str(value).strip('"').strip()
        return normalize_text(text)
    elif field_type == 'int':
        return None if pd.isna(value) else int(value)
    elif field_type == 'float':
        return None if pd.isna(value) else float(value)
    else:
        return value


def create_text_representation(row: pd.Series, field_mapping: Dict[str, Dict[str, Any]]) -> str:
    """
    Create a text representation of a row for embedding.
    Includes all relevant information about the record.
    Text fields are automatically normalized (lowercase, no diacritics) for consistency.
    """
    text_parts = []
    for csv_col, mapping in field_mapping.items():
        if csv_col in row:
            value = row[csv_col]
            field_type = mapping['type']
            
            if field_type == 'text':
                # Normalize text fields
                normalized_value = normalize_value(value, 'text')
                text_parts.append(f"{csv_col}: {normalized_value}")
            else:
                # Keep numeric fields as-is
                text_parts.append(f"{csv_col}: {value}")
    
    return ". ".join(text_parts)


def generate_embeddings(texts: List[str]) -> List[List[float]]:
    """
    Generate embeddings for a batch of texts using OpenAI.
    """
    try:
        response = openai_client.embeddings.create(
            model=EMBEDDING_MODEL,
            dimensions=EMBEDDING_DIMENSION,
            input=texts
        )
        return [item.embedding for item in response.data]
    except Exception as e:
        print(f"Error generating embeddings: {e}")
        raise


def prepare_record(
    row: pd.Series, 
    embedding: List[float], 
    text_representation: str,
    field_mapping: Dict[str, Dict[str, Any]],
    embedding_column: str
) -> Dict[str, Any]:
    """
    Prepare a record for insertion into Supabase.
    Automatically normalizes all text fields (lowercase, no diacritics) and keeps numeric fields as-is.
    This generic approach ensures all text fields are normalized without explicitly listing each one.
    
    Args:
        row: Pandas Series with CSV row data
        embedding: Vector embedding for semantic search
        text_representation: Full text representation of all fields (same format used for embedding)
        field_mapping: Field mapping configuration for this data type
        embedding_column: Name of the embedding column in the database
    """
    record = {}
    
    # Process all fields from field_mapping
    for csv_col, mapping in field_mapping.items():
        if csv_col in row:
            db_field = mapping['db_field']
            field_type = mapping['type']
            
            # Automatically normalize based on field type
            record[db_field] = normalize_value(row[csv_col], field_type)
    
    # Add text representation (for semantic queries and OpenAI analysis)
    record["text_representation"] = text_representation
    
    # Add embedding (not from CSV) - use the appropriate column name for this data type
    record[embedding_column] = embedding
    
    return record


def load_data(data_type: str, disease: str, data_dir: str, clear_table: bool = False):
    """
    Main function to load CSV data into Supabase with embeddings.
    
    Args:
        data_type: Type of data to load (e.g., 'hospitalizations', 'outpatients', etc.)
        clear_table: If True, clear the table before inserting new data
    """
    # Get configuration for this data type
    if data_type not in DATA_TYPE_CONFIGS:
        available_types = ', '.join(DATA_TYPE_CONFIGS.keys())
        raise ValueError(f"Unknown data type: {data_type}. Available types: {available_types}")
    
    config = DATA_TYPE_CONFIGS[data_type]
    disease_prefix = normalize_disease_name(disease)
    if not disease_prefix:
        raise ValueError("Disease name could not be normalized. Please provide a valid disease.")

    table_name = table_name_for(data_type, disease_prefix, config['table_suffix'])
    csv_file = config['csv_file']
    field_mapping = config['field_mapping']
    embedding_column = config['embedding_column']
    
    # Construct CSV file path
    csv_file_path = os.path.join(data_dir, csv_file)
    
    if not os.path.exists(csv_file_path):
        raise FileNotFoundError(f"CSV file not found: {csv_file_path}")
    
    print(f"Loading CSV file: {csv_file}")
    df = pd.read_csv(csv_file_path, sep=';', encoding='utf-8')
    print(f"Loaded {len(df)} records from CSV")
    
    # Validate required columns exist
    required_columns = list(field_mapping.keys())
    missing_columns = [col for col in required_columns if col not in df.columns]
    if missing_columns:
        print(f"⚠️  Warning: Missing columns: {missing_columns}")
        print(f"Available columns: {list(df.columns)}")
        raise ValueError(f"CSV file is missing required columns: {missing_columns}")
    
    # Check if table is empty or if we should clear it first
    print(f"\nChecking existing records in table '{table_name}'...")
    existing_count = supabase.table(table_name).select("id", count="exact").execute()
    if existing_count.count and existing_count.count > 0:
        if clear_table:
            print(f"Clearing {existing_count.count} existing records...")
            supabase.table(table_name).delete().neq("id", 0).execute()
            print("Table cleared.")
        else:
            response = input(f"\nFound {existing_count.count} existing records. Clear table before inserting? (y/n): ")
            if response.lower() == 'y':
                print("Clearing existing records...")
                supabase.table(table_name).delete().neq("id", 0).execute()
                print("Table cleared.")
    
    print("\nProcessing records and generating embeddings...")
    
    # Process in batches
    total_records = len(df)
    inserted_count = 0
    failed_count = 0
    
    for i in tqdm(range(0, total_records, BATCH_SIZE), desc="Processing batches"):
        batch_df = df.iloc[i:i+BATCH_SIZE]
        
        # Create text representations for the batch
        texts = [create_text_representation(row, field_mapping) for _, row in batch_df.iterrows()]
        
        # Generate embeddings for the batch
        try:
            embeddings = generate_embeddings(texts)
        except Exception as e:
            print(f"\nError generating embeddings for batch {i//BATCH_SIZE + 1}: {e}")
            failed_count += len(batch_df)
            continue
        
        # Prepare records for insertion
        records = []
        for idx, (_, row) in enumerate(batch_df.iterrows()):
            try:
                # Create text representation for this record (same as used for embedding)
                text_repr = create_text_representation(row, field_mapping)
                # Prepare record with embedding and text representation
                record = prepare_record(row, embeddings[idx], text_repr, field_mapping, embedding_column)
                records.append(record)
            except Exception as e:
                print(f"\nError preparing record at index {i + idx}: {e}")
                failed_count += 1
                continue
        
        # Insert records into Supabase
        if records:
            try:
                # Insert in smaller chunks to avoid payload size issues
                chunk_size = 100
                for j in range(0, len(records), chunk_size):
                    chunk = records[j:j+chunk_size]
                    result = supabase.table(table_name).insert(chunk).execute()
                    inserted_count += len(chunk)
            except Exception as e:
                print(f"\nError inserting batch {i//BATCH_SIZE + 1}: {e}")
                failed_count += len(records)
                continue
        
        # Small delay to avoid rate limiting
        time.sleep(0.1)
    
    print(f"\n✅ Completed!")
    print(f"   Data type: {data_type}")
    print(f"   Table: {table_name}")
    print(f"   Inserted: {inserted_count} records")
    print(f"   Failed: {failed_count} records")
    print(f"   Total processed: {total_records} records")


def main():
    """Main entry point with command-line argument parsing."""
    parser = argparse.ArgumentParser(
        description='Load disease-specific CSV data into Supabase with vector embeddings',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python load_data.py --data-type hospitalizations --disease "Crohn's Disease"
  python load_data.py --data-type outpatients --disease Asthma --data-dir "./data/Asthma"
  python load_data.py --data-type outpatients_drug_distribution --clear-table

Available data types:
  - hospitalizations
  - outpatients
  - outpatients_drug_distribution
  - out_specialty
  - ans_hospitalizations
        """
    )
    
    parser.add_argument(
        '--data-type',
        type=str,
        required=True,
        choices=list(DATA_TYPE_CONFIGS.keys()),
        help='Type of data to load'
    )
    
    parser.add_argument(
        '--disease',
        type=str,
        default="Crohn's Disease",
        help="Disease name for table prefixing (e.g., \"Crohn's Disease\", \"Asthma\")"
    )
    
    parser.add_argument(
        '--data-dir',
        type=str,
        default=None,
        help='Path to directory containing the CSVs for this disease (defaults to data/<disease>)'
    )
    
    parser.add_argument(
        '--clear-table',
        action='store_true',
        help='Clear the table before inserting new data (skips confirmation prompt)'
    )
    
    parser.add_argument(
        '--list-types',
        action='store_true',
        help='List all available data types and exit'
    )
    
    args = parser.parse_args()
    
    # Resolve data directory: keep Crohn's default for backward compatibility, otherwise use disease name
    if args.data_dir:
        data_dir = args.data_dir
    else:
        disease_prefix = normalize_disease_name(args.disease)
        if disease_prefix == "crohns":
            data_dir = os.path.join(DATA_BASE_DIR, DEFAULT_DATA_SUBDIR)
        else:
            # Try to use the raw disease string as folder name by default
            data_dir = os.path.join(DATA_BASE_DIR, args.disease.replace(" ", "_"))

    if args.list_types:
        print("Available data types:")
        for data_type, config in DATA_TYPE_CONFIGS.items():
            disease_prefix = normalize_disease_name(args.disease)
            table_name = table_name_for(data_type, disease_prefix, config['table_suffix'])
            print(f"  - {data_type}: {table_name} ({config['csv_file']})")
        return
    
    try:
        load_data(
            args.data_type,
            disease=args.disease,
            data_dir=data_dir,
            clear_table=args.clear_table
        )
    except KeyboardInterrupt:
        print("\n\n⚠️  Process interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
