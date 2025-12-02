"""
Query context utilities for handling references to previous queries and data.
Detects when users reference previous records/data and extracts the original query context.
"""

import re
import json
from typing import Dict, Any, Optional, List, Tuple
from services.openai import get_openai_service


# Keywords that indicate a reference to previous data
REFERENCE_KEYWORDS = [
    "above records", "above data", "above results", "above table",
    "previous records", "previous data", "previous results", "previous table",
    "these records", "this data", "these results", "this table",
    "the records", "the data", "the results", "the table",
    "from above", "from previous", "from these", "from the",
    "based on above", "based on previous", "based on these", "based on the",
    "using above", "using previous", "using these", "using the",
    "with above", "with previous", "with these", "with the",
    "chart from", "charts from", "graph from", "graphs from",
    "visualization from", "visualizations from",
    "analyze above", "analyze previous", "analyze these", "analyze the",
    "show me charts", "give me charts", "create chart", "create charts",
    "plot from", "plotting from"
]


def detect_reference_to_previous_data(query: str) -> bool:
    """
    Detect if the user query references previous data/records.
    
    Args:
        query: User's current query text
        
    Returns:
        True if query likely references previous data, False otherwise
    """
    query_lower = query.lower()
    
    # Check for explicit reference keywords
    for keyword in REFERENCE_KEYWORDS:
        if keyword in query_lower:
            return True
    
    # Check for patterns like "from [above/previous/these/the] [records/data/results/table]"
    patterns = [
        r"from\s+(above|previous|these|the)\s+(records?|data|results?|table)",
        r"(above|previous|these|the)\s+(records?|data|results?|table)",
        r"chart[s]?\s+from",
        r"graph[s]?\s+from",
        r"visualization[s]?\s+from"
    ]
    
    for pattern in patterns:
        if re.search(pattern, query_lower):
            return True
    
    return False


async def extract_previous_query_context(
    query: str,
    chat_history: List[Dict[str, Any]],
    disease_name: str = ""
) -> Optional[Dict[str, Any]]:
    """
    Extract the most recent query that fetched records/data from chat history.
    Uses LLM to identify which previous query the user is referring to.
    
    Args:
        query: Current user query
        chat_history: Previous conversation history
        disease_name: Disease name from chat profile
        
    Returns:
        Dictionary with previous query context including:
        - original_query: The original query text
        - query_type: Type of query (sql, semantic_records, etc.)
        - selected_tables: Tables that were queried
        - filters: Filters that were applied
        - Or None if no previous query context found
    """
    if not chat_history or len(chat_history) < 2:
        return None
    
    # Get recent user queries from history (skip system messages)
    user_queries = []
    for msg in chat_history:
        if msg.get("role") == "user":
            content = msg.get("content", "").strip()
            if content and len(content) > 10:  # Skip very short messages
                user_queries.append(content)
    
    if len(user_queries) < 2:
        return None
    
    # Use LLM to identify which previous query the user is referring to
    openai_service = get_openai_service()
    
    # Format recent queries for context
    queries_text = ""
    for i, q in enumerate(user_queries[-5:], 1):  # Last 5 user queries
        queries_text += f"{i}. {q}\n"
    
    prompt = {
        "role": "user",
        "content": f"""You are a query analysis assistant. The user is asking a follow-up question that references previous data/records.

CURRENT USER QUERY: "{query}"

RECENT USER QUERIES (most recent first):
{queries_text}

Your task: Identify which previous query the user is referring to. The user wants to work with data/records that were fetched by a previous query.

Return ONLY a JSON object:
{{
  "refers_to_query_number": <number from the list above, or null if none>,
  "original_query": "<the exact query text from the list, or null>",
  "confidence": "high" | "medium" | "low"
}}

If the current query doesn't clearly reference a previous query, return null for refers_to_query_number."""
    }
    
    try:
        resp = await openai_service.client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[prompt],
            temperature=0.1,
            response_format={"type": "json_object"}
        )
        
        raw = resp.choices[0].message.content or "{}"
        result = json.loads(raw)
        
        query_number = result.get("refers_to_query_number")
        original_query = result.get("original_query")
        confidence = result.get("confidence", "low")
        
        if query_number and original_query and confidence in ["high", "medium"]:
            print(f"✅ Identified previous query: #{query_number} - '{original_query[:100]}...' (confidence: {confidence})")
            return {
                "original_query": original_query,
                "confidence": confidence
            }
        else:
            print(f"⚠️  Could not identify previous query with sufficient confidence (confidence: {confidence})")
            return None
            
    except Exception as e:
        print(f"❌ Error extracting previous query context: {e}")
        return None


