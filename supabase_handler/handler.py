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
        
        # Step 2: Execute appropriate query
        if query_type == "sql":
            print("📊 Step 2: Executing SQL query...")
            loading_msg.content = "📊 Executing SQL query..."
            await loading_msg.update()
            results = await execute_sql_query(query)
            print(f"✅ SQL query executed. Results: {len(results)} records")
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

            # Retrieve text from vector search
            results = await execute_semantic_search(
                query, 
                top_k=50,
                return_text=True,
                text_column="text_representation"
            )

            # If nothing found — fallback
            from anthropic import Anthropic, HUMAN_PROMPT, AI_PROMPT
            import os

            claude_client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
            SYSTEM_PROMPT = """
                You are a highly knowledgeable medical data assistant specializing in Crohn's disease hospitalization data. 

                - You have access to structured data tables and text records containing insights about hospitalizations, procedures, patients, and outcomes. 
                - You summarize large datasets clearly, highlight key trends, statistics, and relevant insights.
                - When the user query references specific numbers, aggregations, or filters, always mention that if relevant data is available. 
                - When the query is conceptual, provide a clear, concise explanation using context from the provided text.
                - Always maintain a professional, factual, and helpful tone. 
                - If no relevant context is available, admit it politely and offer helpful guidance or suggestions.

                Instructions for generating responses:
                - Base your answers only on the given context. Do not hallucinate data.
                - Keep answers structured and easy to read (use bullets, summaries, or tables if needed).
                - Avoid repeating content unnecessarily.
                """
            # Step 1: Get semantic text from DB
            results = await execute_semantic_search(
                query, 
                top_k=50,  # high number to fetch all relevant records
                return_text=True,
                text_column="text_representation"
            )

            # Step 2: If no text was found, fallback to a generic explanation
            if not results:
                loading_msg.content = "💭 No text found, generating helpful explanation..."
                await loading_msg.update()

                user_prompt = f"""
                You are a helpful assistant.
                User query: {query}
                No text context was found.
                """

                msg = cl.Message(content="")

                # Stream response from Claude
                with claude_client.messages.stream(
                    max_tokens=2000,
                    temperature=0.2,
                    messages=[{"role": "user", "content": user_prompt}],
                    model="claude-sonnet-4-5",) as stream:

                    for text in stream.text_stream:
                        print(text, end="", flush=True)

                await msg.update()
                await loading_msg.remove()
                return

            # Step 3: Generate AI-written answer using the text context
            loading_msg.content = "🧠 Summarizing context..."
            await loading_msg.update()

            context = "\n\n".join([r["text"] for r in results])

            user_prompt = f"""
            You are a medical data assistant. Use the provided text context
            to summarize insights, answer questions, and provide explanations.

            User query: {query}

            Context:
            {context}
            """

            msg = cl.Message(content="")

            # Stream response from Claude with context
            with claude_client.messages.stream(
                    max_tokens=2000,
                    temperature=0.2,
                    messages=[{"role": "user", "content": user_prompt}],
                    model="claude-sonnet-4-5",) as stream:

                    for text in stream.text_stream:
                        print(text, end="", flush=True)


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
                # Remove procedure_embedding, text_representation, and created_at from display
                columns_to_exclude = {"procedure_embedding", "text_representation", "created_at"}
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

