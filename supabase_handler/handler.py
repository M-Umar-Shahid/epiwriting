"""
Main handler for Supabase queries
Routes between SQL and semantic search based on query analysis
"""

import chainlit as cl
import asyncio
from typing import List, Dict, Any
from supabase_handler.query_analyzer import analyze_query_type
from supabase_handler.sql_query import execute_sql_query
from supabase_handler.semantic_search import execute_semantic_search
from services.openai import get_openai_service
from utils.message_utils import build_system_message, build_user_message, manage_token_budget


async def handle_supabase_query(query: str, chat_history: list, loading_msg: cl.Message = None):
    """
    Handle Supabase queries - routes to SQL or semantic search
    
    Args:
        query: User's query text
        chat_history: Previous conversation history
        loading_msg: Optional existing loading message
    """
    try:
        if loading_msg is None:
            loading_msg = cl.Message(content="🔍 Analyzing query...")
            await loading_msg.send()
            print("✅ Created loading message")
        
        # Step 1: Analyze query to decide between SQL and semantic search
        print("📊 Step 1: Analyzing query type...")
        loading_msg.content = "🤔 Determining query type..."
        await loading_msg.update()
        
        query_type = await analyze_query_type(query)
        print(f"✅ Query type determined: {query_type}")
        
        # Track if we generated a narrative (for hybrid queries)
        narrative_generated = False
        
        # Step 2: Execute appropriate query
        if query_type == "sql":
            print("📊 Step 2: Executing SQL query...")
            loading_msg.content = "📊 Executing SQL query..."
            await loading_msg.update()
            results = await execute_sql_query(query)
            print(f"✅ SQL query executed. Results: {len(results)} records")
            
            # Check if results are aggregate results
            is_aggregate = results and any(r.get("_is_aggregate", False) for r in results)
            
            # Step 2.5: Generate hybrid response (summary + narrative) if we have results
            if results:
                if is_aggregate:
                    # Handle aggregate results - send to GPT with query
                    print("📊 Step 2.5: Processing aggregate results...")
                    loading_msg.content = "🧠 Analyzing aggregate results..."
                    await loading_msg.update()
                    
                    # Format aggregate results for GPT
                    aggregate_text = format_aggregate_results(results)
                    
                    # Generate narrative from aggregate results
                    narrative = await generate_aggregate_narrative(
                        query=query,
                        aggregate_results=aggregate_text
                    )
                    
                    # Display narrative first
                    if narrative:
                        await cl.Message(content=narrative).send()
                        narrative_generated = True
                        print("✅ Aggregate narrative generated and displayed")
                else:
                    # Regular results - extract insights and generate narrative
                    print("🧠 Step 2.5: Generating hybrid response (summary + narrative)...")
                    loading_msg.content = "🧠 Analyzing data and generating insights..."
                    await loading_msg.update()
                    
                    # Extract insights from records
                    insights = extract_insights_from_records(results)
                    
                    # Get top K records for context (limit to avoid token overflow)
                    TOP_K_FOR_LLM = 1000
                    top_records = results[:TOP_K_FOR_LLM]
                    
                    # Generate narrative response using GPT
                    narrative = await generate_hybrid_narrative(
                        query=query,
                        insights=insights,
                        top_records=top_records,
                        total_records=len(results)
                    )
                    
                    # Display narrative first
                    if narrative:
                        await cl.Message(content=narrative).send()
                        narrative_generated = True
                        print("✅ Narrative response generated and displayed")
        elif query_type == "semantic_records":
            print("🔎 Step 2: Executing semantic search...")
            loading_msg.content = "🔎 Performing semantic search..."
            await loading_msg.update()
            results = await execute_semantic_search(
                query, 
                top_k=100,
                return_text=False
            )
            print(f"✅ Semantic search executed. Results: {len(results)} records")
        elif query_type == "semantic_text":
            print("🧠 Step 2: Executing semantic TEXT search...")
            loading_msg.content = "📖 Retrieving text context..."
            await loading_msg.update()

            results = await execute_semantic_search(
                query, 
                top_k=1000,
                return_text=True,
                text_column="text_representation"
            )

            # If no text was found, fall back
            if not results:
                loading_msg.content = "💭 No text found, generating helpful explanation..."
                await loading_msg.update()

                system_prompt = "You are a helpful assistant..."
                messages = [
                    build_system_message(system_prompt),
                    build_user_message(f"User query: {query}\n\nNo text context was found.")
                ]

                openai_service = get_openai_service()
                msg = cl.Message(content="")

                stream = await openai_service.stream_chat_completion(
                    messages=messages,
                    model="gpt-4o-mini",
                    temperature=0.1
                )

                async for part in stream:
                    if token := part.choices[0].delta.content or "":
                        await msg.stream_token(token)

                await msg.update()
                return

            # 🧠 NEW: Generate AI-written answer using the text context
            print("🧠 Step 3: Generating LLM summary...")
            loading_msg.content = "🧠 Summarizing context..."
            await loading_msg.update()

            context = "\n\n".join([r["text"] for r in results])

            system_prompt = """
        You are a medical data assistant. Use the provided text context
        to summarize insights, answer questions, and provide explanations.
        """

            messages = [
                build_system_message(system_prompt),
                build_user_message(f"User query: {query}\n\nContext:\n{context}")
            ]

            openai_service = get_openai_service()
            msg = cl.Message(content="")

            stream = await openai_service.stream_chat_completion(
                messages=messages,
                model="gpt-4o-mini",
                temperature=0.2,
                max_completion_tokens=800
            )

            async for part in stream:
                if token := part.choices[0].delta.content or "":
                    await msg.stream_token(token)

            await msg.update()
            await loading_msg.remove()
            return

        # Step 3: Format results for LLM
        print(f"📝 Step 3: Formatting results... (Found {len(results)} records)")
        if not results:
            print("⚠️  No results found, generating empty response message")
            loading_msg.content = "💭 Generating response..."
            await loading_msg.update()
            
            system_prompt = """You are a helpful assistant that provides information about Crohn's disease hospitalization data.
            If no data is found, explain this clearly to the user and suggest alternative queries."""
            
            messages = [
                build_system_message(system_prompt),
                build_user_message(f"User query: {query}\n\nNo data was found in the database for this query.")
            ]
            
            openai_service = get_openai_service()
            msg = cl.Message(content="")
            
            stream = await openai_service.stream_chat_completion(
                messages=messages,
                model="gpt-4o-mini",
                temperature=0.1,
                max_completion_tokens=1000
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
        
        # Display dataframe immediately after query execution (exact template from Chainlit docs)
        print(f"📊 Creating and displaying dataframe with {len(results)} records...")
        if results:
            try:
                import pandas as pd
                # Remove procedure_embedding, text_representation, created_at, and internal flags from display
                columns_to_exclude = {"procedure_embedding", "text_representation", "created_at", "_is_aggregate"}
                display_results = []
                for record in results:
                    display_record = {k: v for k, v in record.items() if k not in columns_to_exclude}
                    display_results.append(display_record)
                
                # Create pandas DataFrame
                df = pd.DataFrame(display_results)
                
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
                        msg_content = f"**📊 Hospitalization Data ({len(results)} total records):**"
                    
                    # EXACT pattern: elements = [cl.Dataframe(...)] then await cl.Message(..., elements=elements).send()
                    dataframe_msg = cl.Message(
                        content=msg_content,
                        elements=elements
                    )
    
                    
                    await dataframe_msg.send()
                        
                except Exception as e:
                    print(f"❌ Error sending dataframe: {e}")
                    import traceback
                    traceback.print_exc()
                    
                    # Fallback: Send as text table
                    print("🔄 Falling back to text table format...")
                    try:
                        table_text = df.head(20).to_string()
                        await cl.Message(
                            content=f"**📊 Hospitalization Data ({len(results)} records, showing first 20):**\n\n```\n{table_text}\n```"
                        ).send()
                        print(f"✅ Data sent as text table (fallback)")
                    except Exception as e2:
                        print(f"❌ Text table also failed: {e2}")
            except Exception as e:
                print(f"❌ Error creating/displaying dataframe: {e}")
                import traceback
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
                if isinstance(value, float):
                    if value.is_integer():
                        lines.append(f"  - {formatted_key}: {int(value):,}")
                    else:
                        lines.append(f"  - {formatted_key}: {value:,.2f}")
                else:
                    lines.append(f"  - {formatted_key}: {value:,}")
        
        formatted_lines.append("\n".join(lines))
    
    return "\n\n".join(formatted_lines)


async def generate_aggregate_narrative(
    query: str,
    aggregate_results: str
) -> str:
    """
    Generate a narrative response using GPT based on aggregate query results.
    
    Args:
        query: Original user query
        aggregate_results: Formatted aggregate results text
        
    Returns:
        Narrative response string
    """
    openai_service = get_openai_service()
    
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
        
        response = await openai_service.client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            temperature=0.2,
            max_tokens=5000
        )
        
        narrative = response.choices[0].message.content
        return narrative.strip()
        
    except Exception as e:
        print(f"❌ Error generating aggregate narrative: {e}")
        import traceback
        traceback.print_exc()
        return None


async def generate_hybrid_narrative(
    query: str,
    insights: str,
    top_records: List[Dict[str, Any]],
    total_records: int
) -> str:
    """
    Generate a narrative response using GPT based on insights and top records.
    
    Args:
        query: Original user query
        insights: Extracted insights from records
        top_records: Top K records for context
        total_records: Total number of records found
        
    Returns:
        Narrative response string
    """
    openai_service = get_openai_service()
    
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
        
        response = await openai_service.client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            temperature=0.2,
            max_tokens=5000
        )
        
        narrative = response.choices[0].message.content
        return narrative.strip()
        
    except Exception as e:
        print(f"❌ Error generating narrative: {e}")
        import traceback
        traceback.print_exc()
        return None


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

