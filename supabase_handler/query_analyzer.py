"""
Query analyzer to decide between SQL and semantic search, and which tables to query
"""

from services.openai import get_openai_service
from typing import Literal, List, Dict, Any, Optional
from datetime import datetime
import json
from supabase_handler.table_discovery import discover_tables_for_disease


async def analyze_query_type(
    query: str, 
    disease_name: str = "",
    available_tables: Optional[List[Dict[str, Any]]] = None
) -> tuple[Literal["sql", "semantic_text"], List[str], bool]:
    """
    Use GPT to analyze query and decide between SQL query or semantic search, and which tables to query
    
    Args:
        query: User's query text
        disease_name: Disease name from chat profile (e.g., "Crohn's Disease")
        available_tables: Optional list of available tables. If None, will discover them.
        
    Returns:
        Tuple of (query_type, selected_tables):
        - query_type: "sql" for structured queries, "semantic" for conceptual queries
        - selected_tables: List of table names to query (e.g., ["crohns_hospitalizations"])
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
        return "sql", [], False
    
    print(f"  Available tables ({len(available_tables)}):")
    for table in available_tables:
        print(f"    - {table['table_name']} ({table['schema_name']})")

    openai_service = get_openai_service()

    if not await openai_service.is_available():
        print("⚠️  OpenAI service not available, defaulting to SQL with all tables")
        print("-"*80 + "\n")
        # Default to SQL with all tables
        return "sql", [t["table_name"] for t in available_tables]

    print("  OpenAI service available, calling GPT for analysis...")

    # COMMENTED OUT: Deterministic fast-path: procedure-driven queries should use semantic similarity on records
    # q_lower = query.lower()
    # mentions_outpatient = any(k in q_lower for k in ["outpatient", "outpatients"])
    # mentions_procedure = any(k in q_lower for k in ["procedure", "procedures", "radiography", "x-ray", "tomography", "endoscopy", "ultrasound"]) or \
    #     (":" in q_lower and len(q_lower.split(":")[-1].strip()) > 0)

    # Visualization intent heuristics
    viz_intent = any(k in query.lower() for k in ["chart", "graph", "plot", "trend", "year by year", "over time"])

    # COMMENTED OUT: semantic_records fast-path logic
    # if mentions_procedure:
    #     # Prefer outpatients if requested, else include relevant tables that carry procedure embeddings
    #     available_table_names = [t["table_name"] for t in available_tables]
    #     candidates = []
    #     if mentions_outpatient and "crohns_outpatients" in available_table_names:
    #         candidates = ["crohns_outpatients"]
    #     else:
    #         # Fall back to any tables that likely have procedure embeddings
    #         for name in ["crohns_outpatients", "crohns_hospitalizations"]:
    #             if name in available_table_names:
    #                 candidates.append(name)

    #     if candidates:
    #         print("  ✅ Fast-path: Using semantic_records due to procedure intent")
    #         return "semantic_records", candidates, viz_intent
    
    # Get current date for context
    current_date = datetime.now()
    current_year = current_date.year
    
    # Build table information section (without columns)
    table_info_sections = []
    for table in available_tables:
        table_info_sections.append(f"- **{table['table_name']}**")
    
    tables_section = "\n".join(table_info_sections) if table_info_sections else "No tables available."
    
    prompt = f"""Analyze the following user query and determine:
1. The best query method (SQL vs semantic search)
2. Which table(s) to query from

CURRENT DATE CONTEXT:
- Current date: {current_date.strftime('%Y-%m-%d')}
- Current year: {current_year}
- When user says "last year" or "last years", calculate from current year backwards
- Example: If current year is {current_year}, "last 4 years" means {current_year - 3} to {current_year}

Query: "{query}"

AVAILABLE TABLES:
{tables_section}

CRITICAL TABLE SELECTION RULES:

