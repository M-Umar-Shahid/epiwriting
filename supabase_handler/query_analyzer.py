"""
Query analyzer to decide between SQL and semantic search
"""

from services.openai import get_openai_service
from typing import Literal
from datetime import datetime
import json


async def analyze_query_type(query: str) -> Literal["sql", "semantic"]:
    """
    Use GPT to analyze query and decide between SQL query or semantic search
    
    Args:
        query: User's query text
        
    Returns:
        "sql" for structured queries (specific filters, aggregations)
        "semantic" for conceptual/exploratory queries (case studies, variations, patterns)
    """
    print("\n" + "-"*80)
    print("🔍 QUERY ANALYZER - START")
    print("-"*80)
    print(f"  Query: {query}")
    
    openai_service = get_openai_service()
    
    if not await openai_service.is_available():
        print("⚠️  OpenAI service not available, defaulting to SQL")
        print("-"*80 + "\n")
        # Default to SQL for safety
        return "sql"
    
    print("  OpenAI service available, calling GPT for analysis...")
    
    # Get current date for context
    current_date = datetime.now()
    current_year = current_date.year
    
    prompt = f"""Analyze the following user query about Crohn's disease hospitalization data and determine:

CURRENT DATE CONTEXT:
- Current date: {current_date.strftime('%Y-%m-%d')}
- Current year: {current_year}
- When user says "last year" or "last years", calculate from current year backwards
- Example: If current year is {current_year}, "last 4 years" means {current_year - 3} to {current_year}

Query: "{query}"

The database has a table 'crohns_hospitalizations' with columns:
- year, month, region, state, main_procedure
- hospitalizations, patients, avg_age, avg_stay
- avg_hosp_amount, avg_icu_amount, deaths, readmissions
- procedure_embedding (vector for semantic search)

1. The best query type:
Use "sql" when:
- The user wants exact numbers, statistics, filtering, or data ranges.
- The query references state names, years, months, or wants raw records.
- The user asks for aggregations: "count", "total", "sum", "average", "avg", "number of", "how many".
- Examples: "record count", "average hospitalization", "number of patients", "total deaths", "sum of readmissions".

Use "semantic_records" when:
- The user wants *similar procedures*, *related cases*, *semantic matches*, but still expects full database rows.

Use "semantic_text" when:
- The user wants: explanations, case studies, summaries, conceptual details, comparisons, insights.
- The LLM must read text content from the DB to generate an answer.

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
  "query_type": "sql" | "semantic_records" | "semantic_text",
  "needs_visualization": true | false,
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
        needs_visualization = result.get("needs_visualization", False)
        reasoning = result.get("reasoning", "No reasoning provided")

        # Safety check
        if query_type not in ["sql", "semantic_records", "semantic_text"]:
            print(f"⚠️ Invalid query_type '{query_type}', defaulting to SQL")
            query_type = "sql"

        print(f"✅ Query type: {query_type}")
        print(f"📊 Needs visualization: {needs_visualization}")
        print(f"💡 Reasoning: {reasoning}")
        print("-"*80 + "\n")

        # Return dictionary
        return {
            "query_type": query_type,
            "needs_visualization": needs_visualization,
            "reasoning": reasoning
        }
        
    except Exception as e:
        print(f"❌ Error in query analysis: {e}")
        import traceback
        traceback.print_exc()
        print("-"*80 + "\n")

        return {
            "query_type": "sql",
            "needs_visualization": False,
            "reasoning": "Exception fallback"
        }

