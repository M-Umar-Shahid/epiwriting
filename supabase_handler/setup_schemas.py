"""
Script to create all database schemas in Supabase for a given disease.
Run this before loading data.

Usage:
    python setup_schemas.py                                    # Create all schemas (default disease: Crohn's)
    python setup_schemas.py --schema hospitalizations          # Create specific schema
    python setup_schemas.py --disease "Hepatitis B"            # Create all schemas for another disease
    python setup_schemas.py --list                             # List all available schemas (with dynamic table names)
"""

import os
import sys
import argparse
from dotenv import load_dotenv
import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

# Load environment variables
load_dotenv()

# Configuration
DB_CONNECTION_STRING = os.getenv("DATABASE_INSERTION_URL") 

# Schema files mapping
SCHEMA_FILES = {
    'hospitalizations': 'schemas/hospitalizations.sql',
    'outpatients': 'schemas/outpatients.sql',
    'outpatients_drug_distribution': 'schemas/outpatients_drug_distribution.sql',
    'out_specialty': 'schemas/out_specialty.sql',
    'ans_hospitalizations': 'schemas/ans_hospitalizations.sql',
}

# Base table suffixes for each schema (prefixed per disease)
TABLE_SUFFIXES = {
    'hospitalizations': 'hospitalizations',
    'outpatients': 'outpatients',
    'outpatients_drug_distribution': 'outpatients_drug_distribution',
    'out_specialty': 'out_specialty',
    'ans_hospitalizations': 'ans_hospitalizations',
}


def normalize_disease_name(disease_name: str) -> str:
    """
    Normalize disease name for table prefixing.
    Examples:
      "Crohn's Disease" -> "crohns"
      "Hepatitis B" -> "hepatitis_b"
      "Breast Cancer" -> "breast_cancer"
      "Alzheimer's Disease" or "Alzheimer_s disease" -> "alzheimer"
    """
    if not disease_name:
        return ""
    name = disease_name.lower().strip()
    # Remove apostrophes
    name = name.replace("'", "")
    # Remove common suffixes like "'s", "'", "disease", "cancer", etc.
    name = name.replace("'s", "").replace("'", "")
    # Remove common suffixes
    for suffix in [" disease", " cancer", " disorder", " syndrome", " condition"]:
        if name.endswith(suffix):
            name = name[: -len(suffix)].strip()
    # Replace spaces and hyphens with underscores
    name = name.replace(" ", "_").replace("-", "_")
    # Handle cases like "alzheimer_s" → "alzheimer"
    if name.endswith("_s"):
        name = name[:-2]
    # Collapse multiple underscores
    while "__" in name:
        name = name.replace("__", "_")
    return name.strip("_")


def table_name_for(schema_name: str, disease_prefix: str) -> str:
    """Build table name: {disease_prefix}_{suffix}"""
    suffix = TABLE_SUFFIXES.get(schema_name, schema_name)
    return f"{disease_prefix}_{suffix}"


def create_schema(schema_name: str, disease_prefix: str) -> bool:
    """
    Create a single schema in the database.
    
    Args:
        schema_name: Name of the schema to create
        disease_prefix: normalized disease prefix used for table names
        
    Returns:
        True if successful, False otherwise
    """
    if schema_name not in SCHEMA_FILES:
        print(f"❌ Unknown schema: {schema_name}")
        print(f"Available schemas: {', '.join(SCHEMA_FILES.keys())}")
        return False
    
    schema_file = SCHEMA_FILES[schema_name]
    table_name = table_name_for(schema_name, disease_prefix)
    
    # Get the directory where this script is located
    SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
    schema_path = os.path.join(SCRIPT_DIR, schema_file)
    
    if not os.path.exists(schema_path):
        print(f"❌ Schema file not found: {schema_path}")
        return False
    
    try:
        # Read schema SQL
        with open(schema_path, 'r', encoding='utf-8') as f:
            schema_sql = f.read()
        
        # Replace default prefix (crohns_) with the disease-specific prefix
        schema_sql = schema_sql.replace("crohns_", f"{disease_prefix}_")
        
        print(f"\n📋 Creating schema: {schema_name}")
        print(f"   Table: {table_name}")
        print(f"   File: {schema_file}")
        
        # Connect to database
        conn = psycopg2.connect(DB_CONNECTION_STRING)
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()
        
        # Execute the schema SQL
        cursor.execute(schema_sql)
        
        print(f"✅ Schema '{schema_name}' created successfully!")
        print(f"   - Table: {table_name}")
        print(f"   - Indexes created")
        print(f"   - Vector extension enabled")
        
        cursor.close()
        conn.close()
        return True
        
    except psycopg2.Error as e:
        print(f"❌ Database error for '{schema_name}': {e}")
        return False
    except Exception as e:
        print(f"❌ Error creating schema '{schema_name}': {e}")
        return False


