"""
Main handler for Supabase queries
Routes between SQL and semantic search based on query analysis
"""

import chainlit as cl
import asyncio
from typing import List, Dict, Any
import re
import pandas as pd
import traceback
from utils.chart_utils import create_chart
from supabase_handler.query_analyzer import analyze_query_type
from supabase_handler.sql_query import execute_sql_query
from supabase_handler.semantic_search import execute_semantic_search
from services.openai import get_openai_service
from services.db_service import get_db_pool
from utils.message_utils import build_system_message, build_user_message, format_chat_history, count_text_tokens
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
            loading_msg = cl.Message(content="Analyzing your question...")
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


        # Step 1: Analyze query to decide between SQL and semantic search, and which tables to use
        print("📊 Step 1: Analyzing query type and table selection...")
        await loading_msg.update()
        
        # Discover available tables for this disease
        from supabase_handler.table_discovery import discover_tables_for_disease
        available_tables = discover_tables_for_disease(disease_name)

        query_type, selected_tables, needs_visualization, column_error_reasoning, refined_query = await analyze_query_type(
            query, 
            disease_name=disease_name,
            available_tables=available_tables,
            chat_history=history_text
        )
        print(f"✅ Query type determined: {query_type}")
        print(f"✅ Selected tables: {selected_tables}")
        
        # Use refined query for SQL execution if refinement was applied
        if refined_query and refined_query != query:
            print(f"  ✨ Using refined query: {refined_query}")
            query = refined_query

        # Track if we generated a narrative (for hybrid queries)
        narrative_generated = False
        
        # Step 2: Execute appropriate query
        if query_type == "sql":
            print("📊 Step 2: Executing SQL query...")
            loading_msg.content = "Processing your request..."
            await loading_msg.update()
            
            # Create status callback to update loading message
            async def update_status(message: str):
                loading_msg.content = message
                await loading_msg.update()
            
            results = await execute_sql_query(
                query, 
                selected_tables=selected_tables, 
                available_tables=available_tables,
                status_callback=update_status
            )
            print(f"✅ SQL query executed. Results: {len(results)} records")
            
            # Check if results are aggregate results
            is_aggregate = results and any(r.get("_is_aggregate", False) for r in results)
            
            # Step 2.5: Generate hybrid response (summary + narrative) if we have results
            if results:
                if is_aggregate:
                    # Handle aggregate results - send to GPT with query
                    print("📊 Step 2.5: Processing aggregate results...")
                    loading_msg.content = "Thinking..."
                    await loading_msg.update()
                    
                    # Format aggregate results for GPT
                    aggregate_text = format_aggregate_results(results)
                    
                    # Generate narrative from aggregate results (streaming)
                    narrative_generated = await generate_aggregate_narrative(
                        query=query,
                        aggregate_results=aggregate_text,
                        chat_history=history_text
                    )
                    
                    if narrative_generated:
                        print("✅ Aggregate narrative generated and displayed")
                else:
                    # Regular results - extract insights and generate narrative
                    print("🧠 Step 2.5: Generating hybrid response (summary + narrative)...")
                    loading_msg.content = "Analyzing patterns and generating insights..."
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
                            total_records=len(results),
                            chat_history=history_text
                        )
                        
                        if narrative_generated:
                            print("✅ Narrative response generated and displayed")
                        else:
                            print("⚠️  Narrative generation failed - no narrative to display")
                    except Exception as e:
                        print(f"❌ Error in narrative generation flow: {e}")
                        traceback.print_exc()
        elif query_type == "semantic_text":
            print("🧠 Step 2: Executing semantic TEXT search...")
            loading_msg.content = "Gathering relevant information..."
            await loading_msg.update()

            # Get selected tables from query analyzer
            if not available_tables:
                available_tables = discover_tables_for_disease(disease_name)

            results = await execute_semantic_search(
                query, 
                top_k=500,
                return_text=True,
                text_column="text_representation",
                selected_tables=selected_tables,
                available_tables=available_tables,
            )

           
        
            # Step 2: If no text was found, fallback to a generic explanation
            if not results:
                loading_msg.content = "Generating helpful explanation..."
                await loading_msg.update()

                msg = cl.Message(content="")
                await msg.send()

                # Build messages for the fallback response
                system_prompt = f"You are a helpful assistant that provides information about medical data. If no specific data is found, provide a helpful explanation based on general knowledge But make sure to stay in the context of the disease {disease_name}"
                messages = [
                    build_system_message(system_prompt),
                    build_user_message(query)
                ]

                stream = await openai_service.stream_chat_completion(
                    messages=messages,
                    model="gpt-5-nano",
                    max_completion_tokens=8000,  # Increased for more detailed responses
                    temperature=0.2,
                )
                
                async for part in stream:
                    if part.choices and part.choices[0].delta:
                        delta = part.choices[0].delta.content
                        if delta:
                            await msg.stream_token(delta)

                # ---- Final update ----
                await loading_msg.remove()
                await msg.update()
                return

        
            loading_msg.content = "Finalizing response..."
            await loading_msg.update()

            
            # Get current date for context
            from datetime import datetime
            current_date = datetime.now()
            current_year = current_date.year
       
    
            if results:
                texts = []
                for r in results:
                    t = r.get("text") if isinstance(r, dict) else None
                    if t:
                        texts.append(t)
                context = "\n\n".join(texts)
            else:
                context = "No context was found in the database."
            
            # Dynamically get dataset names from available tables
            # Map schema names to display names
            schema_to_display_name = {
                "hospitalizations": "EW Hospitalizations",
                "ans_hospitalizations": "EW ANS Hospitalizations",
                "outpatients": "EW Outpatients",
                "out_specialty": "EW Out Specialty",
                "outpatients_drug_distribution": "EW Outpatients Drug Distribution"
            }
            
            # Get unique dataset names from available tables
            dataset_names = []
            if available_tables:
                seen_schemas = set()
                for table_info in available_tables:
                    schema_name = table_info.get("schema_name", "")
                    if schema_name and schema_name not in seen_schemas:
                        display_name = schema_to_display_name.get(schema_name, f"EW {schema_name.replace('_', ' ').title()}")
                        dataset_names.append(display_name)
                        seen_schemas.add(schema_name)
            
            # Fallback to default datasets if none found
            if not dataset_names:
                dataset_names = [
                    'EW Hospitalizations',
                    'EW ANS Hospitalizations',
                    'EW Outpatients',
                    'EW Out Specialty',
                    'EW Outpatients Drug Distribution'
                ]
            
            datasets_text = "\n".join([f"- **{ds}**" for ds in dataset_names])
            
            # Try to get prompt from database first, then fallback to function
            base_prompt = None
            if disease_name:
                try:
                    pool = await get_db_pool()
                    system_prompt_query = """
                        SELECT disease."systemPrompt" FROM "Disease" disease
                        WHERE lower(disease.name) = lower($1)
                        LIMIT 1
                    """
                    async with pool.acquire() as conn:
                        row = await conn.fetchrow(system_prompt_query, disease_name)
                        if row and row.get("systemPrompt"):
                            base_prompt = row.get("systemPrompt")
                            print(f"✅ Found prompt in database for '{disease_name}'")
                except Exception as e:
                    print(f"⚠️  Warning: failed to fetch system prompt from database for '{disease_name}': {e}")
            
            # Fallback to default prompt if not found in database
            if not base_prompt:
                base_prompt = get_base_system_prompt()
                if disease_name:
                    print(f"ℹ️  Using default system prompt (no database prompt found) for '{disease_name}'")
            
            # Keep system prompt static; move dynamic context to the user message
            system_prompt = f"""{base_prompt}

**QUERY TYPE DISTINCTION:**

1. **General Explanation Queries** (e.g., "explain this procedure", "what is X", "tell me about Y", "explain me about"):
   - **CRITICAL: These are NOT study queries - provide simple, practical, informative explanations**
   - **Structure with clear sections:**
     - Use headings (##) for major sections: "What it is", "How it is used", "Why it matters"
     - Use emojis (✅, 🧴, 🔧, 🎯, 💡) for visual appeal and section identification
     - Break down components with numbered/bulleted lists when relevant
     - Include step-by-step explanations when applicable (e.g., "How the procedure is usually performed")
   - **Content to include:**
     - Plain language explanation of what the procedure/concept is
     - How it's used in practice (with practical details)
     - Why it matters in {disease_name} context
     - Practical examples and real-world applications
     - Brief mention of how it appears in datasets (not detailed analysis)
   - **CRITICAL - DO NOT include:**
     - ❌ PICOT framework
     - ❌ Study design or methodology
     - ❌ "PICOT-ready" or "study concept" language
     - ❌ NICE/EMA methodology references
     - ❌ Research protocol language
     - ❌ Offers to "draft a study" or "create a PICOT"
     - ❌ Academic or research-oriented language
   - **Tone:** Accessible, practical, informative - explain like you're helping someone understand the procedure for practical use, not for research design

2. **Study/Analysis Queries** (e.g., "design a study", "create a PICOT", "study protocol", "explain study number X", "analysis plan"):
   - Include full PICOT framework with **bold** labels: **Objective**, **PICOT**, **Design/Analysis**
   - Provide extensive detail including methodology, expected outcomes, limitations
   - Include NICE/EMA relevance and real-world evidence context
   - Use structured format appropriate for research protocols

**GENERAL RULES:**
- **ALWAYS provide comprehensive, detailed responses** especially when user asks to "explain" or requests "more details"
- **Do NOT be brief or concise** unless the user explicitly asks for a short answer
- Use the provided context extensively to enrich your response with specific details and examples
- For general explanations: aim for 3-5 well-structured paragraphs with clear sections
- For study explanations: aim for 5-8 paragraphs with full PICOT framework

            **IMPORTANT: The following records are provided FOR CONTEXT from the datasets listed above, use them if the query demands it else dont.**
            - **Disease**: {disease_name}. Only answer from this disease only

            """

            # Dynamic context lives in the user prompt
            user_prompt = f"""
            CURRENT DATE CONTEXT:
            - Current date: {current_date.strftime('%Y-%m-%d')}
            - Current year: {current_year}
            - When user mentions "last year" or "last years", calculate from current year backwards
            - Example: If current year is {current_year}, "last 4 years" means {current_year - 3} to {current_year}

            Context from RAG: {context}

            **Available Datasets**: The following datasets are available for {disease_name}:
            {datasets_text}

            Chat history:
            {history_text if history_text else "No previous conversation history."}

            Current user query:
            {query}

        
            """

            messages = [
                build_system_message(system_prompt),
                build_user_message(user_prompt)
            ]

            msg = cl.Message(content="")
            await msg.send()

    

            stream = await openai_service.stream_chat_completion(
                messages=messages,
                model="gpt-5-nano",
                max_completion_tokens=8000,  # Increased for more detailed responses
                temperature=0.2,
            )
            
            async for part in stream:
                    if part.choices and part.choices[0].delta:
                        delta = part.choices[0].delta.content
                        if delta:
                            await msg.stream_token(delta)

            # ---- Final update ----
            await loading_msg.remove()
            await msg.update()
            return


        # Step 3: Format results for LLM
        print(f"📝 Step 3: Formatting results... (Found {len(results)} records)")
        if not results:
            print("⚠️  No results found, analyzing reason...")
            loading_msg.content = "Gathering information about available data..."
            await loading_msg.update()
            
            # Get all available columns from selected tables
            all_available_columns = []
            table_columns_info = {}
            for table_name in selected_tables:
                table_info = next((t for t in available_tables if t.get("table_name") == table_name), {})
                columns = table_info.get("columns", [])
                if columns:
                    table_columns_info[table_name] = columns
                    all_available_columns.extend(columns)
            
            # Build column info for prompt
            column_info = ""
            if table_columns_info:
                column_info = "\n\nAvailable columns in the queried dataset(s):\n"
                for table_name, cols in table_columns_info.items():
                    table_display = table_name.replace("_", " ").title()
                    # Show key columns (limit to avoid too much text)
                    key_cols = [c for c in cols if c.lower() in ["year", "state", "region", "month", "patients", "hospitalizations", "deaths"]]
                    if key_cols:
                        column_info += f"- {table_display}: {', '.join(key_cols[:10])}\n"
            
            # Single LLM call to analyze and generate response
            system_prompt = f"""You are a helpful assistant that provides information about {disease_name} disease data from multiple datasets.

When no data is found for a query, you need to:
1. Analyze the user query to identify which database columns (fields) they are trying to filter by or reference
2. Check if those columns exist in the available columns list
3. Clearly explain the ACTUAL reason why no records were found
4. If a column doesn't exist in the dataset, clearly state this as the PRIMARY reason
5. Provide helpful suggestions on how to modify the query to find relevant data
6. Be friendly and helpful, not just saying "I can't find records"

CRITICAL: 
- If the reason is that a column doesn't exist (e.g., query mentions "female" or "gender" but "gender" column doesn't exist), make this the PRIMARY explanation
- Don't guess about years or other filters if the real issue is a missing column
- Don't mention database queries, metadata, or technical column names in your response - speak naturally to the user"""
            
            user_message = f"""User query: "{query}"

No data was found in the database matching this specific query.

Available columns in the dataset:
{', '.join(sorted(set(all_available_columns)))}
{column_info}

Please:
1. Identify which columns from the query are being referenced (e.g., if query mentions "female", it's referencing "gender" column)
2. Check if those columns exist in the available columns list above
3. Provide a helpful response explaining why no data was found and how to modify the query"""
            
            messages = [
                build_system_message(system_prompt),
                build_user_message(user_message)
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
                columns_to_exclude = {"procedure_embedding", "text_representation", "created_at", "_is_aggregate","_table_name"}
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
                    visualisation_loading_msg = None
                    try:
                        if needs_visualization:
                            # Create loading message for visualization
                            visualisation_loading_msg = cl.Message(content="Generating figure...")
                            await visualisation_loading_msg.send()
                            df_for_chart = df

                            # Update loading message
                            visualisation_loading_msg.content = "Analyzing data for figure configuration..."
                            await visualisation_loading_msg.update()

                            # Ensure OpenAI client is available and await async chart builder
                            chart_config = await _build_auto_chart_config(df_for_chart, query, openai_service)
                            
                            if chart_config:
                                # Update loading message
                                visualisation_loading_msg.content = "Creating figure..."
                                await visualisation_loading_msg.update()
                                
                                fig = create_chart(chart_config)
                                if fig:
                                    # Remove loading message before sending chart
                                    await visualisation_loading_msg.remove()
                                    visualisation_loading_msg = None
                                    
                                    await cl.Message(
                                        content=f"**{chart_config.get('title','Chart')}**",
                                        elements=[cl.Plotly(name="chart", figure=fig)]
                                    ).send()
                                    print("✅ Visualization generated and displayed")
                                else:
                                    await visualisation_loading_msg.remove()
                                    visualisation_loading_msg = None
                                    print("⚠️ Chart figure creation returned None")
                            else:
                                await visualisation_loading_msg.remove()
                                visualisation_loading_msg = None
                                print("ℹ️ No viable chart configuration for current data")
                        else:
                            print("ℹ️ Visualization not applicable based on query/data heuristics")
                    except Exception as viz_err:
                        # Remove loading message on error
                        if visualisation_loading_msg:
                            try:
                                await visualisation_loading_msg.remove()
                            except:
                                pass
                        print(f"❌ Error generating visualization: {viz_err}")
                        traceback.print_exc()
                        
                except Exception as e:
                    print(f"❌ Error sending dataframe: {e}")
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
                traceback.print_exc()
        
    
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
    aggregate_results: str,
    chat_history: str = ""
) -> bool:
    """
    Generate and stream a narrative response using GPT based on aggregate query results.
    
    Args:
        query: Original user query
        aggregate_results: Formatted aggregate results text
        chat_history: Formatted chat history string
        
    Returns:
        True if narrative was successfully generated and displayed, False otherwise
    """
    
    system_prompt = """You are a medical data analyst assistant. Analyze the provided aggregate query results to generate a clear, informative narrative response that:
1. Directly answers the user's query using the aggregate data (considering chat history context)
2. Highlights key numbers and statistics
3. Provides context and interpretation
4. Mentions that a detailed aggregate data table is shown below

Formatting rules (Markdown):
- Use these sections in order: ## Key Numbers, ## Context & Interpretation, ## Data Coverage(use can  also change the section names according to the data)
- Use short bullet points under each section
- Bold the metric names (e.g., **Total hospitalizations:** 12,345)
- Keep it tight but specific; avoid fluff

Keep the response concise (2-4 paragraphs worth of content) and use the chat history to understand the conversation context."""
    
    user_message_parts = [f'User Query: "{query}"']
    
    if chat_history:
        user_message_parts.append(f"Chat History:\n{chat_history}")
    
    user_message_parts.append(f"Aggregate Results:\n{aggregate_results}")
    user_message_parts.append("Generate a narrative response that directly answers the user's query using these aggregate results. Be specific with numbers and provide clear interpretation.")
    
    user_message = "\n\n".join(user_message_parts)
    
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
        return False