1. **When user mentions a SPECIFIC dataset name** (e.g., "EW Hospitalizations", "EW Treatment", "EW Outpatients", "EW ANS Hospitalizations"):
   - Target ONLY that specific table
   - Do NOT include other similar tables
   - Example: "show me EW Hospitalizations data" → target ONLY "hospitalizations" table, NOT "ans_hospitalizations"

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
   - If query mentions "hospitalizations", "admissions", "hospital stays", "inpatient" (without "ANS"): target "hospitalizations" table ONLY
   - If query mentions "ANS hospitalizations" or "ANS": target "ans_hospitalizations" table ONLY
   - If query mentions "outpatients", "outpatient", "consultations", "procedures": target "outpatients" or "out_specialty" tables
   - If query mentions "treatment", "therapy", "medication", "drugs": target "outpatients_drug_distribution" table
   - If query is generic (e.g., "show me data", "all records", "everything"): use ALL available tables
   - If query doesn't specify dataset type: use ALL available tables for comprehensive results

5. **For count queries with ambiguous context**:
   - When user asks "how many patients" without specifying table:
     - If query mentions hospitalization context → use "hospitalizations" table
     - If query mentions outpatient context → use "outpatients" table
     - If completely ambiguous → return ALL tables and let the system search

QUERY TYPE RULES - CRITICAL:

Use "sql" ONLY when:
- The user wants to DISPLAY records (raw data rows)
- The user wants CALCULATIONS: "count", "total", "sum", "average", "avg", "number of", "how many"
- The user wants FILTERING: by state, year, month, region, etc.
- The user wants AGGREGATIONS: statistics, totals, averages, counts
- Examples: "show me records", "record count", "average hospitalization", "number of patients", "total deaths", "sum of readmissions", "records from São Paulo", "data from 2020"

Use "semantic_text" when:
- The user asks for: "studies", "research", "case studies", "case study", "study", "studies regarding", "research on"
- The user wants: explanations, summaries, conceptual details, comparisons, insights, analysis
- The user wants to UNDERSTAND or LEARN about something (not just get raw data)
- The user asks questions like: "what are the studies", "give me studies", "show me research", "tell me about"
- The LLM must read text content from the DB to generate an answer
- Examples: "can you give me the studies regarding outpatients", "show me case studies", "what research exists", "studies on hospitalizations"

IMPORTANT: Even if a table name is mentioned (e.g., "studies regarding outpatients"), if the query asks for "studies" or "research", it MUST use "semantic_text", NOT "sql".

EXAMPLES:
- "can you give me the studies regarding outpatients" → semantic_text (asks for studies)
- "show me case studies" → semantic_text (asks for case studies)
- "studies on hospitalizations" → semantic_text (asks for studies)
- "research on outpatients" → semantic_text (asks for research)
- "give me records from outpatients" → sql (asks for records)
- "show me outpatients data" → sql (asks for data/records)
- "number of outpatients" → sql (asks for count/aggregation)
- "count of outpatients in São Paulo" → sql (asks for count with filter)
- "what are the studies" → semantic_text (asks for studies)
- "tell me about outpatients" → semantic_text (asks for explanation/understanding)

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

Return ONLY JSON like:
{{
  "query_type": "sql" | "semantic_text",
  "selected_tables": ["table1", "table2"] or ["all"],
  "needs_visualisation": true | false,
  "reasoning": "brief explanation"
}}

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
            return "sql"
        
        # --- Parse LLM Response ---
        raw_json = response.choices[0].message.content
        result = json.loads(raw_json)

        query_type = result.get("query_type", "sql").lower()
        needs_visualisation = bool(result.get("needs_visualisation", False))
        
        if query_type not in ["sql", "semantic_text"]:
            print(f"⚠️  Warning: Invalid query_type '{query_type}', defaulting to 'sql'")
            print("-"*80 + "\n")
            return "sql", [t["table_name"] for t in available_tables], False
        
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
        print("-"*80 + "\n")
        return query_type, selected_tables,needs_visualisation
        
    except Exception as e:
        print(f"❌ Error in query analysis: {e}")
        import traceback
        traceback.print_exc()
        print("-"*80 + "\n")
        # Default to SQL with all tables for safety
        return "sql", [t["table_name"] for t in available_tables] if available_tables else [], False