def create_all_schemas(disease_prefix: str) -> bool:
    """
    Create all schemas in the database.
    
    Returns:
        True if all successful, False otherwise
    """
    print("🚀 Creating all schemas...")
    print(f"   Total schemas: {len(SCHEMA_FILES)}\n")
    
    success_count = 0
    failed_count = 0
    
    for schema_name in SCHEMA_FILES.keys():
        if create_schema(schema_name, disease_prefix):
            success_count += 1
        else:
            failed_count += 1
    
    print(f"\n{'='*60}")
    print(f"✅ Completed: {success_count} schemas created")
    if failed_count > 0:
        print(f"❌ Failed: {failed_count} schemas")
    print(f"{'='*60}")
    
    return failed_count == 0


def main():
    """Main entry point with command-line argument parsing."""
    parser = argparse.ArgumentParser(
        description='Create database schemas for disease data',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python setup_schemas.py                                    # Create all schemas (default disease: Crohn's Disease)
  python setup_schemas.py --schema hospitalizations          # Create specific schema
  python setup_schemas.py --disease "Hepatitis B"            # Create schemas for Hepatitis B
  python setup_schemas.py --list                             # List all available schemas

Available schemas:
  - hospitalizations
  - outpatients
  - outpatients_drug_distribution
  - out_specialty
  - ans_hospitalizations
        """
    )
    
    parser.add_argument(
        '--schema',
        type=str,
        help='Create a specific schema (default: create all)'
    )
    
    parser.add_argument(
        '--list',
        action='store_true',
        help='List all available schemas and exit'
    )

    parser.add_argument(
        '--disease',
        type=str,
        default="Crohn's Disease",
        help="Disease name (used as table prefix, e.g., \"Crohn's Disease\", \"Hepatitis B\")"
    )
    
    args = parser.parse_args()

    disease_prefix = normalize_disease_name(args.disease)

    if not DB_CONNECTION_STRING:
        print("⚠️  DATABASE_URL not found in environment variables")
        print(f"Disease prefix: {disease_prefix}")
        print("\nTo create the schemas, you have three options:")
        print("\nOption 1: Use Supabase Dashboard (Recommended for beginners)")
        print("1. Go to your Supabase project dashboard")
        print("2. Navigate to SQL Editor")
        print("3. Copy and paste the contents of each schema file from schemas/ directory")
        print("4. Run the SQL for each schema (table names will auto-replace crohns_ with your disease prefix)")
        print("\nOption 2: Set DATABASE_URL environment variable")
        print("Get your connection string from: Project Settings > Database > Connection string")
        print("Format: postgresql://postgres:[PASSWORD]@[HOST]:[PORT]/postgres")
        print("Then run this script again.")
        print("\nOption 3: Use psql command line")
        print("psql 'postgresql://postgres:[PASSWORD]@[HOST]:[PORT]/postgres' -f schemas/hospitalizations.sql")
        sys.exit(1)
    
    if args.list:
        print("Available schemas:")
        for schema_name, schema_file in SCHEMA_FILES.items():
            table_name = table_name_for(schema_name, disease_prefix)
            print(f"  - {schema_name}: {table_name} ({schema_file})")
        return
    
    try:
        if args.schema:
            success = create_schema(args.schema, disease_prefix)
            sys.exit(0 if success else 1)
        else:
            success = create_all_schemas(disease_prefix)
            sys.exit(0 if success else 1)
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

