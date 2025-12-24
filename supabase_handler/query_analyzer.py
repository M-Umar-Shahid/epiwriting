"""
Query analyzer to decide between SQL and semantic search, and which tables to query
"""

from services.openai import get_openai_service
from typing import Literal, List, Dict, Any, Optional
from datetime import datetime
import json
import re
from supabase_handler.table_discovery import discover_tables_for_disease


async def analyze_query_type(
    query: str, 
    disease_name: str = "",
    available_tables: Optional[List[Dict[str, Any]]] = None,
    chat_history: str = ""
) -> tuple[Literal["sql", "semantic_text"], List[str], bool, str | None, str]:
    """
    Use GPT to analyze query and decide between SQL query or semantic search, and which tables to query
    
    Args:
        query: User's query text
        disease_name: Disease name from chat profile (e.g., "Crohn's Disease")
        available_tables: Optional list of available tables. If None, will discover them.
        chat_history: Previous conversation history (formatted as string) for context
        
    Returns:
        Tuple of (query_type, selected_tables, needs_visualization, column_error_reasoning, refined_query):
        - query_type: "sql" for structured queries, "semantic" for conceptual queries
        - selected_tables: List of table names to query (e.g., ["crohns_hospitalizations"])
        - needs_visualization: Whether visualization is needed
        - column_error_reasoning: If reasoning indicates column doesn't exist, returns the reasoning message, else None
        - refined_query: The refined query with aggregation hints (group by month/year) if applicable, otherwise original query
    """
    print("\n" + "-"*80)
    print("🔍 QUERY ANALYZER - START")
    print("-"*80)
    print(f"  Query: {query}")
    print(f"  Disease: {disease_name}")
    
    # Discover tables if not provided
    if available_tables is None:
        available_tables = discover_tables_for_disease(disease_name)
    
    if not available_tables:
        print("⚠️  No tables found for disease, defaulting to SQL with empty table list")
        print("  This might mean:")
        print("    - RPC functions (list_tables, list_columns) are not set up in Supabase")
        print("    - Disease name doesn't match any table patterns")
        print("    - Tables haven't been created yet")
        print("-"*80 + "\n")
        return "sql", [], False, None, query
    
    print(f"  Available tables ({len(available_tables)}):")
    for table in available_tables:
        print(f"    - {table['table_name']} ({table['schema_name']})")

    # CRITICAL: Pre-validate if user specified a specific dataset and column doesn't exist
    query_lower = query.lower()
    table_keywords = {
        "outspecialty": "crohns_out_specialty",
        "out specialty": "crohns_out_specialty",
        "out_specialty": "crohns_out_specialty",
        "hospitalizations": "crohns_hospitalizations",
        "ans hospitalizations": "crohns_ans_hospitalizations",
        "ans_hospitalizations": "crohns_ans_hospitalizations",
        "outpatients": "crohns_outpatients",
        "drug distribution": "crohns_outpatients_drug_distribution",
        "outpatients_drug_distribution": "crohns_outpatients_drug_distribution"
    }
    
    # Check if user mentioned a specific table
    specified_table = None
    for keyword, table_name in table_keywords.items():
        if keyword in query_lower:
            specified_table = table_name
            break
    
    # If user specified a table, extract requested column and validate
    if specified_table:
        # Extract column from query
        column_keywords = {
            "deaths": "deaths", "death": "deaths",
            "patients": "patients", "patient": "patients",
            "hospitalizations": "hospitalizations", "hospitalization": "hospitalizations",
            "readmissions": "readmissions", "readmission": "readmissions",
            "procedures": "procedures", "procedure": "procedures"
        }
        
        requested_column = None
        for keyword, col_name in column_keywords.items():
            if keyword in query_lower:
                requested_column = col_name
                break
        
        if requested_column:
            # Check if column exists in specified table
            specified_table_info = next((t for t in available_tables if t.get("table_name") == specified_table), None)
            if specified_table_info:
                columns = specified_table_info.get("columns", [])
                columns_lower = [c.lower() for c in columns]
                
                if requested_column.lower() not in columns_lower:
                    # Column doesn't exist - return error immediately
                    error_message = f"The requested dataset does not contain the field: **{requested_column}**."
                    print(f"❌ Pre-validation failed: {error_message}")
                    print("-"*80 + "\n")
                    return "sql", [specified_table], False, error_message

    openai_service = get_openai_service()

    if not await openai_service.is_available():
        print("⚠️  OpenAI service not available, defaulting to SQL with all tables")
        print("-"*80 + "\n")
        # Default to SQL with all tables
        return "sql", [t["table_name"] for t in available_tables], False, None, query

    current_date = datetime.now()
    current_year = current_date.year
    
    # Build table information section (without columns)
    table_info_sections = []
    for table in available_tables:
        table_info_sections.append(f"- **{table['table_name']}**")
    
    tables_section = "\n".join(table_info_sections) if table_info_sections else "No tables available."
    
    # Add conversation history section if available
    history_section = ""
    if chat_history and len(chat_history.strip()) > 0:
        history_section = f"""
CONVERSATION HISTORY:
{chat_history}

---
IMPORTANT: Use the conversation history to understand the context of the current query.
- If the current query is a follow-up (e.g., "yes please", "show me", "more details"), 
  interpret it based on the previous conversation context.
- **CRITICAL - WELCOME MESSAGE RESPONSES**: If the previous message was the welcome message asking "Deseja que eu mostre alguns exemplos de análises que podemos fazer juntos?" (or similar in English: "Would you like me to show you some examples of analyses?"), 
  and the current query is an affirmative response like "yes", "yes please", "go ahead", "sure", "ok", "okay", "sim", "claro", "pode ser", or any similar affirmative response,
  then this MUST be classified as "semantic_text" because the user is accepting the offer to see study examples/analyses.
- If the previous message was asking for examples or offering to show something, 
  a response like "yes please" should be treated as accepting that offer, which means requesting studies/examples → use "semantic_text".
- Consider the intent from the conversation flow, not just the literal words of the current query.
- However, if the current query is standalone and clear, use it directly without relying heavily on history.

"""
    
    prompt = f"""Analyze the following user query and determine:
1. The best query method (SQL vs semantic search)
2. Which table(s) to query from

{history_section}CURRENT DATE CONTEXT:
- Current date: {current_date.strftime('%Y-%m-%d')}
- Current year: {current_year}
- When user says "last year" or "last years", calculate from current year backwards
- Example: If current year is {current_year}, "last 4 years" means {current_year - 3} to {current_year}

Query: "{query}"

AVAILABLE TABLES:
{tables_section}

CRITICAL TABLE SELECTION RULES:

1. **When user mentions a SPECIFIC dataset name** (e.g., "EW Hospitalizations", "EW Treatment", "EW Outpatients", "EW ANS Hospitalizations", "outspecialty", "out specialty"):
   - Target ONLY that specific table
   - Do NOT include other similar tables
   - Do NOT switch to a different table even if the requested column doesn't exist in the specified table
   - If the requested column doesn't exist in the specified table, indicate this in your reasoning
   - Example: "show me EW Hospitalizations data" → target ONLY "hospitalizations" table, NOT "ans_hospitalizations"
   - Example: "deaths from outspecialty" → target ONLY "crohns_out_specialty" table, even if "deaths" doesn't exist there

2. **When query asks for COUNT VALUES** (e.g., "number of patients", "number of hospitalizations", "total procedures"):
   - If multiple tables have the same column name (e.g., "patients" exists in multiple tables):
     - Choose ONLY ONE table based on query context
     - Prefer the most specific table mentioned in the query
     - If query mentions "hospitalizations" → use "hospitalizations" table (NOT ans_hospitalizations unless specifically mentioned)
     - If query mentions "ANS" or "ANS hospitalizations" → use "ans_hospitalizations" table
     - If query mentions "outpatients" → use "outpatients" table
     - If query mentions "drug" or "medication" → use "outpatients_drug_distribution" table
     - If query mentions "specialty" → use "out_specialty" table

3. **Differentiating Hospitalizations vs ANS Hospitalizations**:
   - "hospitalizations" = Standard EW Hospitalizations dataset (PRIMARY hospitalization dataset)
   - "ans_hospitalizations" = ANS (Agência Nacional de Saúde) Hospitalizations dataset (SEPARATE agency dataset)
   - If query says "hospitalizations" without "ANS" → use "hospitalizations" table
   - If query says "ANS hospitalizations" or "ANS" → use "ans_hospitalizations" table
   - These are DIFFERENT datasets - do NOT mix them unless user explicitly asks for both

4. **General query patterns**:
   - Match query keywords to table descriptions and column names from the AVAILABLE TABLES section above
   - If query mentions "procedure" or filters by procedure name: Look for tables with TEXT columns named "procedure" or "main_procedure" - use those tables
   - If query mentions "specialty" or physician type: Look for tables with TEXT column named "specialty" - use those tables
   - If query mentions "drug", "medication", "therapy": Look for tables with "drug" or related columns - use those tables
   - If query mentions "hospitalizations", "admissions", "hospital stays", "inpatient": Match to tables with hospitalization-related columns
   - If query mentions "outpatients", "outpatient", "consultations": Match to tables with outpatient-related columns
    - If query mentions "ANS hospitalizations" or "ANS": target "ans_hospitalizations" table ONLY
   - If query is generic (e.g., "show me data", "all records", "everything"): use ALL available tables
   - If query doesn't specify dataset type: use ALL available tables for comprehensive results

5. **For count queries with ambiguous context**:
   - When user asks "how many patients" without specifying table:
     - If query mentions hospitalization context → use "hospitalizations" table
     - If query mentions outpatient context → use "outpatients" table
     - If completely ambiguous → return ALL tables and let the system search

QUERY TYPE RULES - CRITICAL:

410**DEFAULT: Use "sql" (Code Interpreter) for ALL queries EXCEPT pure study/study explanation queries listed below.**

Use "semantic_text" ONLY when:
- The query is PURELY asking to LIST/RETRIEVE studies: "studies", "show me studies", "give me studies", "what are the studies", "list studies"
- The query is PURELY asking to EXPLAIN a specific study: "explain study", "explain study number X", "what is study X", "tell me about study X", "describe study X"
- The query does NOT ask for analysis, insights, calculations, or data processing
- The query is ONLY about retrieving or explaining study text content
- **CRITICAL - WELCOME MESSAGE RESPONSES**: If the conversation history shows the welcome message asking for examples, and the current query is an affirmative response ("yes", "yes please", "go ahead", "sure", "ok", "okay", "sim", "claro", "pode ser", or similar), then use "semantic_text" because the user is accepting the offer to see study examples.

Use "sql" (Code Interpreter) for:
- ALL data analysis, insights, calculations, aggregations, filtering, visualizations
- ALL queries that need CSV data processing
- Queries asking for: records, data, charts, graphs, counts, totals, averages, statistics
- Queries asking to: analyze, calculate, compare, visualize, show, display
- Queries about: insights, trends, patterns, comparisons, distributions
- Examples: "show me records", "analyze the data", "insights of studies", "analyze studies", "study insights", "create a chart", "number of patients", "total deaths", "explain the data", "analyze hospitalization data", "insights from studies", "study analysis"

CRITICAL RULES:
1. If query contains words like "analyze", "insights", "calculate", "compare", "trends", "patterns", "data", "chart", "graph" → ALWAYS use "sql" (even if it mentions "studies")
2. If query asks for "insights of studies" or "analyze studies" → use "sql" (needs Code Interpreter)
3. Only use "semantic_text" for pure retrieval/explanation: "studies", "explain study X", "what are the studies"
4. **Affirmative responses to welcome message asking for examples** → use "semantic_text" (user wants to see study examples)
5. When in doubt, default to "sql" (Code Interpreter)

EXAMPLES:
- "yes" (after welcome message asking for examples) → semantic_text (accepting offer to see study examples)
- "yes please" (after welcome message) → semantic_text (accepting offer to see study examples)
- "go ahead" (after welcome message) → semantic_text (accepting offer to see study examples)
- "sim" (after welcome message) → semantic_text (accepting offer to see study examples)
- "explain study number 4" → semantic_text (pure study explanation)
- "what is study 1 about" → semantic_text (pure study explanation)
- "show me studies" → semantic_text (pure study retrieval)
- "what are the studies" → semantic_text (pure study retrieval)
- "give me studies" → semantic_text (pure study retrieval)
- "insights of studies" → sql (asks for insights, needs Code Interpreter)
- "analyze studies" → sql (asks for analysis, needs Code Interpreter)
- "analyze the hospitalization data" → sql (needs Code Interpreter)
- "explain the data" → sql (needs Code Interpreter)
- "create a chart from the data" → sql (needs Code Interpreter)
- "show me records" → sql (needs Code Interpreter)
- "number of patients" → sql (needs Code Interpreter)

2. Whether the user intends or requires a visualization.
   A visualization is needed when:
   - The user asks for charts, graphs, trends, plots, comparisons, distribution.
   - The query implies a temporal trend (years/months over time).
   - The query compares categories (states, regions, procedures).
   - Visualization would better convey the answer.
   - The query is exploratory and numeric.

A visualization is NOT needed when:
   - The user asks for a count, sum, single value, or single specific record.
   - The output is textual/explanatory.
   - The data requested is not chart-friendly.

3. **QUERY REFINEMENT** (CRITICAL - only if query_type is "sql"):
   You MUST refine the query to add aggregation hints only when ALL of these conditions are met:
   - query_type is "sql" (user wants records/charts)
   - Query mentions a year (e.g., "2020", "2020-2023", "last 3 years", "this year")
   - Query does NOT ask for "all records", "give me all records", "show all records", "all data", or "everything"
   - Query does NOT already mention "group by"
   
   REFINEMENT LOGIC:
   - If query mentions a SINGLE year (e.g., "2020", "in 2021", "this year") → add "group by month" (but ONLY if the selected tables have a "month" column, otherwise use "group by year")
   - If query mentions MULTIPLE years or a YEAR RANGE (e.g., "2020 to 2023", "2020-2023", "from 2020 to 2023", "last 3 years", "between 2020 and 2023") → add "group by year"
   - Add the aggregation hint naturally to the query (e.g., "show me hospitalizations in 2020 group by month" or "hospitalizations from 2020 to 2023 group by year")
   
   REFINEMENT RULES:
   - DO NOT change any other part of the query - only add the aggregation hint
   - Use the user's exact wording for everything else
   - Check if selected tables have a "month" column before deciding "group by month"
   - If refinement is NOT needed (conditions not met) or query_type is "semantic_text", return the original query unchanged in "refined_query"

Return ONLY JSON like:
{{
  "query_type": "sql" | "semantic_text",
  "selected_tables": ["table1", "table2"] or ["all"],
  "needs_visualisation": true | false,
  "reasoning": "brief explanation",
  "refined_query": "<original query, or refined query with 'group by month' or 'group by year' added if refinement conditions are met>"
}}

"""


    try:
        messages = [
            {"role": "system", "content": "You are a query analyzer. Return only valid JSON."},
            {"role": "user", "content": prompt}
        ]
        
        import asyncio
        # Add timeout to prevent hanging
        try:
            response = await asyncio.wait_for(
                openai_service.client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=messages,
                    temperature=0.1,
                    response_format={"type": "json_object"}
                ),
                timeout=30.0  # 30 second timeout
            )
            print("  ✅ Received response from OpenAI")
        except asyncio.TimeoutError:
            print("  ⚠️  OpenAI request timed out after 30 seconds, defaulting to SQL")
            return "sql", [t["table_name"] for t in available_tables] if available_tables else [], False, None, query
        
        # --- Parse LLM Response ---
        raw_json = response.choices[0].message.content
        result = json.loads(raw_json)

        query_type = result.get("query_type", "sql").lower()
        needs_visualisation = bool(result.get("needs_visualisation", False))
        
        if query_type not in ["sql", "semantic_text"]:
            print(f"⚠️  Warning: Invalid query_type '{query_type}', defaulting to 'sql'")
            print("-"*80 + "\n")
            return "sql", [t["table_name"] for t in available_tables], False, None, query
        
        # Get selected tables
        selected_tables_raw = result.get("selected_tables", [])
        if selected_tables_raw == ["all"] or not selected_tables_raw:
            # Use all available tables
            selected_tables = [t["table_name"] for t in available_tables]
        else:
            # Validate that selected tables exist
            available_table_names = [t["table_name"] for t in available_tables]
            selected_tables = [t for t in selected_tables_raw if t in available_table_names]
            if not selected_tables:
                # Fallback to all tables if none match
                print(f"⚠️  Warning: Selected tables {selected_tables_raw} not found, using all tables")
                selected_tables = available_table_names
        
        reasoning = result.get('reasoning', 'No reasoning provided')
        
        # CRITICAL: Post-GPT validation - check if requested column exists in selected tables
        query_lower = query.lower()
        column_keywords = {
            "deaths": "deaths", "death": "deaths",
            "patients": "patients", "patient": "patients",
            "hospitalizations": "hospitalizations", "hospitalization": "hospitalizations",
            "readmissions": "readmissions", "readmission": "readmissions",
            "procedures": "procedures", "procedure": "procedures"
        }
        
        requested_column = None
        for keyword, col_name in column_keywords.items():
            if keyword in query_lower:
                requested_column = col_name
                print(f"🔍 Post-validation: Found column keyword '{keyword}' -> '{col_name}' in query")
                break
        
        if requested_column:
            print(f"🔍 Post-validation: Checking if '{requested_column}' exists in selected tables: {selected_tables}")
            print(f"🔍 Post-validation: Available tables count: {len(available_tables) if available_tables else 0}")
            # Check if column exists in ANY of the selected tables
            column_exists = False
            for table_name in selected_tables:
                table_info = next((t for t in available_tables if t.get("table_name") == table_name), None)
                if table_info:
                    columns = table_info.get("columns", [])
                    if not columns:
                        print(f"  ⚠️  Table '{table_name}' has NO columns list - cannot validate!")
                        continue
                    columns_lower = [c.lower() for c in columns]
                    print(f"  📋 Table '{table_name}' has {len(columns)} columns: {columns_lower[:10]}...")  # Show first 10
                    if requested_column.lower() in columns_lower:
                        column_exists = True
                        print(f"  ✅ Column '{requested_column}' found in '{table_name}'")
                        break
                    else:
                        print(f"  ❌ Column '{requested_column}' NOT found in '{table_name}'")
                else:
                    print(f"  ⚠️  Table '{table_name}' not found in available_tables!")
            
            if not column_exists:
                # Column doesn't exist in any selected table - return error
                error_message = f"The requested dataset does not contain the field: **{requested_column}**."
                print(f"❌ Post-validation failed: {error_message}")
                print("-"*80 + "\n")
                return query_type, selected_tables, needs_visualisation, error_message, query
        else:
            print(f"🔍 Post-validation: No column keywords found in query: '{query_lower}'")
        
        print("-"*80 + "\n")
        
        # Get refined query from LLM response
        # CRITICAL: Only refine query if query_type is "sql" - semantic_text queries should never be refined
        if query_type == "sql":
            refined_query = result.get("refined_query", query)
            if refined_query and refined_query.strip() != query.strip():
                print(f"  ✨ Query refined by LLM: {refined_query}")
            else:
                refined_query = query
                print(f"  ℹ️  Query not refined (using original)")
        else:
            # For semantic_text, always use original query (no refinement)
            refined_query = query
            print(f"  ℹ️  Query not refined (semantic_text type - using original)")
        
        # CRITICAL: If user specified a specific dataset/table, validate column exists BEFORE allowing table switch
        original_query_lower = query.lower()
        specified_table = None
        
        # Check if user mentioned a specific dataset
        table_keywords = {
            "outspecialty": "crohns_out_specialty",
            "out specialty": "crohns_out_specialty",
            "out_specialty": "crohns_out_specialty",
            "hospitalizations": "crohns_hospitalizations",
            "ans hospitalizations": "crohns_ans_hospitalizations",
            "ans_hospitalizations": "crohns_ans_hospitalizations",
            "outpatients": "crohns_outpatients",
            "drug distribution": "crohns_outpatients_drug_distribution",
            "outpatients_drug_distribution": "crohns_outpatients_drug_distribution"
        }
        
        for keyword, table_name in table_keywords.items():
            if keyword in original_query_lower:
                specified_table = table_name
                break
        
        # If user specified a table, check if selected_tables matches
        if specified_table and specified_table not in selected_tables:
            # User specified a table but system switched to different table
            # Extract requested column from query
            column_keywords = ["deaths", "death", "patients", "patient", "hospitalizations", "hospitalization", 
                             "readmissions", "readmission", "procedures", "procedure"]
            requested_column = None
            for col_keyword in column_keywords:
                if col_keyword in original_query_lower:
                    requested_column = col_keyword
                    break
            
            if requested_column:
                # Check if column exists in the specified table
                specified_table_info = next((t for t in available_tables if t.get("table_name") == specified_table), None)
                if specified_table_info:
                    columns = specified_table_info.get("columns", [])
                    # Normalize column names for comparison
                    columns_lower = [c.lower() for c in columns]
                    requested_col_normalized = requested_column.lower()
                    
                    if requested_col_normalized not in columns_lower:
                        # Column doesn't exist in specified table - return error
                        error_message = f"The requested dataset does not contain the field: **{requested_column}**."
                        return query_type, selected_tables, needs_visualisation, error_message, query
        
        # Check if reasoning indicates a column doesn't exist (fallback if post-validation didn't catch it)
        reasoning_lower = reasoning.lower()
        if any(phrase in reasoning_lower for phrase in ["does not contain", "doesn't contain", "no column", "missing column", "column not found", "cannot compute"]):
            # Try to find column name in reasoning or query
            column_in_reasoning = None
            for keyword, col_name in column_keywords.items():
                if keyword in reasoning_lower or keyword in query_lower:
                    column_in_reasoning = col_name
                    break
            
            # Simple error message without table name
            if column_in_reasoning:
                error_message = f"The requested dataset does not contain the field: **{column_in_reasoning}**."
            elif requested_column:
                error_message = f"The requested dataset does not contain the field: **{requested_column}**."
            else:
                error_message = "The requested dataset does not contain the requested field."
            
            return query_type, selected_tables, needs_visualisation, error_message, refined_query
        else:
            return query_type, selected_tables, needs_visualisation, None, refined_query
        
    except Exception as e:
        print(f"❌ Error in query analysis: {e}")
        import traceback
        traceback.print_exc()
        print("-"*80 + "\n")
        # Default to SQL with all tables for safety
        return "sql", [t["table_name"] for t in available_tables] if available_tables else [], False, None, query
