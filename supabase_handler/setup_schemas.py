"""
Script to create all database schemas in Supabase.
Run this before loading data.

Usage:
    python setup_schemas.py                    # Create all schemas
    python setup_schemas.py --schema hospitalizations  # Create specific schema
    python setup_schemas.py --list             # List all available schemas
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
DB_CONNECTION_STRING = os.getenv("DATABASE_URL")  # Direct PostgreSQL connection string

# Schema files mapping
SCHEMA_FILES = {
    'hospitalizations': 'schemas/hospitalizations.sql',
    'outpatients': 'schemas/outpatients.sql',
    'outpatients_drug_distribution': 'schemas/outpatients_drug_distribution.sql',
    'out_specialty': 'schemas/out_specialty.sql',
    'ans_hospitalizations': 'schemas/ans_hospitalizations.sql',
}

# Table names for each schema
TABLE_NAMES = {
    'hospitalizations': 'crohns_hospitalizations',
    'outpatients': 'crohns_outpatients',
    'outpatients_drug_distribution': 'crohns_outpatients_drug_distribution',
    'out_specialty': 'crohns_out_specialty',
    'ans_hospitalizations': 'crohns_ans_hospitalizations',
}


def create_schema(schema_name: str) -> bool:
    """
    Create a single schema in the database.
    
    Args:
        schema_name: Name of the schema to create
        
    Returns:
        True if successful, False otherwise
    """
    if schema_name not in SCHEMA_FILES:
        print(f"❌ Unknown schema: {schema_name}")
        print(f"Available schemas: {', '.join(SCHEMA_FILES.keys())}")
        return False
    
    schema_file = SCHEMA_FILES[schema_name]
    table_name = TABLE_NAMES[schema_name]
    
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


def create_all_schemas() -> bool:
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
        if create_schema(schema_name):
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
    if not DB_CONNECTION_STRING:
        print("⚠️  DATABASE_URL not found in environment variables")
        print("\nTo create the schemas, you have three options:")
        print("\nOption 1: Use Supabase Dashboard (Recommended for beginners)")
        print("1. Go to your Supabase project dashboard")
        print("2. Navigate to SQL Editor")
        print("3. Copy and paste the contents of each schema file from schemas/ directory")
        print("4. Run the SQL for each schema")
        print("\nOption 2: Set DATABASE_URL environment variable")
        print("Get your connection string from: Project Settings > Database > Connection string")
        print("Format: postgresql://postgres:[PASSWORD]@[HOST]:[PORT]/postgres")
        print("Then run this script again.")
        print("\nOption 3: Use psql command line")
        print("psql 'postgresql://postgres:[PASSWORD]@[HOST]:[PORT]/postgres' -f schemas/hospitalizations.sql")
        sys.exit(1)
    
    parser = argparse.ArgumentParser(
        description='Create database schemas for Crohn\'s disease data',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python setup_schemas.py                    # Create all schemas
  python setup_schemas.py --schema hospitalizations  # Create specific schema
  python setup_schemas.py --list             # List all available schemas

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
    
    args = parser.parse_args()
    
    if args.list:
        print("Available schemas:")
        for schema_name, schema_file in SCHEMA_FILES.items():
            table_name = TABLE_NAMES[schema_name]
            print(f"  - {schema_name}: {table_name} ({schema_file})")
        return
    
    try:
        if args.schema:
            success = create_schema(args.schema)
            sys.exit(0 if success else 1)
        else:
            success = create_all_schemas()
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

