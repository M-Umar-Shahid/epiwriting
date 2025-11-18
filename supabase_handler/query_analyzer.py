"""
Query analyzer to decide between SQL and semantic search
"""

from services.openai import get_openai_service
from typing import Literal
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
    
    prompt = f"""Analyze the following user query about Crohn's disease hospitalization data and determine the best query method.

Query: "{query}"

The database has a table 'crohns_hospitalizations' with columns:
- year, month, region, state, main_procedure
- hospitalizations, patients, avg_age, avg_stay
- avg_hosp_amount, avg_icu_amount, deaths, readmissions
- procedure_embedding (vector for semantic search)

Use SQL query when:
- Query asks for specific numbers, counts, aggregations
- Query filters by specific states, regions, years, months
- Query asks "how many", "what are the numbers", "show me data for X"
- Example: "What are the hospitalization numbers in São Paulo and Rio de Janeiro for the last 4 years?"

Use semantic search when:
- Query asks for case studies, variations, patterns, insights
- Query asks about concepts, themes, or exploratory questions
- Query asks "provide case study", "show me details about", "explain variations"
- Example: "provide case study details for Regional variation in outpatient procedure burden"

Return ONLY a JSON object with this structure:
{{
    "query_type": "sql" or "semantic",
    "reasoning": "brief explanation"
}}"""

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
        
        result = json.loads(response.choices[0].message.content)
        query_type = result.get("query_type", "sql").lower()
        
        if query_type not in ["sql", "semantic"]:
            print(f"⚠️  Warning: Invalid query_type '{query_type}', defaulting to 'sql'")
            print("-"*80 + "\n")
            return "sql"
        
        reasoning = result.get('reasoning', 'No reasoning provided')
        print(f"✅ Query type: {query_type}")
        print(f"   Reasoning: {reasoning}")
        print("-"*80 + "\n")
        return query_type
        
    except Exception as e:
        print(f"❌ Error in query analysis: {e}")
        import traceback
        traceback.print_exc()
        print("-"*80 + "\n")
        return "sql"  # Default to SQL for safety

