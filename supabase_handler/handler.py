"""
Main handler for Supabase queries
Routes between SQL and semantic search based on query analysis
"""

import chainlit as cl
import asyncio
from typing import List, Dict, Any
import re
import pandas as pd
from utils.chart_utils import create_chart
from supabase_handler.query_analyzer import analyze_query_type
from supabase_handler.sql_query import execute_sql_query
from supabase_handler.semantic_search import execute_semantic_search
from supabase_handler.query_context import (
    detect_reference_to_previous_data,
    extract_previous_query_context,
    extract_query_parameters_from_text
)
from services.openai import get_openai_service
from utils.message_utils import build_system_message, build_user_message, manage_token_budget, format_chat_history
from utils.prompts import get_base_system_prompt
import json

openai_service = get_openai_service()


async def handle_supabase_query(
    query: str, 
    chat_history: list, 
    loading_msg: cl.Message = None,
    disease_name: str = ""
):
    """
    Handle Supabase queries - routes to SQL or semantic search
    
    Args:
        query: User's query text
        chat_history: Previous conversation history
        loading_msg: Optional existing loading message
        disease_name: Disease name from chat profile (e.g., "Crohn's Disease")
    """
    try:
        if loading_msg is None:
            loading_msg = cl.Message(content="🤖 Analyzing your question...")
            await loading_msg.send()
            print("✅ Created loading message")
        
        # Initialize defaults and cap history to avoid oversized prompts
        results: List[Dict[str, Any]] = []
        MAX_HISTORY_MESSAGES = 12
        MAX_HISTORY_CHARS = 12000

        # Prepare compact recent chat history
        recent_history = (chat_history or [])[-MAX_HISTORY_MESSAGES:]
        history_text = format_chat_history(recent_history, exclude_last=False) if recent_history else ""
        if len(history_text) > MAX_HISTORY_CHARS:
            history_text = history_text[-MAX_HISTORY_CHARS:]

        # Discover available tables for this disease
        from supabase_handler.table_discovery import discover_tables_for_disease
        available_tables = discover_tables_for_disease(disease_name)

        # Step 0: Check if query references previous data/records
        references_previous_data = detect_reference_to_previous_data(query)
        previous_query_context = None
        previous_results = None
        
        if references_previous_data:
            print("🔍 Detected reference to previous data/records")
            loading_msg.content = "🔍 Identifying previous query context..."
            await loading_msg.update()
            
            # Try to get previous query context from chat history
            previous_query_context = await extract_previous_query_context(
                query, chat_history, disease_name
            )
            
            if previous_query_context:
                original_query = previous_query_context.get("original_query")
                print(f"📋 Found previous query: '{original_query[:100]}...'")
                
                # Extract parameters from the previous query
                loading_msg.content = "🔍 Extracting previous query parameters..."
                await loading_msg.update()
                
                previous_params = await extract_query_parameters_from_text(
                    original_query,
                    disease_name=disease_name,
                    available_tables=available_tables
                )
                
                print(f"📊 Previous query parameters: {previous_params}")
                
                # Re-fetch the data using the previous query parameters
                loading_msg.content = "🔄 Re-fetching previous records..."
                await loading_msg.update()
                
                previous_query_type = previous_params.get("query_type")
                previous_tables = previous_params.get("selected_tables")
                previous_filters = previous_params.get("filters", {})
                
                # Re-execute the previous query to get the data
                if previous_query_type == "sql":
                    print("📊 Re-executing SQL query from previous context...")
                    previous_results = await execute_sql_query(
                        original_query,
                        selected_tables=previous_tables,
                        available_tables=available_tables
                    )
                    print(f"✅ Re-fetched {len(previous_results)} records from previous query")
                elif previous_query_type == "semantic_records":
                    print("🧠 Re-executing semantic record search from previous context...")
                    previous_results = await execute_semantic_search(
                        original_query,
                        top_k=1000,
                        return_text=False,
                        selected_tables=previous_tables,
                        available_tables=available_tables
                    )
                    print(f"✅ Re-fetched {len(previous_results)} records from previous query")
                else:
                    print(f"⚠️  Previous query type '{previous_query_type}' not supported for re-fetching")
            else:
                # Try to get from user session (stored metadata)
                print("🔍 Checking user session for previous query metadata...")
                session_key = "last_query_metadata"
                stored_metadata = cl.user_session.get(session_key)
                
                if stored_metadata:
                    print(f"📋 Found stored query metadata: {stored_metadata.get('original_query', '')[:100]}...")
                    previous_params = stored_metadata.get("parameters", {})
                    original_query = stored_metadata.get("original_query", "")
                    
                    # Re-fetch using stored parameters
                    loading_msg.content = "🔄 Re-fetching previous records..."
                    await loading_msg.update()
                    
                    previous_query_type = previous_params.get("query_type")
                    previous_tables = previous_params.get("selected_tables")
                    
                    if previous_query_type == "sql":
                        previous_results = await execute_sql_query(
                            original_query,
                            selected_tables=previous_tables,
                            available_tables=available_tables
                        )
                    elif previous_query_type == "semantic_records":
                        previous_results = await execute_semantic_search(
                            original_query,
                            top_k=1000,
                            return_text=False,
                            selected_tables=previous_tables,
                            available_tables=available_tables
                        )
                    
                    if previous_results:
                        print(f"✅ Re-fetched {len(previous_results)} records from stored metadata")
                else:
                    print("⚠️  Could not find previous query context in history or session")

        # Step 1: Analyze query to decide between SQL and semantic search, and which tables to use
        print("📊 Step 1: Analyzing query type and table selection...")
        await loading_msg.update()

        # Optional pre-step: refine user query using LLM with column context
        async def _llm_improve_user_query(q: str, tables_ctx: list[dict], openai_service) -> str | None:
            try:
                from supabase_handler.service import SupabaseService
                client = SupabaseService.get_client()
                
                # Build compact columns inventory and sample data across tables
                table_columns = {}
                table_samples = {}
                
                for t in tables_ctx or []:
                    name = t.get("table_name") or t.get("schema_name") or "unknown"
                    cols = t.get("columns") or []
                    table_columns[name] = cols
                    
                    # Fetch sample data (head 3-5 records) to show actual data format
                    try:
                        sample_response = client.table(name).select("*").limit(5).execute()
                        if sample_response.data and len(sample_response.data) > 0:
                            # Remove embedding and large text fields from samples
                            cleaned_samples = []
                            for record in sample_response.data[:3]:  # Limit to 3 samples
                                cleaned = {k: v for k, v in record.items() 
                                          if k not in ["procedure_embedding", "text_representation", "created_at"]}
                                cleaned_samples.append(cleaned)
                            table_samples[name] = cleaned_samples
                    except Exception as e:
                        print(f"⚠️  Could not fetch sample data for {name}: {e}")
                        table_samples[name] = []

                prompt = {
                    "role": "user",
                    "content": f"""
                    You are a query refinement assistant.
                    Goal: rewrite the user's query to be explicit about aggregation (sum/mean/count)
                    and grouping granularity (e.g., by month when a single year is specified, or by year
                    for multi-year ranges) based on available columns but only when there is a clear intent to aggregate.

                    CRITICAL DATA FORMAT RULES (MUST FOLLOW):
                    All text fields in the database are stored in LOWERCASE and WITHOUT DIACRITICS/ACCENTS.
                    When refining the query, ensure that any region, state, month, or other text field references
                    follow this format:
                    - Region names: "southeast" (NOT "Southeast" or "Southeast")
                    - State names: "sp" (NOT "SP" or "São Paulo")
                    - Month names: "april" (NOT "April" or "Abril")
                    - Gender values: "f" for female, "m" for male (NOT "female" or "male")
                    - All text values must be lowercase and without accents
                    - Examples:
                      * "Southeast region" → "southeast region"
                      * "São Paulo" → "sao paulo" or "sp"
                      * "April" → "april"
                      * "Northeast" → "northeast"
                      * "female" → "f"
                      * "male" → "m"

                    IMPORTANT: Look at the SAMPLE DATA below to understand the exact format of values in the database.
                    Use the sample data to match the exact format (e.g., if gender is "f" in samples, use "f" not "female").

                    Rules:
                    - If the user explicitly asks to sum/average/count, keep that intent and prefer a single aggregated value
                      unless they also ask to split (e.g., "by month").
                    - If the user specifies a single year and does NOT ask to sum/average/count, prefer splitting by month
                      when a "month" column exists.
                    - If multiple years are mentioned and no aggregate is specified, prefer showing a trend by year.
                    - Use only columns that exist in the provided inventory.
                    - Do not invent columns.
                    - Preserve the user's core intent and vocabulary.
                    - Do not specify the table name yourself if it is not in the user query.
                    - If the query does not ask for records then do not change it leave it as it is
                    - If the query is for the textual data then don't change it (like give study example or cases using data you have) then do not change it leave it as it is .
                    - Do not invent columns.
                    - IMPORTANT: When mentioning regions, states, months, gender, or any text fields, use the EXACT format shown in the sample data below.

                    Return ONLY JSON:
                    {{
                      "refined_query": "..."
                    }}

                    USER QUERY:
                    {q}

                    AVAILABLE TABLE COLUMNS:
                    {json.dumps(table_columns, indent=2)}

                    SAMPLE DATA (showing actual data format from database):
                    {json.dumps(table_samples, indent=2)}
                    """
                }

                resp = await openai_service.client.chat.completions.create(
                    model="gpt-5-nano",
                    messages=[prompt],
                    response_format={"type": "json_object"}
                )
                raw = resp.choices[0].message.content or "{}"
                obj = json.loads(raw)
                refined = obj.get("refined_query")
                if isinstance(refined, str) and len(refined.strip()) > 0:
                    return refined.strip()
                return None
            except Exception as e:
                print(f"⚠️  LLM query refinement failed: {e}")
                return None

        refined_query = await _llm_improve_user_query(query, available_tables, openai_service)
        if refined_query:
            print("✨ Using refined query from LLM for analysis")
            query = refined_query

        # Track if we generated a narrative (for hybrid queries)
        narrative_generated = False
        
        # Step 2: Execute appropriate query (or use previous results if available)
        if previous_results is not None:
            # When we have previous_results, use the tables from the previous query
            # Get previous query parameters from context or stored metadata
            if previous_query_context:
                previous_params = await extract_query_parameters_from_text(
                    previous_query_context.get("original_query", ""),
                    disease_name=disease_name,
                    available_tables=available_tables
                )
            else:
                # Get from stored metadata
                stored_metadata = cl.user_session.get("last_query_metadata")
                if stored_metadata:
                    previous_params = stored_metadata.get("parameters", {})
                else:
                    previous_params = {}
            
            # Use previous query's table selection and query type
            query_type = previous_params.get("query_type", "sql")
            selected_tables = previous_params.get("selected_tables", [])
            print(f"✅ Using previous query context: type={query_type}, tables={selected_tables}")
            # Use the re-fetched previous results
            print("📊 Using re-fetched previous results for new query processing...")
            results = previous_results
            
            # Extract filters from the NEW query to apply to previous results
            print("🔍 Extracting filters from new query to apply to previous results...")
            loading_msg.content = "🔍 Extracting filters from new query..."
            await loading_msg.update()
            
            new_query_params = await extract_query_parameters_from_text(
                query,
                disease_name=disease_name,
                available_tables=available_tables
            )
            new_filters = new_query_params.get("filters", {})
            
            # Apply new filters to previous results (post-filtering)
            if new_filters:
                print(f"🔎 Applying new filters to previous results: {new_filters}")
                loading_msg.content = "🔎 Applying filters to previous data..."
                await loading_msg.update()
                
                filtered_results = []
                for record in results:
                    match = True
                    
                    # Apply state filter
                    if new_filters.get("state"):
                        state_value = new_filters["state"]
                        record_state = record.get("state", "").lower() if record.get("state") else ""
                        if isinstance(state_value, list):
                            if record_state not in [s.lower() for s in state_value]:
                                match = False
                        elif record_state != str(state_value).lower():
                            match = False
                    
                    # Apply region filter
                    if match and new_filters.get("region"):
                        region_value = str(new_filters["region"]).lower()
                        record_region = record.get("region", "").lower() if record.get("region") else ""
                        if record_region != region_value:
                            match = False
                    
                    # Apply year filter
                    if match and new_filters.get("year"):
                        year_filter = new_filters["year"]
                        record_year = record.get("year")
                        if record_year is not None:
                            if isinstance(year_filter, dict):
                                if "gte" in year_filter and record_year < year_filter["gte"]:
                                    match = False
                                if "lte" in year_filter and record_year > year_filter["lte"]:
                                    match = False
                            elif isinstance(year_filter, int) and record_year != year_filter:
                                match = False
                        else:
                            match = False
                    
                    # Apply month filter
                    if match and new_filters.get("month"):
                        month_value = str(new_filters["month"]).lower()
                        record_month = record.get("month", "").lower() if record.get("month") else ""
                        if record_month != month_value:
                            match = False
                    
                    # Apply gender filter
                    if match and new_filters.get("gender"):
                        gender_value = str(new_filters["gender"]).lower()
                        # Normalize gender value
                        if gender_value in ["female", "f"]:
                            gender_value = "f"
                        elif gender_value in ["male", "m"]:
                            gender_value = "m"
                        record_gender = record.get("gender", "").lower() if record.get("gender") else ""
                        if record_gender != gender_value:
                            match = False
                    
                    # Apply specialty filter
                    if match and new_filters.get("specialty"):
                        specialty_value = str(new_filters["specialty"]).lower()
                        record_specialty = record.get("specialty", "").lower() if record.get("specialty") else ""
                        if specialty_value not in record_specialty and record_specialty not in specialty_value:
                            match = False
                    
                    # Apply procedure filter
                    if match and new_filters.get("procedure"):
                        procedure_value = str(new_filters["procedure"]).lower()
                        record_procedure = record.get("procedure", "").lower() if record.get("procedure") else ""
                        record_main_procedure = record.get("main_procedure", "").lower() if record.get("main_procedure") else ""
                        if procedure_value not in record_procedure and procedure_value not in record_main_procedure:
                            match = False
                    
                    if match:
                        filtered_results.append(record)
                
                results = filtered_results
                print(f"✅ Applied filters: {len(results)} records remain (from {len(previous_results)} original records)")
            else:
                print("ℹ️  No additional filters found in new query, using all previous results")
            
            # Analyze the new query ONLY to determine visualization intent (not table selection)
            # We already have the tables from previous query
            _, _, needs_visualization = await analyze_query_type(
                query,
                disease_name=disease_name,
                available_tables=available_tables
            )
            print(f"✅ New query analysis: needs_visualization={needs_visualization}")
            
            # Generate narrative if needed (similar to SQL query flow)
            if results:
                print("🧠 Generating narrative response for query on previous data...")
                loading_msg.content = "🤖 Analyzing patterns and generating insights..."
                await loading_msg.update()
                
                try:
                    # Extract insights from records
                    insights = extract_insights_from_records(results)
                    print(f"✅ Insights extracted: {len(insights)} characters")
                    
                    # Get top K records for context (limit to avoid token overflow)
                    TOP_K_FOR_LLM = 1000
                    top_records = results[:TOP_K_FOR_LLM]
                    
                    # Generate narrative response using GPT (streaming)
                    print("📝 Calling GPT to generate narrative...")
                    narrative_generated = await generate_hybrid_narrative(
                        query=query,
                        insights=insights,
                        top_records=top_records,
                        total_records=len(results)
                    )
                    
                    if narrative_generated:
                        print("✅ Narrative response generated and displayed")
                    else:
                        print("⚠️  Narrative generation failed - no narrative to display")
                except Exception as e:
                    print(f"❌ Error in narrative generation flow: {e}")
                    import traceback
                    traceback.print_exc()
        else:
            # No previous results - analyze the new query to determine query type and table selection
            print("📊 Step 1: Analyzing query type and table selection...")
            await loading_msg.update()
            
            query_type, selected_tables, needs_visualization = await analyze_query_type(
                query, 
                disease_name=disease_name,
                available_tables=available_tables
            )
            print(f"✅ Query type determined: {query_type}")
            print(f"✅ Selected tables: {selected_tables}")
            
            if query_type == "sql":
                print("📊 Step 2: Executing SQL query...")
                loading_msg.content = "🔍 Searching database records..."
                await loading_msg.update()
                results = await execute_sql_query(query, selected_tables=selected_tables, available_tables=available_tables)
                print(f"✅ SQL query executed. Results: {len(results)} records")
            
            # Check if results are aggregate results
            is_aggregate = results and any(r.get("_is_aggregate", False) for r in results)
            
            # Step 2.5: Generate hybrid response (summary + narrative) if we have results
            if results:
                if is_aggregate:
                    # Handle aggregate results - send to GPT with query
                    print("📊 Step 2.5: Processing aggregate results...")
                    loading_msg.content = "🤖 Generating insights from data..."
                    await loading_msg.update()
                    
                    # Format aggregate results for GPT
                    aggregate_text = format_aggregate_results(results)
                    
                    # Generate narrative from aggregate results (streaming)
                    narrative_generated = await generate_aggregate_narrative(
                        query=query,
                        aggregate_results=aggregate_text
                    )
                    
                    if narrative_generated:
                        print("✅ Aggregate narrative generated and displayed")
                else:
                    # Regular results - extract insights and generate narrative
                    print("🧠 Step 2.5: Generating hybrid response (summary + narrative)...")
                    loading_msg.content = "🤖 Analyzing patterns and generating insights..."
                    await loading_msg.update()
                    
                    try:
                        # Extract insights from records
                        insights = extract_insights_from_records(results)
                        print(f"✅ Insights extracted: {len(insights)} characters")
                        
                        # Get top K records for context (limit to avoid token overflow)
                        TOP_K_FOR_LLM = 1000
                        top_records = results[:TOP_K_FOR_LLM]
                        
                        # Generate narrative response using GPT (streaming)
                        print("📝 Calling GPT to generate narrative...")
                        narrative_generated = await generate_hybrid_narrative(
                            query=query,
                            insights=insights,
                            top_records=top_records,
                            total_records=len(results)
                        )
                        
                        if narrative_generated:
                            print("✅ Narrative response generated and displayed")
                        else:
                            print("⚠️  Narrative generation failed - no narrative to display")
                    except Exception as e:
                        print(f"❌ Error in narrative generation flow: {e}")
                        import traceback
                        traceback.print_exc()
            elif query_type == "semantic_text":
                print("🧠 Step 2: Executing semantic TEXT search...")
                loading_msg.content = "🔍 Gathering relevant context..."
                await loading_msg.update()

                # Get selected tables from query analyzer
                from supabase_handler.table_discovery import discover_tables_for_disease
                if not available_tables:
                    available_tables = discover_tables_for_disease(disease_name)

                results = await execute_semantic_search(
                    query, 
                    top_k=2500,
                    return_text=True,
                    text_column="text_representation",
                    selected_tables=selected_tables,
                    available_tables=available_tables
                )

                # If nothing found — fallback
                from anthropic import Anthropic
                import os

                # claude_client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
                

                # Step 2: If no text was found, fallback to a generic explanation
                if not results:
                    loading_msg.content = "💭 No text found, generating helpful explanation..."
                    await loading_msg.update()

                    msg = cl.Message(content="")
                    await msg.send()

                    stream = await openai_service.stream_chat_completion(
                        messages=messages,
                        model="gpt-4o",
                        temperature=0.2,
                    
                    )
                    
                    async for part in stream:
                        if part.choices and part.choices[0].delta:
                            delta = part.choices[0].delta.content
                            if delta:
                                await msg.stream_token(delta)

                    # ---- Final update ----
                    await msg.update()
                    await loading_msg.remove()
                    return

                # with claude_client.messages.stream(
                #     max_tokens=2000,
                #     temperature=0.2,
                #     messages=[{"role": "user", "content": user_prompt}],
                #     model="claude-sonnet-4-5",
                # ) as stream:

                #     for text in stream.text_stream:
                #         if text:
                #             await msg.stream_token(text)

                # await msg.update()
                # await loading_msg.remove()
                # return


                # Step 3: Generate AI-written answer using the text context
                loading_msg.content = "🧠 Summarizing context..."
                await loading_msg.update()

                # Use the capped history_text computed earlier
                # (Avoid reformatting and exceeding model context limits)
                # history_text already contains recent messages and is char-capped
                
                # Get current date for context
                from datetime import datetime
                current_date = datetime.now()
                current_year = current_date.year
                
                # Extract context from results (capped to avoid oversized prompts)
                MAX_CONTEXT_RECORDS = 25
                MAX_CONTEXT_CHARS = 20000
                if results:
                    texts = []
                    for r in results[:MAX_CONTEXT_RECORDS]:
                        t = r.get("text") if isinstance(r, dict) else None
                        if t:
                            texts.append(t)
                    context = "\n\n".join(texts)
                    if len(context) > MAX_CONTEXT_CHARS:
                        context = context[:MAX_CONTEXT_CHARS] + "\n\n..."
                else:
                    context = "No context was found in the database."
                
                # Hardcoded list of all available datasets for Crohn's Disease
                dataset_names = [
                    'EW Hospitalizations',
                    'EW ANS Hospitalizations',
                    'EW Outpatients',
                    'EW Out Specialty',
                    'EW Outpatients Drug Distribution'
                ]
                
                datasets_text = "\n".join([f"- **{ds}**" for ds in dataset_names])
                
                # Build system prompt with base prompt, date context, and formatted sections
                base_prompt = get_base_system_prompt()
                system_prompt = f"""{base_prompt}

CURRENT DATE CONTEXT:
- Current date: {current_date.strftime('%Y-%m-%d')}
- Current year: {current_year}
- When user mentions "last year" or "last years", calculate from current year backwards
- Example: If current year is {current_year}, "last 4 years" means {current_year - 3} to {current_year}

Chat history:
{history_text if history_text else "No previous conversation history."}

Current user query: {query}

Context from RAG:
**IMPORTANT: The following records are provided FOR CONTEXT ONLY, display them if the query demands it else dont.**
- **Available Datasets**: The following datasets are available for Crohn's Disease:
{datasets_text}
- **Disease**: Crohn's disease
- **Purpose**: Use these records to understand patterns, trends, and data structure to inform your response

{context}
"""

                messages = [
                    build_system_message(system_prompt),
                    build_user_message(query)
                ]

                msg = cl.Message(content="")
                await msg.send()

                # Define user_prompt for the Claude streaming call (was previously undefined)
                user_prompt = f"""
                You are a helpful assistant.
                User query: {query}

                Context:
                {context}
                """

                stream = await openai_service.stream_chat_completion(
                    messages=messages,
                    model="gpt-4o",
                    temperature=0.2,
                )
                
                async for part in stream:
                        if part.choices and part.choices[0].delta:
                            delta = part.choices[0].delta.content
                            if delta:
                                await msg.stream_token(delta)

                # ---- Final update ----
                await msg.update()
                await loading_msg.remove()
                return

                # with claude_client.messages.stream(
                #     max_tokens=2000,
                #     temperature=0.2,
                #     messages=[{"role": "user", "content": user_prompt}],
                #     model="claude-sonnet-4-5",
                # ) as stream:

                #     for text in stream.text_stream:
                #         if text:
                #             await msg.stream_token(text)

                # await msg.update()
                # await loading_msg.remove()
                # return

            elif query_type == "semantic_records":
                print("🧠 Step 2: Executing semantic RECORD search...")
                loading_msg.content = "🔍 Searching similar procedures in the database..."
                await loading_msg.update()

                # Ensure available_tables exist
                from supabase_handler.table_discovery import discover_tables_for_disease
                if not available_tables:
                    available_tables = discover_tables_for_disease(disease_name)

                # Run semantic search to retrieve records (not just text)
                results = await execute_semantic_search(
                query,
                top_k=1000,
                return_text=False,
                selected_tables=selected_tables,
                available_tables=available_tables
            )

            print(f"✅ Semantic record search executed. Results: {len(results)} records")

            # Post-filter by year range if present in query
            def _extract_year_range(text: str) -> tuple[int | None, int | None]:
                years = [int(y) for y in re.findall(r"\b(19\d{2}|20\d{2})\b", text)]
                if len(years) >= 2:
                    return (min(years), max(years))
                elif len(years) == 1:
                    return (years[0], years[0])
                return (None, None)

            y_min, y_max = _extract_year_range(query)
            if results and (y_min is not None or y_max is not None):
                filtered = []
                for r in results:
                    year_val = r.get("year")
                    if year_val is None:
                        continue
                    if y_min is not None and year_val < y_min:
                        continue
                    if y_max is not None and year_val > y_max:
                        continue
                    filtered.append(r)
                results = filtered
                print(f"🔎 Filtered by year range {y_min}..{y_max}: {len(results)} records remain")

            # Build chart dataframe by deriving metric/group from the user query
            def _infer_chart_fields_from_query(q: str, cols: List[str]) -> dict:
                ql = q.lower()

                # Intent words
                wants_count = any(k in ql for k in ["count", "number of", "how many"])
                wants_avg = any(k in ql for k in ["average", "avg", "mean"])
                wants_sum = any(k in ql for k in ["sum", "total"]) or ("approved value" in ql)
                wants_trend = any(k in ql for k in ["trend", "over time", "year by year", "annual"]) or bool(re.findall(r"\b(19\d{2}|20\d{2})\b", ql))

                # Detect if a single year is mentioned
                years_mentioned = [int(y) for y in re.findall(r"\b(19\d{2}|20\d{2})\b", ql)]
                single_year = len(set(years_mentioned)) == 1

                # Group candidates ordered by intent
                group_candidates = [
                    ("year", ["year", "over time", "year by year", "annual", "trend"]),
                    ("month", ["month", "monthly"]),
                    ("state", ["by state", "per state", "states", "uf", "state"]),
                    ("region", ["region", "by region", "per region"]),
                    ("gender", ["gender", "sex", "by gender"]),
                    ("specialty", ["specialty", "by specialty"]),
                    ("procedure", ["procedure", "procedures", "by procedure"]),
                    ("drug", ["drug", "medication", "medicine", "by drug"]),
                    ("sku", ["sku", "item code"]),
                    ("icd_description", ["icd", "diagnosis", "icd description"]),
                ]

                group_field = None
                # Granularity rules:
                # - Explicit aggregate words with no explicit grouping → prefer single aggregated value (no group)
                if (wants_sum or wants_avg or wants_count) and not any(k in ql for k in ["by ", "per ", "group", "split", "distribution", "month", "year", "state", "region", "gender", "specialty", "procedure", "drug", "sku", "icd"]):
                    group_field = None
                # - Single year, no aggregate words → prefer monthly split when month exists
                elif single_year and not (wants_sum or wants_avg or wants_count) and "month" in cols:
                    group_field = "month"
                # - Trend intent → group by year
                elif wants_trend and "year" in cols:
                    group_field = "year"
                else:
                    # Keyword-driven grouping
                    for field, keywords in group_candidates:
                        if field in cols and any(k in ql for k in keywords):
                            group_field = field
                            break
                # Fallback if nothing matched but year exists and query includes years → year grouping
                if group_field is None and "year" in cols and bool(re.findall(r"\b(19\d{2}|20\d{2})\b", ql)):
                    group_field = "year"

                # Metric detection via synonyms
                metric_map = [
                    ("procedures", ["procedure", "procedures", "exams", "consultations", "visits"]),
                    ("patients", ["patients", "new patients", "new_patients"]),
                    ("hospitalizations", ["hospitalizations", "admissions", "inpatient"]),
                    ("dispensed_units", ["dispensed", "units", "quantity"]),
                    ("approved_value", ["approved value", "amount", "cost", "value", "expenses", "spend"]),
                    ("deaths", ["deaths", "mortality"]),
                    ("readmissions", ["readmissions"]),
                    ("avg_age", ["age", "avg age", "average age"]),
                    ("avg_stay", ["length of stay", "stay", "avg stay", "average stay"]),
                ]

                metric_field = None
                for field, keywords in metric_map:
                    if field in cols and any(k in ql for k in keywords):
                        metric_field = field
                        break

                # Aggregation function
                aggregate = None
                if wants_count:
                    aggregate = "count"
                elif wants_avg:
                    aggregate = "mean"
                elif wants_sum:
                    aggregate = "sum"
                else:
                    # Default sensible aggregation for numeric metrics
                    aggregate = "sum" if metric_field else "count"

                return {
                    "group_field": group_field,
                    "metric_field": metric_field,
                    "aggregate": aggregate,
                }

            async def _llm_refine_chart_intent(df: pd.DataFrame, q: str, openai_service) -> dict | None:
                """
                Ask the LLM to propose group_field, metric_field, and aggregate based on
                the user query and the available dataframe columns. Returns a dict or None.
                """
                try:
                    # Build a compact schema and sample values to ground choices
                    column_types = {col: str(dtype) for col, dtype in df.dtypes.items()}
                    sample_rows = df.head(10).to_dict(orient="records")

                    prompt = {
                        "role": "user",
                        "content": f"""
                        You are a data analysis assistant.
                        Given the user's query and the available dataframe columns, choose:
                        1) group_field: the categorical or temporal column to group by
                        2) metric_field: the numeric column to aggregate (if applicable)
                        3) aggregate: one of [sum, mean, count]

                        Follow the user's intent strictly (e.g., 'by state', 'over time', 'average', 'count').
                        Prefer meaningful dimensions present in the columns. If no numeric metric is appropriate,
                        use count.

                        USER QUERY:
                        {q}

                        AVAILABLE COLUMNS AND TYPES:
                        {json.dumps(column_types)}

                        SAMPLE ROWS (first 10):
                        {json.dumps(sample_rows)}

                        Return ONLY JSON:
                        {{
                          "group_field": "..." | null,
                          "metric_field": "..." | null,
                          "aggregate": "sum" | "mean" | "count"
                        }}
                        """
                    }

                    resp = await openai_service.client.chat.completions.create(
                        model="gpt-4o-mini",
                        messages=[prompt],
                        temperature=0.1,
                        response_format={"type": "json_object"}
                    )
                    raw = resp.choices[0].message.content or "{}"
                    choice = json.loads(raw)
                    group_field = choice.get("group_field")
                    metric_field = choice.get("metric_field")
                    aggregate = choice.get("aggregate")

                    # Validate selections exist in df
                    if group_field and group_field not in df.columns:
                        group_field = None
                    if metric_field and metric_field not in df.columns:
                        metric_field = None
                    if aggregate not in ["sum", "mean", "count"]:
                        aggregate = "sum"

                    return {
                        "group_field": group_field,
                        "metric_field": metric_field,
                        "aggregate": aggregate,
                    }
                except Exception as e:
                    print(f"⚠️  LLM chart intent refinement failed: {e}")
                    return None

            chart_df = None
            try:
                if results:
                    df_tmp = pd.DataFrame(results)
                    cols = list(df_tmp.columns)
                    intent = _infer_chart_fields_from_query(query, cols)
                    group_field = intent.get("group_field")
                    metric_field = intent.get("metric_field")
                    aggregate = (intent.get("aggregate") or "sum").lower()

                    # If no group inferred but year exists and the query contains years, use year
                    if not group_field and "year" in cols and bool(re.findall(r"\b(19\d{2}|20\d{2})\b", query.lower())):
                        group_field = "year"

                    # If intent is weak or invalid, ask LLM to refine based on columns and samples
                    if (not group_field) or (metric_field is None and aggregate != "count"):
                        refined = await _llm_refine_chart_intent(df_tmp, query, openai_service)
                        if refined:
                            group_field = refined.get("group_field") or group_field
                            metric_field = refined.get("metric_field") or metric_field
                            aggregate = refined.get("aggregate") or aggregate

                    # Single aggregated value (no grouping)
                    if not group_field:
                        # Choose metric if missing and aggregation is not count
                        if not metric_field and aggregate != "count":
                            for m in ["procedures", "patients", "hospitalizations", "dispensed_units", "approved_value", "readmissions"]:
                                if m in cols:
                                    metric_field = m
                                    break
                        # Compute single value
                        if aggregate == "count" or not metric_field:
                            value = int(len(df_tmp))
                            label = "Total"
                        else:
                            df_tmp[metric_field] = pd.to_numeric(df_tmp[metric_field], errors="coerce")
                            if aggregate == "sum":
                                value = float(df_tmp[metric_field].sum())
                            elif aggregate == "mean":
                                value = float(df_tmp[metric_field].mean())
                            else:
                                value = float(df_tmp[metric_field].sum())
                            # Use year label if a single year filter was applied
                            label = str(y_min) if (y_min is not None and y_max is not None and y_min == y_max) else "Total"
                        chart_df = pd.DataFrame({"label": [label], (metric_field or "count"): [value]})
                        print(f"📈 Prepared single-value chart: label='{label}' metric='{metric_field or 'count'}' agg='{aggregate}' value={value}")
                    elif group_field in cols:
                        if metric_field and metric_field in cols and aggregate != "count":
                            # numeric aggregation
                            df_tmp[metric_field] = pd.to_numeric(df_tmp[metric_field], errors="coerce")
                            chart_df = df_tmp.groupby(group_field)[metric_field].agg(aggregate).reset_index()
                            chart_df.columns = [group_field, metric_field]
                            print(f"📈 Prepared chart dataframe: group='{group_field}' metric='{metric_field}' agg='{aggregate}'")
                        else:
                            # count aggregation
                            chart_df = df_tmp.groupby(group_field).size().reset_index(name="count")
                            print(f"📈 Prepared chart dataframe: group='{group_field}' metric='count' agg='count'")
                    else:
                        # Fallback: if year exists and common metrics exist, group by year
                        fallback_metrics = ["procedures", "patients", "hospitalizations", "dispensed_units", "approved_value"]
                        if "year" in cols:
                            for m in fallback_metrics:
                                if m in cols:
                                    df_tmp[m] = pd.to_numeric(df_tmp[m], errors="coerce")
                                    chart_df = df_tmp.groupby("year")[m].sum().reset_index()
                                    chart_df.columns = ["year", m]
                                    print(f"📈 Fallback chart dataframe by year metric='{m}'")
                                    break
            except Exception as ce:
                print(f"⚠️  Could not prepare chart dataframe: {ce}")


        # Step 3: Format results for LLM
        print(f"📝 Step 3: Formatting results... (Found {len(results)} records)")
        if not results:
            print("⚠️  No results found, generating empty response message")
            loading_msg.content = "🤖 Preparing response..."
            await loading_msg.update()
            
            system_prompt = """You are a helpful assistant that provides information about Crohn's disease data from multiple datasets.
            If no data is found, explain this clearly to the user and suggest alternative queries."""
            
            messages = [
                build_system_message(system_prompt),
                build_user_message(f"User query: {query}\n\nNo data was found in the database for this query.")
            ]
            
            msg = cl.Message(content="")
            
            stream = await openai_service.stream_chat_completion(
                messages=messages,
                model="gpt-5-nano"
            )
            
            first_token = True
            async for part in stream:
                if token := part.choices[0].delta.content or "":
                    if first_token:
                        await loading_msg.remove()
                        first_token = False
                    await msg.stream_token(token)
            
            await msg.update()
            return
        
        async def _build_auto_chart_config(df: pd.DataFrame, q: str, openai_service) -> Dict[str, Any] | None:
            """
            LLM-driven column + chart selector with safe fallback.
            """

            if df is None or df.empty:
                return None
            
            column_data_types = {col: str(dtype) for col, dtype in df.dtypes.items()}

            prompt = {
                "role": "user",
                "content": f"""
                You are a data visualization assistant.

                **CRITICAL HIERARCHY:**
                    1. **Data Integrity (Visualization Rules):** If the selected columns' data types conflict with the rules for the user's requested chart type (e.g., categorical X-axis requested for a Line Chart), you **MUST** ignore the request and choose the correct chart type (e.g., Bar Chart).
                    2. **User Query:** Only if the data types and rules allow it, follow the chart type suggested in the USER QUERY.

                **STRICTLY AVOID** selecting a chart type that misrepresents the data.

                USER QUERY:
                {q}

                AVAILABLE COLUMNS AND DATA TYPES:
                {column_data_types} 

                VISUALIZATION RULES:
                * **Line Chart:** Requires an ordered or temporal ('datetime64') X-axis. Used for showing trends over time or a continuous sequence.
                * **Bar/Column Chart:** Ideal for comparing discrete categories ('object' or 'category' X-axis) or ranking.
                * **Scatter Plot:** Used for showing the relationship between two continuous numeric variables ('int64' or 'float64').
                * **Pie Chart:** Use ONLY for showing parts of a whole where the number of categories is small (max 5-7).


                ANALYZE:
                1. Which column should be X-axis?
                2. Which column should be Y-axis (numeric)?
                3. Is a temporal column involved?
                4. Based on the USER QUERY, the data types, and the VISUALIZATION RULES, what chart type best fits the intent and ensures the resulting chart is **understandable**?
                5. Decide if aggregation is needed:
                    - If yes, specify which function: sum, mean, count, min, max.
                    - Aggregation should only be applied to numeric Y columns.
                    
                Return JSON only:

                {{
                "chart_type": "bar" | "line" | "scatter" | "pie",
                "x": "...",
                "y": "...",
                "aggregate": "sum" | "mean" | "count" | "min" | "max" | null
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

                raw = resp.choices[0].message.content or "{}"
                choice = json.loads(raw)


                x_col = choice.get("x")
                y_col = choice.get("y")
                chart_type = choice.get("chart_type", "bar")
                aggregation = choice.get("aggregate")

                # Validate model output
                if x_col not in df.columns or y_col not in df.columns:
                    raise ValueError("LLM produced invalid columns")

                # Perform aggregation if needed
                if aggregation and aggregation.lower() != "null":
                    df = df.groupby(x_col)[y_col].agg(aggregation).reset_index()
                    x_data = df[x_col].tolist()
                    y_data = df[y_col].tolist()
                else:
                    x_data = df[x_col].tolist()
                    y_data = df[y_col].tolist()

                # Build base chart config
                x_data = df[x_col].tolist()
                y_data = df[y_col].tolist()

                # Sort if bar
                if chart_type == "bar":
                    pairs = sorted(
                        zip(x_data, y_data),
                        key=lambda p: p[1] if p[1] is not None else float('-inf'),
                        reverse=True
                    )
                    if pairs:
                        x_data, y_data = zip(*pairs)

                title = f"{y_col.replace('_',' ').title()} by {x_col.replace('_',' ').title()}"
                labels = {"x": x_col.title(), "y": y_col.title()}

                return {
                    "chart_type": chart_type,
                    "title": title,
                    "x_data": list(x_data),
                    "y_data": list(y_data),
                    "labels": labels,
                }
            except Exception as e:
                print("\n🔥 LLM AUTO-CHART EXCEPTION ============================")
                print(f"Error Type: {type(e).__name__}")
                print(f"Message: {e}")

        # Display dataframe immediately after query execution (exact template from Chainlit docs)
        print(f"📊 Creating and displaying dataframe with {len(results)} records...")
        if results:
            try:
                # Remove procedure_embedding, text_representation, created_at, and internal flags from display
                columns_to_exclude = {"procedure_embedding", "text_representation", "created_at", "_is_aggregate"}
                display_results = []
                for record in results:
                    display_record = {k: v for k, v in record.items() if k not in columns_to_exclude}
                    display_results.append(display_record)
                
                # Create pandas DataFrame
                df = pd.DataFrame(display_results)
                # Capitalize state column values if it exists
                if "state" in df.columns:
                    df["state"] = df["state"].astype(str).str.upper()
                
                # Send dataframe using EXACT Chainlit template
                # The "No cloud storage" warning might be preventing display
                # Let's try the exact working pattern step by step
                try:
                    # Display all records - no limit
                    df_display = df
                    
                    # Try creating dataframe element and verify it's valid
                    dataframe_element = cl.Dataframe(data=df_display, display="inline", name="Dataframe")
                    
                    # Create elements list - EXACT as working example
                    elements = [dataframe_element]
                    
                    # Try sending message - EXACT pattern from working example
                    # This is the EXACT code that works in the user's example
                    # Check if we already showed a narrative (for hybrid queries)
                    if narrative_generated:
                        msg_content = f"**📊 Detailed Data Table ({len(results)} total records):**\n\n*Below is the complete dataset referenced in the analysis above.*"
                    else:
                        msg_content = f"**📊 Data ({len(results)} total records):**"
                    
                    # EXACT pattern: elements = [cl.Dataframe(...)] then await cl.Message(..., elements=elements).send()
                    dataframe_msg = cl.Message(
                        content=msg_content,
                        elements=elements
                    )
    
                    
                    await dataframe_msg.send()

                    # Attempt visualization only if applicable and needed
                    try:
                        if needs_visualization:
                            # Use chart_df if prepared during semantic_records, else fall back to full df
                            df_for_chart = None
                            try:
                                df_for_chart = chart_df if 'chart_df' in locals() and chart_df is not None else df
                            except Exception:
                                df_for_chart = df

                            # Ensure OpenAI client is available and await async chart builder
                            chart_config = await _build_auto_chart_config(df_for_chart, query, openai_service)
                            if chart_config:
                                fig = create_chart(chart_config)
                                if fig:
                                    await cl.Message(
                                        content=f"**{chart_config.get('title','Chart')}**",
                                        elements=[cl.Plotly(name="chart", figure=fig)]
                                    ).send()
                                    print("✅ Visualization generated and displayed")
                                else:
                                    print("⚠️ Chart figure creation returned None")
                            else:
                                print("ℹ️ No viable chart configuration for current data")
                        else:
                            print("ℹ️ Visualization not applicable based on query/data heuristics")
                    except Exception as viz_err:
                        print(f"❌ Error generating visualization: {viz_err}")
                        import traceback
                        traceback.print_exc()
                        
                except Exception as e:
                    print(f"❌ Error sending dataframe: {e}")
                    import traceback
                    traceback.print_exc()
                    
                    # Fallback: Send as text table
                    print("🔄 Falling back to text table format...")
                    try:
                        table_text = df.head(20).to_string()
                        await cl.Message(
                            content=f"**📊 Data ({len(results)} records, showing first 20):**\n\n```\n{table_text}\n```"
                        ).send()
                        print(f"✅ Data sent as text table (fallback)")
                    except Exception as e2:
                        print(f"❌ Text table also failed: {e2}")
            except Exception as e:
                print(f"❌ Error creating/displaying dataframe: {e}")
                import traceback
                traceback.print_exc()
        
    
        # Store query metadata in user session for future reference
        if results and len(results) > 0:
            try:
                # Extract current query parameters
                current_params = {
                    "query_type": query_type,
                    "selected_tables": selected_tables,
                    "filters": {},  # Could extract filters if needed
                    "needs_visualization": needs_visualization
                }
                
                # Store in user session
                metadata = {
                    "original_query": query,
                    "parameters": current_params,
                    "result_count": len(results)
                }
                cl.user_session.set("last_query_metadata", metadata)
                print(f"💾 Stored query metadata for future reference")
            except Exception as e:
                print(f"⚠️  Failed to store query metadata: {e}")
        
        # Remove loading message
        try:
            await loading_msg.remove()
        except:
            pass
        print("\n" + "="*80)
        print("✅ SUPABASE HANDLER - COMPLETE")
        print("="*80 + "\n")
        
    except Exception as e:
        print("\n" + "="*80)
        print("❌ SUPABASE HANDLER - ERROR")
        print("="*80)
        print(f"Error in Supabase handler: {e}")
        import traceback
        traceback.print_exc()
        try:
            if loading_msg:
                await loading_msg.remove()
        except:
            pass
        await cl.Message(content=f"Error: {str(e)}").send()


def format_results(results: List[Dict[str, Any]]) -> str:
    """
    Format database results as readable text for LLM
    
    Args:
        results: List of database records
        
    Returns:
        Formatted text string
    """
    if not results:
        return "No results found."
    
    # For large datasets, provide a summary + all records in a more compact format
    if len(results) > 50:
        # Summary first
        summary = f"Total records: {len(results)}\n\n"
        summary += "Sample of first 10 records:\n"
        summary += format_record_list(results[:10])
        summary += f"\n\n... (showing all {len(results)} records below) ...\n\n"
        summary += "All records:\n"
        summary += format_record_list(results)
        return summary
    else:
        return format_record_list(results)


def extract_insights_from_records(results: List[Dict[str, Any]]) -> str:
    """
    Extract key insights and statistics from records for LLM context.
    Computes totals and averages for ALL numeric fields.
    
    Args:
        results: List of database records
        
    Returns:
        Formatted insights string
    """
    if not results:
        return "No records to analyze."
    
    import pandas as pd
    import numpy as np
    
    # Convert to DataFrame for easier analysis
    df = pd.DataFrame(results)
    
    insights = []
    insights.append(f"**Data Summary:**")
    insights.append(f"- **Record Count:** {len(results):,}")
    
    # Year range if available
    if "year" in df.columns:
        years = df["year"].dropna()
        if len(years) > 0:
            insights.append(f"- Year range: {int(years.min())} - {int(years.max())}")
    
    # State distribution if available
    if "state" in df.columns:
        states = df["state"].dropna().unique()
        if len(states) > 0:
            insights.append(f"- States covered: {', '.join(states[:5])}{'...' if len(states) > 5 else ''}")
    
    # Find ALL numeric columns (exclude id, embeddings, etc.)
    excluded_cols = {"id", "procedure_embedding", "text_representation", "created_at", "similarity"}
    numeric_cols = []
    for col in df.columns:
        if col not in excluded_cols:
            if df[col].dtype in [np.int64, np.float64, np.int32, np.float32]:
                numeric_cols.append(col)
            elif df[col].dtype == 'object':
                # Try to convert to numeric
                try:
                    pd.to_numeric(df[col], errors='raise')
                    numeric_cols.append(col)
                except:
                    pass
    
    # Compute aggregations for all numeric fields
    insights.append(f"\n**Aggregations (All Numeric Fields):**")
    
    for col in sorted(numeric_cols):
        values = df[col].dropna()
        if len(values) > 0:
            col_name = col.replace('_', ' ').title()
            
            # For count fields (hospitalizations, patients, deaths, readmissions), show both total and average
            if col in ["hospitalizations", "patients", "deaths", "readmissions"]:
                total = int(values.sum())
                avg = float(values.mean())
                min_val = int(values.min())
                max_val = int(values.max())
                insights.append(f"- **{col_name}:**")
                insights.append(f"  - Total/Sum: {total:,}")
                insights.append(f"  - Average: {avg:,.1f}")
                insights.append(f"  - Range: {min_val:,} - {max_val:,}")
            # For average fields (avg_age, avg_stay, etc.), show average of averages
            elif col.startswith("avg_"):
                avg = float(values.mean())
                min_val = float(values.min())
                max_val = float(values.max())
                insights.append(f"- **{col_name}:**")
                insights.append(f"  - Average: {avg:.2f}")
                insights.append(f"  - Range: {min_val:.2f} - {max_val:.2f}")
            # For year, show range
            elif col == "year":
                min_val = int(values.min())
                max_val = int(values.max())
                insights.append(f"- **{col_name}:** Range: {min_val} - {max_val}")
            # For other numeric fields, show both sum and average
            else:
                total = float(values.sum())
                avg = float(values.mean())
                min_val = float(values.min())
                max_val = float(values.max())
                insights.append(f"- **{col_name}:**")
                insights.append(f"  - Total/Sum: {total:,.2f}")
                insights.append(f"  - Average: {avg:.2f}")
                insights.append(f"  - Range: {min_val:.2f} - {max_val:.2f}")
    
    # Trends if year is available
    if "year" in df.columns and "hospitalizations" in df.columns:
        year_hosp = df.groupby("year")["hospitalizations"].sum().sort_index()
        if len(year_hosp) > 1:
            first_year = year_hosp.iloc[0]
            last_year = year_hosp.iloc[-1]
            if first_year > 0:
                change_pct = ((last_year - first_year) / first_year) * 100
                insights.append(f"\n**Trend Analysis:**")
                insights.append(f"- Hospitalization trend: {change_pct:+.1f}% change from {int(year_hosp.index[0])} to {int(year_hosp.index[-1])}")
    
    return "\n".join(insights)


def format_aggregate_results(results: List[Dict[str, Any]]) -> str:
    """
    Format aggregate results as readable text for GPT.
    
    Args:
        results: List of aggregate result dictionaries
        
    Returns:
        Formatted text string
    """
    if not results:
        return "No aggregate results."
    
    formatted_lines = []
    for i, result in enumerate(results, 1):
        lines = [f"**Aggregate Result {i}:**"]
        
        # Remove internal flags
        clean_result = {k: v for k, v in result.items() if not k.startswith("_")}
        
        # Format each field
        for key, value in sorted(clean_result.items()):
            if value is not None:
                formatted_key = key.replace("_", " ").title()
                # Apply thousands separator only to numeric values
                if isinstance(value, int):
                    lines.append(f"  - {formatted_key}: {value:,}")
                elif isinstance(value, float):
                    if value.is_integer():
                        lines.append(f"  - {formatted_key}: {int(value):,}")
                    else:
                        lines.append(f"  - {formatted_key}: {value:,.2f}")
                elif isinstance(value, int):
                    lines.append(f"  - {formatted_key}: {value:,}")
                else:
                    # For strings and other types, don't use comma formatting
                    lines.append(f"  - {formatted_key}: {value}")
        
        formatted_lines.append("\n".join(lines))
    
    return "\n\n".join(formatted_lines)


async def generate_aggregate_narrative(
    query: str,
    aggregate_results: str
) -> bool:
    """
    Generate and stream a narrative response using GPT based on aggregate query results.
    
    Args:
        query: Original user query
        aggregate_results: Formatted aggregate results text
        
    Returns:
        True if narrative was successfully generated and displayed, False otherwise
    """
    
    system_prompt = """You are a medical data analyst assistant. Analyze the provided aggregate query results to generate a clear, informative narrative response that:
1. Directly answers the user's query using the aggregate data
2. Highlights key numbers and statistics
3. Provides context and interpretation
4. Mentions that a detailed aggregate data table is shown below

Keep the response concise (2-4 paragraphs) and focus on the specific numbers requested."""
    
    user_message = f"""User Query: "{query}"

Aggregate Results:
{aggregate_results}

Generate a narrative response that directly answers the user's query using these aggregate results. Be specific with numbers and provide clear interpretation."""
    
    try:
        messages = [
            build_system_message(system_prompt),
            build_user_message(user_message)
        ]
        
        # Create message for streaming
        msg = cl.Message(content="")
        
        # Stream the response
        stream = await openai_service.stream_chat_completion(
            messages=messages,
            model="gpt-5-nano",
         
        )
        
        async for part in stream:
            if token := part.choices[0].delta.content or "":
                await msg.stream_token(token)
        
        await msg.update()
        return True
        
    except Exception as e:
        print(f"❌ Error generating aggregate narrative: {e}")
        import traceback
        traceback.print_exc()
        return False


async def generate_hybrid_narrative(
    query: str,
    insights: str,
    top_records: List[Dict[str, Any]],
    total_records: int
) -> bool:
    """
    Generate and stream a narrative response using GPT based on insights and top records.
    
    Args:
        query: Original user query
        insights: Extracted insights from records
        top_records: Top K records for context
        total_records: Total number of records found
        
    Returns:
        True if narrative was successfully generated and displayed, False otherwise
    """
    
    # Format top records for context
    records_text = format_record_list(top_records[:10])  # Limit to 10 for token efficiency
    
    system_prompt = """You are a medical data analyst assistant. Analyze the provided data insights and sample records to generate a clear, informative narrative response that:
1. Directly addresses the user's query
2. Highlights key findings and patterns
3. Provides context and interpretation
4. Mentions that a detailed data table is shown below

Keep the response concise (2-4 paragraphs) and focus on actionable insights."""
    
    user_message = f"""User Query: "{query}"

Data Insights:
{insights}

Sample Records (showing top {len(top_records)} of {total_records} total records):
{records_text}

Generate a narrative response that explains what the data shows and answers the user's query. The full data table will be displayed below, so focus on interpretation and insights."""
    
    try:
        messages = [
            build_system_message(system_prompt),
            build_user_message(user_message)
        ]
        
        print(f"📤 Sending request to GPT-5-nano (insights: {len(insights)} chars, records: {len(top_records)})")
        
        # Create message for streaming
        msg = cl.Message(content="")
        
        # Stream the response
        stream = await openai_service.stream_chat_completion(
            messages=messages,
            model="gpt-5-nano",
        )
        
        async for part in stream:
            if token := part.choices[0].delta.content or "":
                await msg.stream_token(token)
        
        await msg.update()
        print("✅ Narrative streamed and displayed")
        return True
        
    except Exception as e:
        print(f"❌ Error generating narrative: {e}")
        import traceback
        traceback.print_exc()
        return False


def format_record_list(results: List[Dict[str, Any]]) -> str:
    """
    Format a list of records as text
    
    Args:
        results: List of database records
        
    Returns:
        Formatted text string
    """
    formatted_lines = []
    excluded_keys = {"procedure_embedding", "similarity", "text_representation", "created_at"}
    for i, record in enumerate(results, 1):
        lines = [f"Record {i}:"]
        for key, value in record.items():
            if key not in excluded_keys and value is not None:
                formatted_key = key.replace("_", " ").title()
                lines.append(f"  {formatted_key}: {value}")
        if "similarity" in record:
            lines.append(f"  Similarity Score: {record['similarity']:.3f}")
        formatted_lines.append("\n".join(lines))
    
    return "\n\n".join(formatted_lines)
