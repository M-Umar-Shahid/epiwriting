"""
Script to create the database schema in Supabase.
Run this before loading data.
"""

import os
from supabase import create_client, Client
from dotenv import load_dotenv
import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

# Load environment variables
load_dotenv()

# Configuration
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

# Extract database connection info from Supabase URL
# Supabase connection string format: postgresql://postgres:[PASSWORD]@[HOST]:[PORT]/postgres
# We need the direct database connection string, not the REST API URL
# For Supabase, you need to get the connection string from: Project Settings > Database > Connection string

DB_CONNECTION_STRING = os.getenv("DATABASE_URL")  # Direct PostgreSQL connection string

if not DB_CONNECTION_STRING:
    print("⚠️  DATABASE_URL not found. Trying alternative method...")
    print("\nTo create the schema, you have two options:")
    print("\nOption 1: Use Supabase Dashboard (Recommended)")
    print("1. Go to your Supabase project dashboard")
    print("2. Navigate to SQL Editor")
    print("3. Copy and paste the contents of schema.sql")
    print("4. Run the SQL")
    print("\nOption 2: Set DATABASE_URL environment variable")
    print("Get your connection string from: Project Settings > Database > Connection string")
    print("Format: postgresql://postgres:[PASSWORD]@[HOST]:[PORT]/postgres")
    print("\nThen run this script again.")
    exit(1)

# Read schema SQL
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SCHEMA_FILE = os.path.join(SCRIPT_DIR, "schema.sql")

try:
    with open(SCHEMA_FILE, 'r', encoding='utf-8') as f:
        schema_sql = f.read()
    
    print("Connecting to database...")
    conn = psycopg2.connect(DB_CONNECTION_STRING)
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    cursor = conn.cursor()
    
    print("Executing schema SQL...")
    # Execute the schema SQL
    cursor.execute(schema_sql)
    
    print("✅ Schema created successfully!")
    print("   - Table: crohns_hospitalizations")
    print("   - Indexes created")
    print("   - Vector extension enabled")
    
    cursor.close()
    conn.close()
    
except FileNotFoundError:
    print(f"❌ Schema file not found: {SCHEMA_FILE}")
    exit(1)
except psycopg2.Error as e:
    print(f"❌ Database error: {e}")
    print("\nMake sure:")
    print("1. DATABASE_URL is correct")
    print("2. Database is accessible")
    print("3. You have permission to create tables")
    exit(1)
except Exception as e:
    print(f"❌ Error: {e}")
    exit(1)

