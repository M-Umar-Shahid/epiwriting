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

    print("  OpenAI service available, calling GPT for analysis...")
    
    # Get current date for context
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
## CONVERSATION HISTORY
{chat_history}
---
"""
    
    prompt = f"""You are a query analyzer for epidemiological datasets. Analyze the user query and return JSON with query_type, selected_tables, needs_visualisation, reasoning, and refined_query.

{history_section}## CONTEXT
- Today: {current_date.strftime('%Y-%m-%d')} | Year: {current_year}
- "last N years" = {current_year - 3} to {current_year} (for N=4)

## CURRENT QUERY
"{query}"

## AVAILABLE DATASETS
{tables_section}

---

## 1. QUERY TYPE DETERMINATION

**"sql"** — User wants structured data:
- Records, counts, totals, sums, averages, aggregations
- Filtering by state, year, month, region
- Keywords: "show records", "how many", "number of", "total", "count", "data from"

**"semantic_text"** — User wants conceptual understanding:
- Studies, research, case studies, explanations, summaries, insights
- Keywords: "studies", "research", "tell me about", "explain", "what are the studies",, "run with study 5"
- ALWAYS use semantic_text if query mentions "studies" or "research", even if a dataset is referenced

---

## 2. TABLE SELECTION RULES

**Priority Order:**
1. **Explicit dataset mention** → Use ONLY that table (never switch even if column missing — flag in reasoning)
2. **Contextual keywords** → Match to most relevant single table
3. **Ambiguous/generic** → Use ALL tables

**Dataset Mapping:**
| Keywords | Target Table |
|----------|--------------|
| "hospitalizations" (without ANS) | hospitalizations |
| "ANS", "ANS hospitalizations" | ans_hospitalizations |
| "outpatients", "consultations" | outpatients |
| "drug", "medication", "therapy" | outpatients_drug_distribution |
| "specialty", "outspecialty" | out_specialty |
| "procedure" | tables with procedure/main_procedure column |

**Critical:** hospitalizations ≠ ans_hospitalizations — NEVER mix unless explicitly requested.

---

## 3. CONVERSATION HISTORY HANDLING

When history exists:
- **Follow-up queries** ("yes please", "show me", "more details") → Interpret from prior context
- **Accepting offers** → Treat as confirmation of previous suggestion
- **Clear standalone queries** → Use directly without heavy reliance on history

---

## 4. VISUALIZATION DETECTION

**needs_visualisation = true:**
- Charts, graphs, trends, plots, comparisons, distributions
- Temporal patterns (years/months over time)
- Category comparisons (states, regions, procedures)

**needs_visualisation = false:**
- Single values, counts, sums
- Textual/explanatory responses
- Non-chart-friendly data

---

## 5. QUERY REFINEMENT (sql ONLY - NEVER refine semantic_text queries)

**CRITICAL**: Only refine queries when query_type = "sql". If query_type = "semantic_text", return the original query unchanged in refined_query.

The only change you can do in refining query is Add aggregation hints when ALL conditions met nnothing else should be done because chaning the user query is not allowed:
- query_type = "sql" (MUST be sql, never semantic_text)
- Query mentions year(s)
- NOT requesting "all records" or "everything"
- No existing "group by"

**Logic:**
- Single year (e.g., "2020") → append "group by month" (if month column exists, else "group by year")
- Year range (e.g., "2020-2023", "last 3 years") → append "group by year"

Preserve original query wording; only add aggregation hint.

**If conditions NOT met OR query_type is "semantic_text":**
- Return original query unchanged in refined_query

---

## OUTPUT FORMAT

```json
{{
  "query_type": "sql" | "semantic_text",
  "selected_tables": ["table1"] or ["all"],
  "needs_visualisation": true | false,
  "reasoning": "brief explanation",
  "refined_query": "original query (if semantic_text or conditions not met) OR refined query with group by hint (only if sql and conditions met)"
}}
```
"""

    try:
        messages = [
            {"role": "system", "content": "You are a query analyzer. Return only valid JSON."},
            {"role": "user", "content": prompt}
        ]
        
        print("  Sending request to OpenAI...")
        print(f"  Model: gpt-4o-mini")
        print(f"  Messages: {len(messages)}")
        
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
        print(f"✅ Query type: {query_type}")
        print(f"   Selected tables: {selected_tables}")
        print(f"   Reasoning: {reasoning}")
        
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
