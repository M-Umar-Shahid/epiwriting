"""
Script to load CSV data into Supabase with vector embeddings.

This script:
1. Reads the CSV file
2. For each row, creates a text representation
3. Generates embeddings using OpenAI (text-embedding-3-large, 256 dimensions)
4. Inserts records into Supabase with embeddings
"""

import os
import sys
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

# Get the directory where this script is located
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
# Go up one level to project root, then to data folder
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
CSV_FILE_PATH = os.path.join(PROJECT_ROOT, "data", "Crohn_s disease", "EW Hospitalizations - Doença de Crohn.csv")
BATCH_SIZE = 100  # Process embeddings in batches to avoid rate limits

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

# Field mapping: CSV column name -> database field name
# Fields marked as text will be normalized (lowercase, no diacritics)
# Fields marked as numeric will be kept as-is
FIELD_MAPPING = {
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


def create_text_representation(row: pd.Series) -> str:
    """
    Create a text representation of a row for embedding.
    Includes all relevant information about the record.
    Text fields are automatically normalized (lowercase, no diacritics) for consistency.
    """
    text_parts = []
    for csv_col, mapping in FIELD_MAPPING.items():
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


def prepare_record(row: pd.Series, embedding: List[float], text_representation: str) -> Dict[str, Any]:
    """
    Prepare a record for insertion into Supabase.
    Automatically normalizes all text fields (lowercase, no diacritics) and keeps numeric fields as-is.
    This generic approach ensures all text fields are normalized without explicitly listing each one.
    
    Args:
        row: Pandas Series with CSV row data
        embedding: Vector embedding for semantic search
        text_representation: Full text representation of all fields (same format used for embedding)
    """
    record = {}
    
    # Process all fields from FIELD_MAPPING
    for csv_col, mapping in FIELD_MAPPING.items():
        if csv_col in row:
            db_field = mapping['db_field']
            field_type = mapping['type']
            
            # Automatically normalize based on field type
            record[db_field] = normalize_value(row[csv_col], field_type)
    
    # Add text representation (for semantic queries and OpenAI analysis)
    record["text_representation"] = text_representation
    
    # Add embedding (not from CSV)
    record["procedure_embedding"] = embedding
    
    return record


def load_data():
    """
    Main function to load CSV data into Supabase with embeddings.
    """
    print("Loading CSV file...")
    df = pd.read_csv(CSV_FILE_PATH, sep=';', encoding='utf-8')
    print(f"Loaded {len(df)} records from CSV")
    
    # Validate required columns exist (automatically from FIELD_MAPPING)
    required_columns = list(FIELD_MAPPING.keys())
    missing_columns = [col for col in required_columns if col not in df.columns]
    if missing_columns:
        print(f"⚠️  Warning: Missing columns: {missing_columns}")
        print(f"Available columns: {list(df.columns)}")
        raise ValueError(f"CSV file is missing required columns: {missing_columns}")
    
    # Check if table is empty or if we should clear it first
    print("\nChecking existing records...")
    existing_count = supabase.table("crohns_hospitalizations").select("id", count="exact").execute()
    if existing_count.count and existing_count.count > 0:
        response = input(f"\nFound {existing_count.count} existing records. Clear table before inserting? (y/n): ")
        if response.lower() == 'y':
            print("Clearing existing records...")
            supabase.table("crohns_hospitalizations").delete().neq("id", 0).execute()  # Delete all records
            print("Table cleared.")
    
    print("\nProcessing records and generating embeddings...")
    
    # Process in batches
    total_records = len(df)
    inserted_count = 0
    failed_count = 0
    
    for i in tqdm(range(0, total_records, BATCH_SIZE), desc="Processing batches"):
        batch_df = df.iloc[i:i+BATCH_SIZE]
        
        # Create text representations for the batch
        texts = [create_text_representation(row) for _, row in batch_df.iterrows()]
        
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
                text_repr = create_text_representation(row)
                # Prepare record with embedding and text representation
                record = prepare_record(row, embeddings[idx], text_repr)
                records.append(record)
            except Exception as e:
                print(f"\nError preparing record at index {i + idx}: {e}")
                failed_count += 1
                continue
        
        # Insert records into Supabase
        if records:
            try:
                # Insert in smaller chunks to avoid payload size issues
                chunk_size = 50
                for j in range(0, len(records), chunk_size):
                    chunk = records[j:j+chunk_size]
                    result = supabase.table("crohns_hospitalizations").insert(chunk).execute()
                    inserted_count += len(chunk)
            except Exception as e:
                print(f"\nError inserting batch {i//BATCH_SIZE + 1}: {e}")
                failed_count += len(records)
                continue
        
        # Small delay to avoid rate limiting
        time.sleep(0.1)
    
    print(f"\n✅ Completed!")
    print(f"   Inserted: {inserted_count} records")
    print(f"   Failed: {failed_count} records")
    print(f"   Total processed: {total_records} records")


if __name__ == "__main__":
    try:
        load_data()
    except KeyboardInterrupt:
        print("\n\n⚠️  Process interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error: {e}")
        sys.exit(1)

