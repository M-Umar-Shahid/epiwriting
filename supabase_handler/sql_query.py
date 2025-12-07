"""
SQL query handler for structured queries
"""

from supabase_handler.service import SupabaseService
from services.openai import get_openai_service
from typing import List, Dict, Any, Union, Optional, Callable, Awaitable
import json
import asyncio


def compute_aggregations(results: List[Dict[str, Any]], aggregations: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Compute SQL-style aggregations on fetched records.
    
    Args:
        results: List of database records
        aggregations: Aggregation configuration from GPT
        
    Returns:
        List of aggregated results (one row per group)
    """
    if not results:
        return []
    
    import pandas as pd
    import numpy as np
    
    df = pd.DataFrame(results)
    
    group_by = aggregations.get("group_by", [])
    metrics = aggregations.get("metrics", [])
    
    # If no metrics specified but aggregation is needed, auto-detect numeric columns
    if not metrics:
        # Exclude non-numeric columns and internal fields
        # Note: "id" is excluded from auto-detection (summing IDs doesn't make sense)
        # but can still be used for count if no other metrics are found
        # Note: "year" is excluded from auto-detection (years are for grouping, not aggregation)
        excluded_cols = {"id", "year", "procedure_embedding", "text_representation", "created_at", "_is_aggregate", "_table_name"}
        
        # Find all numeric columns
        numeric_cols = []
        for col in df.columns:
            if col in excluded_cols:
                continue
            # Check if column is numeric using pandas' built-in method
            if pd.api.types.is_numeric_dtype(df[col]):
                numeric_cols.append(col)
            elif df[col].dtype == 'object':
                # Try to convert to numeric
                try:
                    pd.to_numeric(df[col], errors='raise')
                    numeric_cols.append(col)
                except:
                    pass
        
        # Create default metrics based on column names
        # Priority: sum for count fields, avg for avg_* fields, sum for others
        metrics = []
        
        # Common count/sum fields (should be summed)
        sum_fields = ["hospitalizations", "patients", "new_patients", "procedures", "deaths", 
                     "readmissions", "approved_value", "dispensed_units"]
        
        # Average fields (should be averaged)
        avg_fields = ["avg_age", "avg_stay", "avg_hosp_amount", "avg_icu_amount"]
        
        for col in numeric_cols:
            if col in sum_fields:
                metrics.append({"field": col, "function": "sum"})
            elif col in avg_fields:
                metrics.append({"field": col, "function": "avg"})
            elif col.startswith("avg_"):
                metrics.append({"field": col, "function": "avg"})
            else:
                # Default to sum for other numeric fields
                metrics.append({"field": col, "function": "sum"})
        
        # If no numeric columns found, at least add record count
        if not metrics:
            metrics = [{"field": "id", "function": "count"}]
        
        print(f"  🔍 Auto-detected {len(metrics)} metrics for aggregation: {[m['field'] for m in metrics]}")
    
    # If no group_by, aggregate all records into one row
    if not group_by:
        agg_result = {}
        for metric in metrics:
            field = metric.get("field")
            func = metric.get("function", "sum").lower()
            
            # Handle record count specially
            if field == "id" or field == "record" or (field is None and func == "count"):
                agg_result["record_count"] = len(results)
                continue
            
            if field not in df.columns:
                continue
            
            values = df[field].dropna()
            if len(values) == 0:
                continue
            
            # Compute aggregation
            if func == "sum":
                agg_result[f"{field}_sum"] = float(values.sum())
            elif func == "avg" or func == "average":
                agg_result[f"{field}_avg"] = float(values.mean())
            elif func == "count":
                agg_result[f"{field}_count"] = int(len(values))
            elif func == "min":
                agg_result[f"{field}_min"] = float(values.min())
            elif func == "max":
                agg_result[f"{field}_max"] = float(values.max())
        
        # Add record count if not already included
        if "record_count" not in agg_result and not any(m.get("field") in ["id", "record"] or (m.get("field") is None and m.get("function") == "count") for m in metrics):
            agg_result["record_count"] = len(results)
        
        return [agg_result]
    
    # Group by specified fields
    grouped = df.groupby(group_by)
    agg_results = []
    
    for group_key, group_df in grouped:
        # Handle single vs multiple group_by fields
        if isinstance(group_key, tuple):
            group_dict = dict(zip(group_by, group_key))
        else:
            group_dict = {group_by[0]: group_key}
        
        # Compute metrics for this group
        for metric in metrics:
            field = metric.get("field")
            func = metric.get("function", "sum").lower()
            
            if field not in group_df.columns:
                continue
            
            values = group_df[field].dropna()
            if len(values) == 0:
                continue
            
            # Compute aggregation
            if func == "sum":
                group_dict[f"{field}_sum"] = float(values.sum())
            elif func == "avg" or func == "average":
                group_dict[f"{field}_avg"] = float(values.mean())
            elif func == "count":
                group_dict[f"{field}_count"] = int(len(values))
            elif func == "min":
                group_dict[f"{field}_min"] = float(values.min())
            elif func == "max":
                group_dict[f"{field}_max"] = float(values.max())
        
        # Add record count for this group
        group_dict["record_count"] = len(group_df)
        
        agg_results.append(group_dict)
    
    return agg_results


def ensure_lowercase(value: Union[str, List[str], None]) -> Union[str, List[str], None]:
    """
    Ensure state values are lowercase to match database storage.
    This is a simple normalization function - all filtering logic is handled by GPT.
    
    Args:
        value: State value(s) as string or list of strings
        
    Returns:
        Lowercase value(s) or None
    """
    if value is None:
        return None
    
    if isinstance(value, list):
        return [v.lower().strip() if isinstance(v, str) else v for v in value]
    
    if isinstance(value, str):
        return value.lower().strip()
    
    return value


async def execute_sql_query(
    query_text: str,
    selected_tables: List[str] = None,
    available_tables: List[Dict[str, Any]] = None,
    status_callback: Optional[Callable[[str], Awaitable[None]]] = None
) -> List[Dict[str, Any]]:
    """
    Execute SQL query on selected tables using GPT to generate query
    
    Args:
        query_text: User's query text (used to generate SQL)
        selected_tables: List of table names to query (e.g., ["crohns_hospitalizations"])
        available_tables: List of table info dicts with schema information
        status_callback: Optional async callback function to update status messages (e.g., loading_msg.update)
        
    Returns:
        List of records from the database
    """
    from datetime import datetime
    
    client = SupabaseService.get_client()
    openai_service = get_openai_service()
    
    # Default to single table if not provided (backward compatibility)
    if selected_tables is None or not selected_tables:
        selected_tables = ["crohns_hospitalizations"]
    
    # Get current date for relative date queries
    current_date = datetime.now()
    current_year = current_date.year
    
    # Build schema information for all selected tables
    schema_sections = []
    table_info_map = {}
    
    if available_tables:
        # Create a map of table_name -> table_info
        table_info_map = {t["table_name"]: t for t in available_tables}
    
    for table_name in selected_tables:
        table_info = table_info_map.get(table_name, {})
        columns = table_info.get("columns", [])
        description = table_info.get("description", "")
        
        if columns:
            columns_str = "\n".join([f"- {col}" for col in columns])
            schema_sections.append(f"""Table: {table_name}
{description}
Columns:
{columns_str}""")
        else:
            # Fallback: use basic schema if columns not available
            schema_sections.append(f"""Table: {table_name}
{description}
Columns: (columns will be discovered at query time)""")
    
    schema = "\n\n".join(schema_sections)
    
    brazilian_states_mapping = """BRAZILIAN STATE MAPPINGS (use lowercase 2-letter abbreviations):
- São Paulo / Sao Paulo → "sp"
- Rio de Janeiro → "rj"
- Minas Gerais → "mg"
- Espírito Santo / Espirito Santo → "es"
- Bahia → "ba"
- Pernambuco → "pe"
- Ceará / Ceara → "ce"
- Pará / Para → "pa"
- Santa Catarina → "sc"
- Goiás / Goias → "go"
- Paraná / Parana → "pr"
- Maranhão / Maranhao → "ma"
- Paraíba / Paraiba → "pb"
- Amazonas → "am"
- Distrito Federal → "df"
- Rio Grande do Sul → "rs"
- Rio Grande do Norte → "rn"
- Mato Grosso → "mt"
- Alagoas → "al"
- Piauí / Piaui → "pi"
- Sergipe → "se"
- Roraima → "rr"
- Tocantins → "to"
- Acre → "ac"
- Amapá / Amapa → "ap"
- Mato Grosso do Sul → "ms"
"""
    
    prompt = f"""Convert the user query into Supabase query filters and aggregation instructions.

{schema}

{brazilian_states_mapping}

CURRENT DATE CONTEXT:
- Current date: {current_date.strftime('%Y-%m-%d')}
- Current year: {current_year}
- NOTE : Keep the current year and date in mind when extracting year ranges for filters

User query: "{query_text}"

CRITICAL: Distinguish between asking for RECORDS vs asking for AGGREGATIONS:
- "give me records", "show me records", "all records", "list records" = NO aggregation (needed: false)
- "what is the average", "calculate the sum", "total number", "how many" = YES aggregation (needed: true)
- Just mentioning a column name (e.g., "avg_hosp_amount") does NOT mean aggregation - it means they want records with that column

Return a JSON object with filters and aggregation instructions:
{{
    "state": "state abbreviation(s) in LOWERCASE or null",
    "region": "region name or null",
    "year": {{"gte": min_year, "lte": max_year}} or null,
    "month": "month name or null",
    "gender": "gender value(s) in LOWERCASE letter or null (e.g., 'f', 'm', ['f', 'm'])",
    "city": "city name in LOWERCASE or list of city names in LOWERCASE or null",
    "icd_description": "ICD description string in LOWERCASE or list of strings in LOWERCASE or null",
    "specialty": "specialty string in LOWERCASE or list of strings in LOWERCASE or null",
    "procedure": "procedure string in LOWERCASE or list of strings in LOWERCASE or null",
    "main_procedure": "main_procedure string in LOWERCASE or list of strings in LOWERCASE or null",
    "drug": "drug name string in LOWERCASE or list of strings in LOWERCASE or null",
    "sku": "SKU string in LOWERCASE or list of strings in LOWERCASE or null",
    "hospitalizations": {{"gte": min_value, "lte": max_value}} or null,
    "patients": {{"gte": min_value, "lte": max_value}} or null,
    "new_patients": {{"gte": min_value, "lte": max_value}} or null,
    "procedures": {{"gte": min_value, "lte": max_value}} or null,
    "avg_age": {{"gte": min_value, "lte": max_value}} or null,
    "avg_stay": {{"gte": min_value, "lte": max_value}} or null,
    "avg_hosp_amount": {{"gte": min_value, "lte": max_value}} or null,
    "avg_icu_amount": {{"gte": min_value, "lte": max_value}} or null,
    "deaths": {{"gte": min_value, "lte": max_value}} or null,
    "readmissions": {{"gte": min_value, "lte": max_value}} or null,
    "approved_value": {{"gte": min_value, "lte": max_value}} or null,
    "dispensed_units": {{"gte": min_value, "lte": max_value}} or null,
    "limit": number of results or null (if null, will fetch all records),
    "aggregations": {{
        "needed": true/false,
        "group_by": ["field1", "field2"] or null,
        "metrics": [
            {{"field": "hospitalizations", "function": "sum"}},
            {{"field": "hospitalizations", "function": "avg"}},
            {{"field": "patients", "function": "count"}}
        ] or null
    }}
}}

AGGREGATION RULES:
- ONLY set "aggregations.needed" to true if the user explicitly asks for aggregated statistics like:
  * "what is the average of...", "calculate the sum of...", "total number of...", "how many...", "count of..."
  * "average hospitalization", "total patients", "sum of deaths"
  * "record count", "number of records" (when asking for count, not the records themselves)
- DO NOT set "aggregations.needed" to true if the user asks for:
  * "give me records", "show me records", "all records", "list records", "get records"
  * "give me [column_name] records" (e.g., "give me avg_hosp_amount records" = individual records with that column)
  * "records from...", "data from...", "information from..."
  * Just mentioning a column name (like "avg_hosp_amount") does NOT mean aggregation - it means they want records with that column
- "group_by": List of fields to group by (e.g., ["state"], ["year"], ["state", "year"])
- "metrics": Array of metric objects with:
  - "field": column name (hospitalizations, patients, deaths, readmissions, avg_age, avg_stay, etc.)
  - "function": "sum", "avg", "count", "min", "max"
- If user asks for "record count" or "number of records" (as a statistic), use count aggregation
- If user asks for "total hospitalizations" or "sum of hospitalizations", use sum on hospitalizations
- If user asks for "average hospitalization" (as a statistic), use avg on hospitalizations
- If user asks for "records" or "all records" or "give me records", set "aggregations.needed" to false

CRITICAL RULES:
1. STATE FILTERING:
   - ALL state values in the database are stored in LOWERCASE (e.g., "sp", "rj", "mg")
   - You MUST convert any state names or abbreviations to lowercase 2-letter abbreviations
   - Use the Brazilian state mappings above to convert full names to abbreviations
   - If user mentions "SP", "RJ", etc., convert to "sp", "rj"
   - For multiple states, return an array: ["sp", "rj"]
   - If no state is mentioned, set "state" to null

2. YEAR FILTERING:
   - Extract year ranges from phrases like "last 4 years", "past 3 years", "2020-2023", etc.
   - IMPORTANT: Use the CURRENT YEAR ({current_year}) provided above to calculate relative dates
   - "last N years" means: from (current_year - N + 1) to current_year (inclusive)
   - "past N years" means: from (current_year - N + 1) to current_year (inclusive)
   - "last year" means: current_year - 1
   - Use {{"gte": min_year, "lte": max_year}} for ranges
   - Use a single integer for a specific year
   - If no year is mentioned, set "year" to null

3. REGION AND MONTH:
   - Extract region names if mentioned
   - Extract month names if mentioned
   - If not mentioned, set to null

4. GENDER FILTERING:
   - Extract gender values from phrases like "female", "male", "women", "men", "females", "males"
   - ALL gender values in the database are stored as SINGLE LOWERCASE LETTERS: "f" for female, "m" for male
   - You MUST convert any gender mentions to single lowercase letters
   - Common mappings:
     * "female", "females", "women", "woman", "f" → "f"
     * "male", "males", "men", "man", "m" → "m"
   - For multiple genders, return an array: ["f", "m"]
   - If no gender is mentioned, set "gender" to null

5. TEXT COLUMN FILTERS (city, icd_description, specialty, procedure, main_procedure, drug, sku):
   - Extract text values from user queries for these columns
   - Return null if not mentioned
   - CRITICAL: ALL text values in the database are stored in LOWERCASE
   - You MUST convert all text values to lowercase before returning them
   - For single values, return a lowercase string: "city": "sao paulo", "procedure": "treatment of non infectious enteritis and colitis"
   - For multiple values, return an array of lowercase strings: "drug": ["adalimumab", "infliximab"]
   - Examples:
     * "DRAINABLE COLOSTOMY BAG" → "drainable colostomy bag"
     * "Treatment of Non Infectious Enteritis" → "treatment of non infectious enteritis"
     * "São Paulo" → "sao paulo"
   - These filters support exact matching (all values are lowercase in database)

6. NUMERIC COLUMN FILTERS (hospitalizations, patients, new_patients, procedures, avg_age, avg_stay, avg_hosp_amount, avg_icu_amount, deaths, readmissions, approved_value, dispensed_units):
   - Extract numeric ranges or exact values from user queries
   - Return null if not mentioned
   - For exact values: {{"gte": value, "lte": value}}
   - For ranges: {{"gte": min_value, "lte": max_value}}
   - For "greater than": {{"gte": min_value}} (lte can be omitted)
   - For "less than": {{"lte": max_value}} (gte can be omitted)
   - Examples:
     * "hospitalizations > 100" → {{"hospitalizations": {{"gte": 100}}}}
     * "patients between 50 and 200" → {{"patients": {{"gte": 50, "lte": 200}}}}
     * "avg_age < 65" → {{"avg_age": {{"lte": 65}}}}

7. LIMIT:
   - Only set "limit" if the user explicitly asks for a specific number of results
   - Otherwise, set "limit" to null to fetch all matching records

Examples (assuming current year is {current_year}):
- "What are the hospitalization numbers in São Paulo and Rio de Janeiro for the last 4 years?"
  -> {{"state": ["sp", "rj"], "year": {{"gte": {current_year - 3}, "lte": {current_year}}}, "limit": null}}

- "Hospitalisation records from sao Paulo and rio de janeiro in past 4 years"
  -> {{"state": ["sp", "rj"], "year": {{"gte": {current_year - 3}, "lte": {current_year}}}, "limit": null}}

- "What are the hospitalization numbers in SP and RJ for the last 4 years"
  -> {{"state": ["sp", "rj"], "year": {{"gte": {current_year - 3}, "lte": {current_year}}}, "limit": null}}

- "Show me data for São Paulo in 2023"
  -> {{"state": "sp", "year": {{"gte": 2023, "lte": 2023}}, "limit": null}}

- "Show me the first 10 records"
  -> {{"limit": 10}}

- "All records from Minas Gerais"
  -> {{"state": "mg", "limit": null, "aggregations": {{"needed": false}}}}

- "provide data records of female from outpatients"
  -> {{"gender": "f", "limit": null, "aggregations": {{"needed": false}}}}

- "show me male patients from São Paulo"
  -> {{"state": "sp", "gender": "m", "limit": null, "aggregations": {{"needed": false}}}}

- "give me the avg_hosp_amount records only from 2016. Give me all the records"
  -> {{"year": {{"gte": 2016, "lte": 2016}}, "limit": null, "aggregations": {{"needed": false}}}}

- "show me records with avg_hosp_amount from 2016"
  -> {{"year": {{"gte": 2016, "lte": 2016}}, "limit": null, "aggregations": {{"needed": false}}}}

- "record count"
  -> {{"aggregations": {{"needed": true, "group_by": null, "metrics": [{{"field": "id", "function": "count"}}]}}}}

- "what is the average hospitalization"
  -> {{"aggregations": {{"needed": true, "group_by": null, "metrics": [{{"field": "hospitalizations", "function": "avg"}}]}}}}

- "number of hospitalizations"
  -> {{"aggregations": {{"needed": true, "group_by": null, "metrics": [{{"field": "hospitalizations", "function": "sum"}}]}}}}

- "total patients and deaths"
  -> {{"aggregations": {{"needed": true, "group_by": null, "metrics": [{{"field": "patients", "function": "sum"}}, {{"field": "deaths", "function": "sum"}}]}}}}

- "average hospitalization by state"
  -> {{"aggregations": {{"needed": true, "group_by": ["state"], "metrics": [{{"field": "hospitalizations", "function": "avg"}}]}}}}

- "total hospitalizations and deaths in São Paulo"
  -> {{"state": "sp", "aggregations": {{"needed": true, "group_by": null, "metrics": [{{"field": "hospitalizations", "function": "sum"}}, {{"field": "deaths", "function": "sum"}}]}}}}

- "records with drug adalimumab"
  -> {{"drug": "adalimumab", "limit": null, "aggregations": {{"needed": false}}}}

- "show me procedures for colonoscopy"
  -> {{"procedure": "colonoscopy", "limit": null, "aggregations": {{"needed": false}}}}

- "records from São Paulo city"
  -> {{"city": "sao paulo", "limit": null, "aggregations": {{"needed": false}}}}

- "hospitalizations greater than 100"
  -> {{"hospitalizations": {{"gte": 100}}, "limit": null, "aggregations": {{"needed": false}}}}

- "patients between 50 and 200"
  -> {{"patients": {{"gte": 50, "lte": 200}}, "limit": null, "aggregations": {{"needed": false}}}}

- "records with avg_age less than 65"
  -> {{"avg_age": {{"lte": 65}}, "limit": null, "aggregations": {{"needed": false}}}}

- "drug distribution for adalimumab and infliximab"
  -> {{"drug": ["adalimumab", "infliximab"], "limit": null, "aggregations": {{"needed": false}}}}

- "records with procedure Treatment of Non Infectious Enteritis and Colitis"
  -> {{"procedure": "treatment of non infectious enteritis and colitis", "limit": null, "aggregations": {{"needed": false}}}}

- "DRAINABLE COLOSTOMY BAG WITH MICRO-POROUS ADHESIVE"
  -> {{"procedure": "drainable colostomy bag with micro-porous adhesive", "limit": null, "aggregations": {{"needed": false}}}}"""

    try:
        messages = [
            {"role": "system", "content": "You are a query analyzer. Return only valid JSON."},
            {"role": "user", "content": prompt}
        ]
        
        response = await openai_service.client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            temperature=0.1,
            response_format={"type": "json_object"}
        )
        
        filters = json.loads(response.choices[0].message.content)
        
        # Query multiple tables and combine results
        all_results = []
        
        for table_name in selected_tables:
            print(f"\n📊 Querying table: {table_name}")
            
            # Build query using Supabase query builder
            query = client.table(table_name).select("*")
            
            # Track query parameters for printing
            query_params = {
                "table": table_name,
                "select": "*",
                "filters": []
            }
            
            # Apply filters from GPT response
            # All filtering logic is handled by GPT - we just apply what it returns
            
            if filters.get("state"):
                # Ensure lowercase (GPT should return lowercase, but normalize just in case)
                state_value = ensure_lowercase(filters["state"])
                
                # Handle multiple states (array)
                if isinstance(state_value, list):
                    query = query.in_("state", state_value)
                    query_params["filters"].append(f"state IN {state_value}")
                elif state_value:
                    query = query.eq("state", state_value)
                    query_params["filters"].append(f"state = '{state_value}'")
            
            if filters.get("region"):
                # Normalize region to lowercase before applying
                region_value = ensure_lowercase(filters["region"])
                if region_value:
                    query = query.eq("region", region_value)
                    query_params["filters"].append(f"region = '{region_value}'")
            
            if filters.get("year"):
                year_filter = filters["year"]
                if isinstance(year_filter, dict):
                    if "gte" in year_filter:
                        query = query.gte("year", year_filter["gte"])
                        query_params["filters"].append(f"year >= {year_filter['gte']}")
                    if "lte" in year_filter:
                        query = query.lte("year", year_filter["lte"])
                        query_params["filters"].append(f"year <= {year_filter['lte']}")
                elif isinstance(year_filter, int):
                    query = query.eq("year", year_filter)
                    query_params["filters"].append(f"year = {year_filter}")
            
            if filters.get("month"):
                # Normalize month to lowercase before applying
                month_value = ensure_lowercase(filters["month"])
                if month_value:
                    query = query.eq("month", month_value)
                    query_params["filters"].append(f"month = '{month_value}'")
            
            if filters.get("gender"):
                # Normalize gender to lowercase before applying
                gender_value = ensure_lowercase(filters["gender"])
                
                # Handle multiple genders (array)
                if isinstance(gender_value, list):
                    query = query.in_("gender", gender_value)
                    query_params["filters"].append(f"gender IN {gender_value}")
                elif gender_value:
                    query = query.eq("gender", gender_value)
                    query_params["filters"].append(f"gender = '{gender_value}'")
            
            # Apply text column filters (city, icd_description, specialty, procedure, main_procedure, drug, sku)
            # Normalize all text values to lowercase to match database storage
            text_filter_fields = ["city", "icd_description", "specialty", "procedure", "main_procedure", "drug", "sku"]
            for field_name in text_filter_fields:
                if filters.get(field_name):
                    field_value = ensure_lowercase(filters[field_name])
                    if isinstance(field_value, list):
                        query = query.in_(field_name, field_value)
                        query_params["filters"].append(f"{field_name} IN {field_value}")
                    elif field_value:
                        query = query.eq(field_name, field_value)
                        query_params["filters"].append(f"{field_name} = '{field_value}'")
            
            # Apply numeric column filters (hospitalizations, patients, new_patients, procedures, avg_age, avg_stay, avg_hosp_amount, avg_icu_amount, deaths, readmissions, approved_value, dispensed_units)
            numeric_filter_fields = ["hospitalizations", "patients", "new_patients", "procedures", "avg_age", "avg_stay", 
                                     "avg_hosp_amount", "avg_icu_amount", "deaths", "readmissions", "approved_value", "dispensed_units"]
            for field_name in numeric_filter_fields:
                if filters.get(field_name):
                    numeric_filter = filters[field_name]
                    if isinstance(numeric_filter, dict):
                        if "gte" in numeric_filter:
                            query = query.gte(field_name, numeric_filter["gte"])
                            query_params["filters"].append(f"{field_name} >= {numeric_filter['gte']}")
                        if "lte" in numeric_filter:
                            query = query.lte(field_name, numeric_filter["lte"])
                            query_params["filters"].append(f"{field_name} <= {numeric_filter['lte']}")
                    elif isinstance(numeric_filter, (int, float)):
                        # Single value - treat as exact match
                        query = query.eq(field_name, numeric_filter)
                        query_params["filters"].append(f"{field_name} = {numeric_filter}")
            
            # Check if aggregations are needed
            aggregations = filters.get("aggregations", {})
            needs_aggregation = aggregations.get("needed", False)
            
            # If aggregations are needed, we'll compute them after fetching records
            if needs_aggregation:
                query_params["aggregations"] = aggregations
                print(f"  Aggregations: {aggregations}")
            
            # Print the query being executed
            print("\n" + "="*80)
            print("📋 EXECUTING QUERY:")
            print("="*80)
            print(f"  Table: {query_params['table']}")
            print(f"  Select: {query_params['select']}")
            if query_params["filters"]:
                print(f"  Filters:")
                for filter_item in query_params["filters"]:
                    print(f"    - {filter_item}")
            else:
                print(f"  Filters: None (fetching all records)")
            
            # Remove limit to get all records, or set a very high limit
            # Check if user wants all records or if there's a specific limit in the query
            limit = filters.get("limit")
            use_pagination = False
            if limit is not None and isinstance(limit, int) and limit > 0 and limit <= 1000:
                # User specified a reasonable limit that fits in one request (Supabase supports up to 10k rows)
                query = query.limit(limit)
                query_params["limit"] = limit
                print(f"  Limit: {limit} (user specified)")
            elif limit is not None and isinstance(limit, int) and limit > 1000:
                # User specified a limit > 10000, need pagination
                query_params["limit"] = f"{limit} (will use pagination)"
                use_pagination = True
                print(f"  Limit: {limit} (user specified, will use pagination)")
            else:
                # No limit specified or null - get all records using pagination
                query_params["limit"] = "All records (using pagination)"
                use_pagination = True
                print(f"  Limit: None (fetching all matching records using pagination)")
            print("="*80 + "\n")
            
            # Execute query with pagination if needed
            if use_pagination:
                # Supabase PostgREST now supports up to 10000 records per request
                # We use pagination for queries that exceed this limit
                BATCH_SIZE = 1000
                
                # Retry with decreasing record limits if query fails
                MAX_RECORDS_ATTEMPTS = [40000, 25000, 10000]
                results = []
                pagination_success = False
                
                for attempt_num, MAX_RECORDS in enumerate(MAX_RECORDS_ATTEMPTS, 1):
                    try:
                        print(f"  📊 Attempt {attempt_num}/{len(MAX_RECORDS_ATTEMPTS)}: Fetching up to {MAX_RECORDS} records...")
                        
                        if status_callback and attempt_num > 1:
                            try:
                                await status_callback(f"Hang on, this is taking a bit longer than expected...")
                            except Exception as cb_error:
                                print(f"  ⚠️  Status callback error: {cb_error}")
                        
                        results = []
                        offset = 0
                        
                        while True:
                            # Check if we've reached the maximum record limit
                            if len(results) >= MAX_RECORDS:
                                print(f"  ⚠️  Reached maximum record limit ({MAX_RECORDS}). Stopping pagination.")
                                results = results[:MAX_RECORDS]
                                break
                            
                            # Build query for this batch
                            batch_query = client.table(table_name).select("*")
                            
                            # Reapply all filters from GPT response
                            if filters.get("state"):
                                # Ensure lowercase (GPT should return lowercase, but normalize just in case)
                                state_value = ensure_lowercase(filters["state"])
                                
                                if isinstance(state_value, list):
                                    batch_query = batch_query.in_("state", state_value)
                                elif state_value:
                                    batch_query = batch_query.eq("state", state_value)
                            
                            if filters.get("region"):
                                # Normalize region to lowercase before applying
                                region_value = ensure_lowercase(filters["region"])
                                if region_value:
                                    batch_query = batch_query.eq("region", region_value)
                            
                            if filters.get("year"):
                                year_filter = filters["year"]
                                if isinstance(year_filter, dict):
                                    if "gte" in year_filter:
                                        batch_query = batch_query.gte("year", year_filter["gte"])
                                    if "lte" in year_filter:
                                        batch_query = batch_query.lte("year", year_filter["lte"])
                                elif isinstance(year_filter, int):
                                    batch_query = batch_query.eq("year", year_filter)
                            
                            if filters.get("month"):
                                # Normalize month to lowercase before applying
                                month_value = ensure_lowercase(filters["month"])
                                if month_value:
                                    batch_query = batch_query.eq("month", month_value)
                            
                            if filters.get("gender"):
                                # Normalize gender to lowercase before applying
                                gender_value = ensure_lowercase(filters["gender"])
                                
                                # Handle multiple genders (array)
                                if isinstance(gender_value, list):
                                    batch_query = batch_query.in_("gender", gender_value)
                                elif gender_value:
                                    batch_query = batch_query.eq("gender", gender_value)
                            
                            # Apply text column filters for pagination batches
                            # Normalize all text values to lowercase to match database storage
                            text_filter_fields = ["city", "icd_description", "specialty", "procedure", "main_procedure", "drug", "sku"]
                            for field_name in text_filter_fields:
                                if filters.get(field_name):
                                    field_value = ensure_lowercase(filters[field_name])
                                    if isinstance(field_value, list):
                                        batch_query = batch_query.in_(field_name, field_value)
                                    elif field_value:
                                        batch_query = batch_query.eq(field_name, field_value)
                            
                            # Apply numeric column filters for pagination batches
                            numeric_filter_fields = ["hospitalizations", "patients", "new_patients", "procedures", "avg_age", "avg_stay", 
                                                     "avg_hosp_amount", "avg_icu_amount", "deaths", "readmissions", "approved_value", "dispensed_units"]
                            for field_name in numeric_filter_fields:
                                if filters.get(field_name):
                                    numeric_filter = filters[field_name]
                                    if isinstance(numeric_filter, dict):
                                        if "gte" in numeric_filter:
                                            batch_query = batch_query.gte(field_name, numeric_filter["gte"])
                                        if "lte" in numeric_filter:
                                            batch_query = batch_query.lte(field_name, numeric_filter["lte"])
                                    elif isinstance(numeric_filter, (int, float)):
                                        # Single value - treat as exact match
                                        batch_query = batch_query.eq(field_name, numeric_filter)
                            
                            # Calculate how many records we can still fetch in this batch
                            remaining_slots = MAX_RECORDS - len(results)
                            current_batch_size = min(BATCH_SIZE, remaining_slots)
                            
                            # Apply pagination
                            batch_query = batch_query.range(offset, offset + current_batch_size - 1)
                            
                            # Execute batch query with retry logic for timeout errors
                            MAX_RETRIES = 3
                            retry_count = 0
                            batch_results = []
                            
                            while retry_count < MAX_RETRIES:
                                try:
                                    batch_response = batch_query.execute()
                                    batch_results = batch_response.data if batch_response.data else []
                                    break  # Success, exit retry loop
                                except Exception as e:
                                    error_str = str(e).lower()
                                    error_type = type(e).__name__
                                    
                                    # Check if it's a timeout-related error
                                    is_timeout = (
                                        "timeout" in error_str or
                                        "statement timeout" in error_str or
                                        "cancelling" in error_str or
                                        "cancelled" in error_str or
                                        "timed out" in error_str
                                    )
                                    
                                    if is_timeout and retry_count < MAX_RETRIES - 1:
                                        retry_count += 1
                                        wait_time = min(2 ** retry_count, 10)  # Exponential backoff, max 10 seconds
                                        
                                        print(f"  ⚠️  Batch query timeout (attempt {retry_count}/{MAX_RETRIES}). Retrying in {wait_time}s...")
                                        
                                        # Update status callback if provided
                                        if status_callback:
                                            try:
                                                await status_callback("Hang on, this is taking a bit longer than expected. Retrying...")
                                            except Exception as cb_error:
                                                print(f"  ⚠️  Status callback error: {cb_error}")
                                        
                                        await asyncio.sleep(wait_time)
                                    else:
                                        # Not a timeout or max retries reached, re-raise the exception
                                        if is_timeout:
                                            print(f"  ❌ Batch query timeout after {MAX_RETRIES} attempts. Giving up on this batch.")
                                        else:
                                            print(f"  ❌ Batch query error ({error_type}): {e}")
                                        raise
                            
                            if not batch_results:
                                # No more records
                                break
                            
                            results.extend(batch_results)
                            
                            # If we've reached the max limit, stop
                            if len(results) >= MAX_RECORDS:
                                results = results[:MAX_RECORDS]
                                break
                            
                            # If we got fewer records than the batch size, we've reached the end
                            if len(batch_results) < current_batch_size:
                                break
                            
                            # Check if we've reached the user-specified limit
                            if limit is not None and isinstance(limit, int) and len(results) >= limit:
                                results = results[:limit]
                                break
                            
                            offset += current_batch_size
                        
                        # If we got here, pagination succeeded
                        pagination_success = True
                        print(f"  ✅ Successfully fetched {len(results)} records with limit {MAX_RECORDS}")
                        break
                        
                    except Exception as e:
                        error_str = str(e).lower()
                        error_type = type(e).__name__
                        
                        # Check if it's a timeout or cancellation error
                        is_timeout_or_cancel = (
                            "timeout" in error_str or
                            "statement timeout" in error_str or
                            "cancelling" in error_str or
                            "cancelled" in error_str or
                            "timed out" in error_str
                        )
                        
                        if is_timeout_or_cancel and attempt_num < len(MAX_RECORDS_ATTEMPTS):
                            print(f"  ⚠️  Query failed with {MAX_RECORDS} record limit ({error_type}). Retrying with smaller limit...")
                            # Continue to next attempt with smaller limit
                            continue
                        else:
                            # Either not a timeout/cancel error, or this is the last attempt
                            if attempt_num == len(MAX_RECORDS_ATTEMPTS):
                                print(f"  ❌ All pagination attempts failed. Last error ({error_type}): {e}")
                            raise
                
                if not pagination_success:
                    print(f"  ❌ Failed to fetch records after {len(MAX_RECORDS_ATTEMPTS)} attempts with decreasing limits")
                    results = []
                
            else:
                # Single query execution (limit <= 10000)
                response = query.execute()
                results = response.data if response.data else []
            
            # Add table name to each result for tracking
            for result in results:
                result["_table_name"] = table_name
            
            # If aggregations are needed, compute them per table
            if needs_aggregation:
                print(f"\n📊 Computing aggregations for {table_name}...")
                aggregate_results = compute_aggregations(results, aggregations)
                print(f"✅ Aggregations computed for {table_name}. Returning {len(aggregate_results)} aggregate rows")
                # Mark as aggregate results and add table name
                for result in aggregate_results:
                    result["_is_aggregate"] = True
                    result["_table_name"] = table_name
                all_results.extend(aggregate_results)
            else:
                all_results.extend(results)
            
            print(f"✅ Table {table_name}: {len(results)} records retrieved")
        
        # If aggregations were computed, return aggregated results
        if needs_aggregation:
            print(f"\n✅ Total aggregated results from {len(selected_tables)} table(s): {len(all_results)} rows")
            return all_results
        
        print(f"\n✅ Total results from {len(selected_tables)} table(s): {len(all_results)} records")
        return all_results
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return []