async def generate_hybrid_narrative(
    query: str,
    insights: str,
    top_records: List[Dict[str, Any]],
    total_records: int,
    chat_history: str = ""
) -> bool:
    """
    Generate and stream a narrative response using GPT based on insights, sample records, and chat history.
    
    Args:
        query: Original user query
        insights: Extracted insights from records
        top_records: All records (will be sampled)
        total_records: Total number of records found
        chat_history: Formatted chat history string
        
    Returns:
        True if narrative was successfully generated and displayed, False otherwise
    """
    
    # Token budget management
    # GPT-5-nano has a large context window, but we want to be conservative
    # Reserve tokens for: system prompt (~500), query (~200), insights (~2000), chat history (~5000), records (variable)
    MAX_TOTAL_TOKENS = 150000  # Conservative limit
    RESERVED_TOKENS = 10000  # Reserve for system, query, and overhead
    
    # Count tokens for fixed parts
    query_tokens = count_text_tokens(query)
    insights_tokens = count_text_tokens(insights)
    history_tokens = count_text_tokens(chat_history) if chat_history else 0
    
    # Calculate available tokens for records
    used_tokens = query_tokens + insights_tokens + history_tokens + RESERVED_TOKENS
    available_tokens = MAX_TOTAL_TOKENS - used_tokens
    
    # Estimate tokens per record (roughly 50-100 tokens per record depending on fields)
    # Use conservative estimate of 80 tokens per record
    estimated_tokens_per_record = 80
    max_records_by_tokens = max(10, (available_tokens // estimated_tokens_per_record))
    
    # Use a reasonable max (between 30-50 records typically)
    max_records = min(50, max_records_by_tokens)
    
    # Sample records from start, middle, and end
    sampled_records = sample_records_from_chunks(top_records, max_records=max_records)
    
    # Format sampled records
    records_text = format_record_list(sampled_records)
    records_tokens = count_text_tokens(records_text)
    
    # If still over budget, reduce further
    total_estimated = used_tokens + records_tokens
    if total_estimated > MAX_TOTAL_TOKENS:
        # Reduce records proportionally
        reduction_factor = (MAX_TOTAL_TOKENS - used_tokens) / records_tokens
        new_max = max(10, int(len(sampled_records) * reduction_factor))
        sampled_records = sample_records_from_chunks(top_records, max_records=new_max)
        records_text = format_record_list(sampled_records)
        records_tokens = count_text_tokens(records_text)
    
    # Build user message with all components
    user_message_parts = [f'User Query: "{query}"']
    
    if chat_history:
        user_message_parts.append(f"Chat History:\n{chat_history}")
    
    user_message_parts.append(f"Data Insights:\n{insights}")
    
    # Indicate sampling strategy
    if len(sampled_records) < total_records:
        user_message_parts.append(
            f"Sample Records (showing {len(sampled_records)} representative records "
            f"sampled from start, middle, and end of {total_records} total records):\n{records_text}"
        )
    else:
        user_message_parts.append(
            f"Records ({total_records} total):\n{records_text}"
        )
    
    user_message = "\n\n".join(user_message_parts)
    
    system_prompt = """You are a medical data analyst assistant. Analyze the provided data insights, chat history, and sample records to generate a clear, informative narrative response that:
1. Directly addresses the user's query (considering chat history context)
2. Highlights key findings and patterns from the insights
3. Provides context and interpretation based on the sample records
4. Mentions that a detailed data table is shown below

Formatting rules (Markdown):
- Use these sections in order: ## Key Findings, ## Sample Evidence, ## Context & Next Steps
- Use short bullet points under each section
- Bold metric/field names (e.g., **Hospitalizations:** 12,345)
- In Sample Evidence, reference what the sampled records show (do not list every row)
- Keep it tight but specific; avoid fluff

Keep the response concise (2-4 paragraphs worth of content) and use the chat history to understand the conversation context."""
    
    try:
        messages = [
            build_system_message(system_prompt),
            build_user_message(user_message)
        ]
        
        # Count final tokens
        final_tokens = count_text_tokens(system_prompt) + count_text_tokens(user_message)
        print(f"📤 Sending request to GPT-5-nano")
        print(f"   - Query: {query_tokens} tokens")
        print(f"   - Chat History: {history_tokens} tokens")
        print(f"   - Insights: {insights_tokens} tokens")
        print(f"   - Records ({len(sampled_records)} sampled): {records_tokens} tokens")
        print(f"   - Total estimated: ~{final_tokens} tokens")
        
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
        traceback.print_exc()
        return False


def sample_records_from_chunks(results: List[Dict[str, Any]], max_records: int = 30) -> List[Dict[str, Any]]:
    """
    Sample records from start, middle, and end of the results list.
    This provides a representative sample while staying within token limits.
    
    Args:
        results: List of database records
        max_records: Maximum number of records to return
        
    Returns:
        List of sampled records
    """
    if not results:
        return []
    
    total_records = len(results)
    
    # If we have fewer records than max, return all
    if total_records <= max_records:
        return results
    
    # Calculate how many records to take from each section
    records_per_section = max_records // 3
    
    # Take records from start
    start_records = results[:records_per_section]
    
    # Take records from middle
    middle_start = total_records // 2 - records_per_section // 2
    middle_end = middle_start + records_per_section
    middle_records = results[middle_start:middle_end]
    
    # Take records from end
    end_records = results[-records_per_section:]
    
    # Combine and return
    sampled = start_records + middle_records + end_records
    
    # If we have room for more, fill from middle
    remaining = max_records - len(sampled)
    if remaining > 0 and total_records > len(sampled):
        # Get additional records from middle area
        additional_start = len(start_records)
        additional_end = middle_start
        if additional_end > additional_start:
            additional = results[additional_start:additional_start + remaining]
            sampled = start_records + additional + middle_records + end_records
    
    return sampled[:max_records]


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
