"""
SQL query handler for structured queries
"""

from supabase_handler.service import SupabaseService
from services.openai import get_openai_service
from typing import List, Dict, Any, Union
import json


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


async def execute_sql_query(query_text: str) -> List[Dict[str, Any]]:
    """
    Execute SQL query on crohns_hospitalizations table using GPT to generate query
    
    Args:
        query_text: User's query text (used to generate SQL)
        
    Returns:
        List of records from the database
    """
    client = SupabaseService.get_client()
    openai_service = get_openai_service()
    
    # Use GPT to generate Supabase query filters
    schema = """Table: crohns_hospitalizations
Columns:
- year (INT)
- month (TEXT)
- region (TEXT)
- state (TEXT)
- main_procedure (TEXT)
- hospitalizations (INT)
- patients (INT)
- avg_age (FLOAT)
- avg_stay (FLOAT)
- avg_hosp_amount (FLOAT)
- avg_icu_amount (FLOAT)
- deaths (FLOAT)
- readmissions (INT)"""
    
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
    
    prompt = f"""Convert the user query into Supabase query filters.

{schema}

{brazilian_states_mapping}

User query: "{query_text}"

Return a JSON object with filters to apply:
{{
    "state": "state abbreviation(s) in LOWERCASE or null",
    "region": "region name or null",
    "year": {{"gte": min_year, "lte": max_year}} or null,
    "month": "month name or null",
    "limit": number of results or null (if null, will fetch all records)
}}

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
   - Use {{"gte": min_year, "lte": max_year}} for ranges
   - Use a single integer for a specific year
   - If no year is mentioned, set "year" to null

3. REGION AND MONTH:
   - Extract region names if mentioned
   - Extract month names if mentioned
   - If not mentioned, set to null

4. LIMIT:
   - Only set "limit" if the user explicitly asks for a specific number of results
   - Otherwise, set "limit" to null to fetch all matching records

Examples:
- "What are the hospitalization numbers in São Paulo and Rio de Janeiro for the last 4 years?"
  -> {{"state": ["sp", "rj"], "year": {{"gte": 2020, "lte": 2023}}, "limit": null}}

- "Hospitalisation records from sao Paulo and rio de janeiro in past 4 years"
  -> {{"state": ["sp", "rj"], "year": {{"gte": 2020, "lte": 2023}}, "limit": null}}

- "What are the hospitalization numbers in SP and RJ for the last 4 years"
  -> {{"state": ["sp", "rj"], "year": {{"gte": 2020, "lte": 2023}}, "limit": null}}

- "Show me data for São Paulo in 2023"
  -> {{"state": "sp", "year": {{"gte": 2023, "lte": 2023}}, "limit": null}}

- "Show me the first 10 records"
  -> {{"limit": 10}}

- "All records from Minas Gerais"
  -> {{"state": "mg", "limit": null}}"""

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
        
        # Build query using Supabase query builder
        query = client.table("crohns_hospitalizations").select("*")
        
        # Track query parameters for printing
        query_params = {
            "table": "crohns_hospitalizations",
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
            query = query.eq("region", filters["region"])
            query_params["filters"].append(f"region = '{filters['region']}'")
        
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
            query = query.eq("month", filters["month"])
            query_params["filters"].append(f"month = '{filters['month']}'")
        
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
            # User specified a reasonable limit that fits in one request
            query = query.limit(limit)
            query_params["limit"] = limit
            print(f"  Limit: {limit} (user specified)")
        elif limit is not None and isinstance(limit, int) and limit > 1000:
            # User specified a limit > 1000, need pagination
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
            # Supabase PostgREST has a default max limit of 1000 records per request
            # We need to paginate to get all records
            BATCH_SIZE = 1000
            results = []
            offset = 0
            
            while True:
                # Build query for this batch
                batch_query = client.table("crohns_hospitalizations").select("*")
                
                # Reapply all filters from GPT response
                if filters.get("state"):
                    # Ensure lowercase (GPT should return lowercase, but normalize just in case)
                    state_value = ensure_lowercase(filters["state"])
                    
                    if isinstance(state_value, list):
                        batch_query = batch_query.in_("state", state_value)
                    elif state_value:
                        batch_query = batch_query.eq("state", state_value)
                
                if filters.get("region"):
                    batch_query = batch_query.eq("region", filters["region"])
                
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
                    batch_query = batch_query.eq("month", filters["month"])
                
                # Apply pagination
                batch_query = batch_query.range(offset, offset + BATCH_SIZE - 1)
                
                # Execute batch query
                batch_response = batch_query.execute()
                batch_results = batch_response.data if batch_response.data else []
                
                if not batch_results:
                    # No more records
                    break
                
                results.extend(batch_results)
                
                # If we got fewer records than the batch size, we've reached the end
                if len(batch_results) < BATCH_SIZE:
                    break
                
                # Check if we've reached the user-specified limit
                if limit is not None and isinstance(limit, int) and len(results) >= limit:
                    results = results[:limit]
                    break
                
                offset += BATCH_SIZE
            
        else:
            # Single query execution (limit <= 1000)
            response = query.execute()
            results = response.data if response.data else []
        
        return results
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return []

