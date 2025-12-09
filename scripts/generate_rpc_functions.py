#!/usr/bin/env python3
"""
Script to generate RPC functions for vector similarity search on disease tables.

This script generates SQL RPC functions for any disease table following the pattern:
- Function name: match_{table_name}
- Uses cosine similarity (<=>) for vector search
- Returns all table columns plus similarity score

Usage:
    python generate_rpc_functions.py --disease "Hepatitis B"                    # Generate for all tables
    python generate_rpc_functions.py --disease "Hepatitis B" --schema hospitalizations  # Generate for one schema
    python generate_rpc_functions.py --output-dir custom_path                   # Custom output directory
"""

import os
import sys
import argparse
import re
from pathlib import Path

# Column definitions for each schema type (excluding id, text_representation, procedure_embedding, created_at)
SCHEMA_COLUMNS = {
    'hospitalizations': [
        ('year', 'int'),
        ('month', 'text'),
        ('region', 'text'),
        ('state', 'text'),
        ('main_procedure', 'text'),
        ('hospitalizations', 'int'),
        ('patients', 'int'),
        ('avg_age', 'float'),
        ('avg_stay', 'float'),
        ('avg_hosp_amount', 'float'),
        ('avg_icu_amount', 'float'),
        ('deaths', 'float'),
        ('readmissions', 'int'),
        ('text_representation', 'text'),
    ],
    'outpatients': [
        ('year', 'int'),
        ('month', 'text'),
        ('region', 'text'),
        ('state', 'text'),
        ('icd_description', 'text'),
        ('gender', 'text'),
        ('procedure', 'text'),
        ('patients', 'int'),
        ('new_patients', 'int'),
        ('procedures', 'int'),
        ('avg_age', 'float'),
        ('approved_value', 'float'),
        ('text_representation', 'text'),
    ],
    'outpatients_drug_distribution': [
        ('year', 'int'),
        ('month', 'text'),
        ('region', 'text'),
        ('state', 'text'),
        ('icd_description', 'text'),
        ('drug', 'text'),
        ('sku', 'text'),
        ('gender', 'text'),
        ('patients', 'int'),
        ('dispensed_units', 'float'),
        ('text_representation', 'text'),
    ],
    'out_specialty': [
        ('year', 'int'),
        ('month', 'text'),
        ('region', 'text'),
        ('state', 'text'),
        ('icd_description', 'text'),
        ('gender', 'text'),
        ('specialty', 'text'),
        ('patients', 'int'),
        ('new_patients', 'int'),
        ('procedures', 'int'),
        ('avg_age', 'float'),
        ('text_representation', 'text'),
    ],
    'ans_hospitalizations': [
        ('year', 'int'),
        ('month', 'text'),
        ('region', 'text'),
        ('state', 'text'),
        ('city', 'text'),
        ('icd_description', 'text'),
        ('hospitalizations', 'int'),
        ('procedures', 'int'),
        ('avg_hosp_amount', 'float'),
        ('text_representation', 'text'),
    ],
}


def normalize_disease_name(disease_name: str) -> str:
    """
    Normalize disease name for table prefixing.
    Examples:
      "Crohn's Disease" -> "crohns"
      "Hepatitis B" -> "hepatitis_b"
      "Breast Cancer" -> "breast_cancer"
      "Alzheimer's Disease" -> "alzheimer"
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


def map_sql_type_to_postgres_type(sql_type: str) -> str:
    """Map Python type names to PostgreSQL types."""
    type_map = {
        'int': 'int',
        'float': 'float',
        'text': 'text',
        'bigint': 'bigint',
    }
    return type_map.get(sql_type.lower(), 'text')


def generate_rpc_sql(table_name: str, schema_type: str) -> str:
    """
    Generate RPC SQL function for a given table.
    
    Args:
        table_name: Full table name (e.g., "hepatitis_b_hospitalizations")
        schema_type: Schema type (e.g., "hospitalizations")
        
    Returns:
        SQL string for the RPC function
    """
    if schema_type not in SCHEMA_COLUMNS:
        raise ValueError(f"Unknown schema type: {schema_type}")
    
    columns = SCHEMA_COLUMNS[schema_type]
    function_name = f"match_{table_name}"
    # Use consistent alias: 'ch' for all tables (like in the example)
    table_alias = "ch"
    
    # Build RETURNS TABLE clause
    returns_table = []
    returns_table.append("  id bigint,")
    for col_name, col_type in columns:
        pg_type = map_sql_type_to_postgres_type(col_type)
        returns_table.append(f"  {col_name} {pg_type},")
    returns_table.append("  similarity float")
    
    # Build SELECT clause - exactly matching the user's format
    select_clause = []
    select_clause.append(f"    {table_alias}.id,")
    for col_name, _ in columns:
        select_clause.append(f"    {table_alias}.{col_name},")
    select_clause.append("    -- Convert cosine distance to similarity score")
    select_clause.append("    -- Cosine distance (<=>) ranges from 0 (identical) to 2 (opposite)")
    select_clause.append("    -- Similarity = 1 - distance, so 1.0 = identical, -1.0 = opposite")
    select_clause.append(f"    1.0 - ({table_alias}.procedure_embedding <->  query_embedding) as similarity")
    
    sql = f"""-- RPC Function for Vector Similarity Search on {table_name}
