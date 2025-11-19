"""
SQL query handler for structured queries
"""

from supabase_handler.service import SupabaseService
from services.openai import get_openai_service
from typing import List, Dict, Any
import json


async def execute_sql_query(query_text: str) -> List[Dict[str, Any]]:
    """
    Execute SQL query on crohns_hospitalizations table using GPT to generate query
    
    Args:
        query_text: User's query text (used to generate SQL)
        
    Returns:
        List of records from the database
    """
    print("\n" + "-"*80)
    print("📊 SQL QUERY HANDLER - START")
    print("-"*80)
    print(f"  Query: {query_text}")
    
    print("  Getting Supabase client...")
    client = SupabaseService.get_client()
    print("✅ Supabase client obtained")
    
    print("  Getting OpenAI service...")
    openai_service = get_openai_service()
    print("✅ OpenAI service obtained")
    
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
    
    prompt = f"""Convert the user query into Supabase query filters.

{schema}

User query: "{query_text}"

Return a JSON object with filters to apply:
{{
    "state": "state name or null",
    "region": "region name or null",
    "year": {{"gte": min_year, "lte": max_year}} or null,
    "month": "month name or null",
    "limit": number of results or null (if null, will fetch all records)
}}

IMPORTANT: Only set "limit" if the user explicitly asks for a specific number of results. 
Otherwise, set "limit" to null to fetch all matching records.

Examples:
- "What are the hospitalization numbers in São Paulo and Rio de Janeiro for the last 4 years?"
  -> {{"state": null, "year": {{"gte": 2020}}, "limit": null}}
  Note: For multiple states, we'll handle in code

- "Show me data for São Paulo in 2023"
  -> {{"state": "São Paulo", "year": {{"gte": 2023, "lte": 2023}}, "limit": null}}

- "Show me the first 10 records"
  -> {{"limit": 10}}"""

    try:
        print("  Calling GPT to generate query filters...")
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
        print(f"✅ GPT filters generated: {filters}")
        
        # Build query using Supabase query builder
        print("  Building Supabase query...")
        query = client.table("crohns_hospitalizations").select("*")
        
        # Track query parameters for printing
        query_params = {
            "table": "crohns_hospitalizations",
            "select": "*",
            "filters": []
        }
        
        # Apply filters
        print("  Applying filters...")
        if filters.get("state"):
            # Handle multiple states (comma-separated or array)
            state_value = filters["state"]
            if isinstance(state_value, list):
                query = query.in_("state", state_value)
                query_params["filters"].append(f"state IN {state_value}")
            elif "," in state_value:
                states = [s.strip() for s in state_value.split(",")]
                query = query.in_("state", states)
                query_params["filters"].append(f"state IN {states}")
            else:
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
        
        # Handle "last N years" pattern from query text
        # Only apply if year filter wasn't already set by GPT
        query_lower = query_text.lower()
        year_filter_already_applied = filters.get("year") is not None
        if "last" in query_lower and "year" in query_lower and not year_filter_already_applied:
            import re
            match = re.search(r"last\s+(\d+)\s+years?", query_lower)
            if match:
                years_back = int(match.group(1))
                from datetime import datetime
                current_year = datetime.now().year
                min_year = current_year - years_back
                query = query.gte("year", min_year)
                query_params["filters"].append(f"year >= {min_year} (last {years_back} years)")
                print(f"  Applied 'last {years_back} years' filter: year >= {min_year}")
        
        # Handle multiple states mentioned in query
        if "são paulo" in query_lower or "sao paulo" in query_lower:
            if "rio" in query_lower or "janeiro" in query_lower:
                # Both states mentioned
                states_list = ["São Paulo", "Rio de Janeiro"]
                query = query.in_("state", states_list)
                query_params["filters"].append(f"state IN {states_list}")
            else:
                query = query.eq("state", "São Paulo")
                query_params["filters"].append("state = 'São Paulo'")
        elif "rio de janeiro" in query_lower or ("rio" in query_lower and "janeiro" in query_lower):
            query = query.eq("state", "Rio de Janeiro")
            query_params["filters"].append("state = 'Rio de Janeiro'")
        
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
        print("  Executing query on Supabase...")
        if use_pagination:
            # Supabase PostgREST has a default max limit of 1000 records per request
            # We need to paginate to get all records
            BATCH_SIZE = 1000
            results = []
            offset = 0
            
            print(f"  Using pagination (batch size: {BATCH_SIZE})...")
            while True:
                # Build query for this batch
                batch_query = client.table("crohns_hospitalizations").select("*")
                
                # Reapply all filters
                if filters.get("state"):
                    state_value = filters["state"]
                    if isinstance(state_value, list):
                        batch_query = batch_query.in_("state", state_value)
                    elif "," in state_value:
                        states = [s.strip() for s in state_value.split(",")]
                        batch_query = batch_query.in_("state", states)
                    else:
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
                
                # Handle "last N years" pattern
                query_lower = query_text.lower()
                year_filter_already_applied = filters.get("year") is not None
                if "last" in query_lower and "year" in query_lower and not year_filter_already_applied:
                    import re
                    match = re.search(r"last\s+(\d+)\s+years?", query_lower)
                    if match:
                        years_back = int(match.group(1))
                        from datetime import datetime
                        current_year = datetime.now().year
                        min_year = current_year - years_back
                        batch_query = batch_query.gte("year", min_year)
                
                # Handle multiple states mentioned in query
                if "são paulo" in query_lower or "sao paulo" in query_lower:
                    if "rio" in query_lower or "janeiro" in query_lower:
                        states_list = ["São Paulo", "Rio de Janeiro"]
                        batch_query = batch_query.in_("state", states_list)
                    else:
                        batch_query = batch_query.eq("state", "São Paulo")
                elif "rio de janeiro" in query_lower or ("rio" in query_lower and "janeiro" in query_lower):
                    batch_query = batch_query.eq("state", "Rio de Janeiro")
                
                # Apply pagination
                batch_query = batch_query.range(offset, offset + BATCH_SIZE - 1)
                
                # Execute batch query
                batch_response = batch_query.execute()
                batch_results = batch_response.data if batch_response.data else []
                
                if not batch_results:
                    # No more records
                    break
                
                results.extend(batch_results)
                print(f"    Batch {offset // BATCH_SIZE + 1}: Retrieved {len(batch_results)} records (total so far: {len(results)})")
                
                # If we got fewer records than the batch size, we've reached the end
                if len(batch_results) < BATCH_SIZE:
                    break
                
                # Check if we've reached the user-specified limit
                if limit is not None and isinstance(limit, int) and len(results) >= limit:
                    results = results[:limit]
                    break
                
                offset += BATCH_SIZE
            
            print(f"✅ Pagination complete. Retrieved {len(results)} records in total")
        else:
            # Single query execution (limit <= 1000)
            response = query.execute()
            results = response.data if response.data else []
            print(f"✅ Query executed. Retrieved {len(results)} records")
        
        # Print sample of results
        if results:
            print(f"\n📊 Sample of first record:")
            first_record = results[0]
            for key, value in list(first_record.items())[:5]:  # Show first 5 fields
                if key != "procedure_embedding":  # Skip embedding vector
                    print(f"    {key}: {value}")
            if len(first_record) > 5:
                print(f"    ... and {len(first_record) - 5} more fields")
        
        print("-"*80 + "\n")
        return results
        
    except Exception as e:
        print(f"❌ Error executing SQL query: {e}")
        import traceback
        traceback.print_exc()
        print("-"*80 + "\n")
        return []

