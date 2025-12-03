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

    # All previous queries, excluding the current query
    previous_queries = user_queries[:-1]  # removes the last query (current query)
    if not previous_queries:
        return query

    # Take the last 5 previous queries (most recent first)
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

# 🎯 STRICT Goals (DO NOT SKIP MERGES)
1. Treat the CURRENT QUERY as referring to a previous query whenever:
   - It contains words like "above", "previous", "those", "them", "that data", "same as before", "same filters", "same state", "same disease", "same query", "this", "it", "that" in a way that clearly points to earlier context.
   - It asks to "visualize this", "create chart for this", "plot it", "analyze the above", "use same filters", "do it again", "repeat for", etc.
   - It would be ambiguous or impossible to answer correctly without knowing which earlier data/query it is talking about.
2. In all such ambiguous or context-dependent cases, you **MUST** pick a previous query and merge. Do NOT return that there is no reference just because it is subtle.
3. Choose **exactly ONE** previous query — the *most semantically relevant* one based on meaning, not just the newest blindly.
4. **NEVER** choose the CURRENT QUERY as its own previous query.
5. **NEVER** choose multiple queries.
6. Merge the referenced query + current query into a natural standalone query.
7. Only when you are clearly sure that the CURRENT QUERY is 100% standalone and does not rely on any previous query, you may return it unchanged.

---

# 🚫 Hard rules
- The referenced query MUST come only from the list below, NOT the current query.
- Do NOT reference or merge more than one previous query.
- Do NOT return phrases like "above data", "same as before", "previous query", "that data", etc.
- You MUST pick the **correct most relevant query**, not simply the newest one.
- When in doubt between "no reference" vs "some reference", **prefer treating it as a reference and merge**.

---

# 🧠 Important reasoning instructions
Think about:
- semantic continuity  
- subject continuity (same disease, same dataset, same population)  
- object continuity (same state, region, year range, filters)  
- action continuity (first "get data", then "visualize it", then "filter it more")  
- whether the new query is impossible or underspecified alone  
- whether missing context must come from a previous query  

Examples:
- "create a chart for this" refers to the last query that returned data  
- "now do it for females only" refers to the last demographic query  
- "repeat the same for 2020" refers to last query about a dataset  
- "apply the same filters but for 2021" refers to the last filtered data query  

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

        # Primary signal: whether the model produced a different merged_query
        merged_query = result.get("merged_query")
        referenced_query_number = result.get("referenced_query_number")
        referenced_query = result.get("referenced_query")
        refers_to_previous = result.get("refers_to_previous", False)
        confidence = result.get("confidence", "low")

        if isinstance(merged_query, str):
            merged_query_stripped = merged_query.strip()
        else:
            merged_query_stripped = ""

        # If the model produced a non-empty merged query that is different from the current query,
        # trust it and use it (even if confidence is low), since the prompt requires it to be standalone.
        if merged_query_stripped and merged_query_stripped != query.strip():
            if referenced_query and referenced_query_number:
                print(f"✅ Identified previous query #{referenced_query_number}: '{referenced_query[:80]}...' (confidence: {confidence})")
            else:
                print(f"✅ Using merged query from LLM (confidence: {confidence})")
            print(f"🧩 Merged query: '{merged_query_stripped[:120]}...'")
            return merged_query_stripped

        # Otherwise, fall back to original query
        print("⏭️  No usable merged query produced, using original query")
        return query

    except Exception as e:
        print(f"❌ Error in context extraction: {e}")
        return query