-- Uses Cosine Similarity (<=>) for efficient database-level vector similarity search
-- Run this SQL in your Supabase SQL Editor

CREATE OR REPLACE FUNCTION {function_name}(
  query_embedding vector(256),  -- 256 dimensions for text-embedding-3-small
  match_count int DEFAULT 10
)
RETURNS TABLE (
{chr(10).join(returns_table)}
)
LANGUAGE plpgsql
AS $$
BEGIN
  RETURN QUERY
  SELECT
{chr(10).join(select_clause)}
  FROM {table_name} {table_alias}
  WHERE {table_alias}.procedure_embedding IS NOT NULL
  ORDER BY {table_alias}.procedure_embedding <-> query_embedding  -- <=> is cosine distance operator
  LIMIT match_count;
END;
$$;

"""
    return sql


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Generate RPC SQL functions for disease tables',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python generate_rpc_functions.py --disease "Hepatitis B"                    # Generate for all schemas
  python generate_rpc_functions.py --disease "Hepatitis B" --schema hospitalizations  # Generate for one schema
  python generate_rpc_functions.py --disease "Hepatitis B" --output-dir custom_path  # Custom output

Available schemas:
  - hospitalizations
  - outpatients
  - outpatients_drug_distribution
  - out_specialty
  - ans_hospitalizations
        """
    )
    
    parser.add_argument(
        '--disease',
        type=str,
        required=True,
        help="Disease name (e.g., \"Hepatitis B\", \"Breast Cancer\", \"Alzheimer's Disease\")"
    )
    
    parser.add_argument(
        '--schema',
        type=str,
        choices=list(SCHEMA_COLUMNS.keys()),
        help='Generate RPC for a specific schema (default: generate for all)'
    )
    
    parser.add_argument(
        '--output-dir',
        type=str,
        default=None,
        help='Output directory for SQL files (default: supabase_handler/rpc/)'
    )
    
    args = parser.parse_args()
    
    # Normalize disease name
    disease_prefix = normalize_disease_name(args.disease)
    if not disease_prefix:
        print("❌ Error: Could not normalize disease name")
        sys.exit(1)
    
    print(f"🏥 Generating RPC functions for: {args.disease}")
    print(f"   Disease prefix: {disease_prefix}\n")
    
    # Determine output directory
    script_dir = Path(__file__).parent
    project_root = script_dir.parent
    if args.output_dir:
        output_dir = Path(args.output_dir)
    else:
        output_dir = project_root / "supabase_handler" / "rpc"
    
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"   Output directory: {output_dir}\n")
    
    # Determine which schemas to generate
    schemas_to_generate = [args.schema] if args.schema else list(SCHEMA_COLUMNS.keys())
    
    success_count = 0
    for schema_type in schemas_to_generate:
        table_name = f"{disease_prefix}_{schema_type}"
        function_name = f"match_{table_name}"
        output_file = output_dir / f"{function_name}.sql"
        
        try:
            sql = generate_rpc_sql(table_name, schema_type)
            
            # Write to file
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(sql)
            
            print(f"✅ Generated: {output_file}")
            print(f"   Function: {function_name}()")
            print(f"   Table: {table_name}\n")
            success_count += 1
            
        except Exception as e:
            print(f"❌ Error generating RPC for {schema_type}: {e}")
            import traceback
            traceback.print_exc()
    
    print(f"{'='*60}")
    print(f"✅ Generated {success_count}/{len(schemas_to_generate)} RPC functions")
    print(f"{'='*60}")
    print(f"\n📝 Next steps:")
    print(f"1. Review the generated SQL files in: {output_dir}")
    print(f"2. Run each SQL file in your Supabase SQL Editor")
    print(f"3. Verify the functions were created successfully")


if __name__ == "__main__":
    main()