async def extract_query_parameters_from_text(
    query_text: str,
    disease_name: str = "",
    available_tables: Optional[List[Dict[str, Any]]] = None
) -> Dict[str, Any]:
    """
    Extract query parameters (filters, tables, query type) from a query text.
    This is used to reconstruct the parameters needed to re-fetch data.
    
    Args:
        query_text: The original query text
        disease_name: Disease name from chat profile
        available_tables: List of available tables
        
    Returns:
        Dictionary with extracted parameters:
        - query_type: "sql" | "semantic_records" | "semantic_text"
        - selected_tables: List of table names
        - filters: Dictionary of filters (state, year, region, etc.)
        - needs_visualization: Boolean
    """
    from supabase_handler.query_analyzer import analyze_query_type
    
    # Analyze the query to get type and tables
    query_type, selected_tables, needs_visualization = await analyze_query_type(
        query_text,
        disease_name=disease_name,
        available_tables=available_tables
    )
    
    # Extract filters using LLM
    openai_service = get_openai_service()
    
    # Build available metadata fields list
    available_fields = [
        "state", "region", "year", "month", "gender", "specialty",
        "procedure", "icd_description", "drug", "sku"
    ]
    
    prompt = {
        "role": "user",
        "content": f"""Extract filters from this query. Return ONLY a JSON object with the filters that were applied.

QUERY: "{query_text}"

AVAILABLE FILTER FIELDS: {', '.join(available_fields)}

EXTRACTION RULES:
- Extract state (e.g., "São Paulo" → "sp", "Rio de Janeiro" → "rj")
- Extract year (single year as integer, or year range as {{"gte": YYYY, "lte": YYYY}})
- Extract region if mentioned
- Extract month if mentioned
- Extract other fields if explicitly mentioned

Return JSON:
{{
  "filters": {{
    "state": "<state code>" | null,
    "year": <integer> | {{"gte": YYYY, "lte": YYYY}} | null,
    "region": "<region name>" | null,
    "month": "<month name>" | null,
    "gender": "<gender>" | null,
    "specialty": "<specialty>" | null,
    "procedure": "<procedure>" | null,
    "icd_description": "<icd>" | null,
    "drug": "<drug>" | null,
    "sku": "<sku>" | null
  }}
}}

If no filters are found, return {{"filters": {{}}}}."""
    }
    
    try:
        resp = await openai_service.client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[prompt],
            temperature=0.1,
            response_format={"type": "json_object"}
        )
        
        raw = resp.choices[0].message.content or "{}"
        result = json.loads(raw)
        filters = result.get("filters", {})
        
        # Clean up filters (remove None values)
        filters = {k: v for k, v in filters.items() if v is not None}
        
        return {
            "query_type": query_type,
            "selected_tables": selected_tables,
            "filters": filters,
            "needs_visualization": needs_visualization
        }
        
    except Exception as e:
        print(f"❌ Error extracting query parameters: {e}")
        # Return defaults if extraction fails
        return {
            "query_type": query_type,
            "selected_tables": selected_tables,
            "filters": {},
            "needs_visualization": needs_visualization
        }

