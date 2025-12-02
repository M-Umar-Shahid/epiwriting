"""
Query context utilities for handling references to previous queries and data.
Detects when users reference previous records/data and extracts the original query context.
"""

import json
from typing import Dict, Any, List
from services.openai import get_openai_service

async def extract_previous_query_context(
    query: str,
    chat_history: List[Dict[str, Any]],
    disease_name: str = ""
) -> str:
    """
    Single LLM call to identify and merge current query with the most recent referenced query:
    1. Identifies which SINGLE previous query the user is referring to (if any)
    2. Merges ONLY that one previous query with the current query
    3. Returns a standalone merged query, or the original query if no reference found
    
    Only merges the current query with ONE previous query, not multiple queries.
    Uses a single LLM call for both identification and merging.
    """

    openai_service = get_openai_service()

    # Collect previous user queries
    user_queries = []
    if chat_history:
        user_queries = [
            msg.get("content", "").strip()
            for msg in chat_history
            if msg.get("role") == "user" and len(msg.get("content", "").strip()) > 10
        ]

    # Need at least 2 queries (current + one previous)
    if len(user_queries) < 2:
        return query

    # Last 5 queries for context (most recent first)
    recent_queries = user_queries[-5:]
    # All previous queries, excluding the current query
    previous_queries = user_queries[:-1]  # removes the last query (current query)

    # Take the last 5 previous queries
    recent_queries = previous_queries[-5:]

    queries_text = ""
    for i, q in enumerate(recent_queries, 1):
        queries_text += f"{i}. {q}\n"

    prompt = {
        "role": "user",
        "content": f"""
    You are a highly accurate query-linking assistant.

    Your job is to determine whether the CURRENT QUERY depends on or refers to a SINGLE previous user query, and then merge them into one clean, standalone query.

    ---

    # 🎯 **Your Goals**
    1. Detect whether the CURRENT QUERY logically depends on earlier queries  
    (implicit references like “above”, “previous”, “that data”, “same state”, “same disease”, “visualize this”, “get chart for it”, etc.).
    2. If yes, choose **exactly ONE** previous query — the *correct* one based on meaning.
    3. **NEVER** choose the CURRENT QUERY as its own previous query.
    4. **NEVER** choose multiple queries.
    5. Merge the referenced query + current query into a natural standalone query.
    6. If the current query is standalone, return it unchanged.

    ---

    # 🚫 **Hard rules**
    - The referenced query MUST come only from the list below, NOT the current query.
    - Do NOT reference or merge more than one previous query.
    - Do not return phrases like “above data”, “same as before”, etc.
    - You MUST pick the **correct most relevant query**, not simply the newest one.

    ---

    # 🧠 **Important reasoning instructions**
    Think about:
    - semantic continuity  
    - subject continuity  
    - object continuity  
    - action continuity  
    - whether the new query is impossible to answer alone  
    - whether missing context must come from a previous query  

    Examples:
    - “create a chart for this” refers to the last query that returned data  
    - “now do it for females only” refers to the last demographic query  
    - “repeat the same for 2020” refers to last query about a dataset  

    ---

    # 📝 CURRENT QUERY
    "{query}"

    # 🕘 PREVIOUS USER QUERIES (most recent first)
    {queries_text}

    ---

    # 📤 Return ONLY JSON in this EXACT format:
    {{
    "refers_to_previous": true/false,
    "referenced_query_number": <1-{len(recent_queries)} or null>,
    "referenced_query": "<text or null>",
    "merged_query": "<final merged query>",
    "confidence": "high" | "medium" | "low"
    }}
    """
}


    try:
        resp = await openai_service.client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[prompt],
            temperature=0.1,
            response_format={"type": "json_object"}
        )

        result = json.loads(resp.choices[0].message.content or "{}")
        refers_to_previous = result.get("refers_to_previous", False)
        referenced_query_number = result.get("referenced_query_number")
        referenced_query = result.get("referenced_query")
        merged_query = result.get("merged_query")
        confidence = result.get("confidence", "low")

        # If a query was identified and merged with sufficient confidence, return merged query
        if refers_to_previous and referenced_query_number and referenced_query and merged_query and confidence in ["high", "medium"]:
            print(f"✅ Identified previous query #{referenced_query_number}: '{referenced_query[:80]}...' (confidence: {confidence})")
            print(f"🧩 Merged query: '{merged_query[:120]}...'")
            return merged_query.strip()

        # No reference found or low confidence - return original query
        print("⏭️  No previous query reference found, using original query")
        return query

    except Exception as e:
        print(f"❌ Error in context extraction: {e}")
        return query
