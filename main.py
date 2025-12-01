from supabase import create_client
from dotenv import load_dotenv
import os

load_dotenv()

url = os.environ.get("SUPABASE_URL")
key = os.environ.get("SUPABASE_KEY")
supabase = create_client(url, key)

# 1️⃣ List all tables
tables = supabase.rpc("list_tables").execute()
print("Tables:", tables.data)

# 2️⃣ List columns for your table dynamically
table_name = tables.data[0]["table_name"]
columns = supabase.rpc("list_columns", {"tbl_name": table_name}).execute()
print(f"Columns for {table_name}:", columns.data)