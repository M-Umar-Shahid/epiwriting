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
    print("\n" + "="*80)
    print("🚀 SUPABASE HANDLER - START")
    print("="*80)
    print(f"  Query: {query}")
    print(f"  Chat history length: {len(chat_history)} messages")
    print("="*80 + "\n")
    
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
        else:
            print("🔎 Step 2: Executing semantic search...")
            loading_msg.content = "🔎 Performing semantic search..."
            await loading_msg.update()
            results = await execute_semantic_search(query, top_k=100)
            print(f"✅ Semantic search executed. Results: {len(results)} records")
        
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
                # Remove procedure_embedding from display (too large)
                display_results = []
                for record in results:
                    display_record = {k: v for k, v in record.items() if k != "procedure_embedding"}
                    display_results.append(display_record)
                
                # Create pandas DataFrame
                df = pd.DataFrame(display_results)
                print(f"✅ DataFrame created with {len(df)} rows and {len(df.columns)} columns")
                print(f"   Columns: {list(df.columns)[:5]}..." if len(df.columns) > 5 else f"   Columns: {list(df.columns)}")
                
                # Send dataframe using EXACT Chainlit template
                # The "No cloud storage" warning might be preventing display
                # Let's try the exact working pattern step by step
                try:
                    # Limit to 15 rows (same as working example)
                    df_display = df.head(15) if len(df) > 15 else df
                    print("dataframe :", df_display ,"\n")
                    print(f"   DataFrame to send: {len(df_display)} rows x {len(df_display.columns)} columns")
                    print(f"   DataFrame sample:\n{df_display.head(3).to_string()}")
                    
                    # Try creating dataframe element and verify it's valid
                    print(f"   Creating dataframe element...")
                    dataframe_element = cl.Dataframe(data=df_display, display="inline", name="Dataframe")
                    print("dataframe_element :", dataframe_element ,"\n")
                    print(f"   ✅ Dataframe element created: {type(dataframe_element)}")
                    print(f"   Element attributes: {dir(dataframe_element)[:10]}...")
                    
                    # Create elements list - EXACT as working example
                    elements = [dataframe_element]
                    print(f"   ✅ Elements list created with {len(elements)} element(s)")
                    print(f"   Elements list type: {type(elements)}")
                    print(f"   First element type: {type(elements[0])}")
                    
                    # Try sending message - EXACT pattern from working example
                    # This is the EXACT code that works in the user's example
                    msg_content = f"**📊 Hospitalization Data ({len(results)} total records, showing first {len(df_display)}):**"
                    
                    print(f"\n   Sending message with EXACT template pattern...")
                    print(f"   Message content length: {len(msg_content)} chars")
                    print(f"   Elements count: {len(elements)}")
                    
                    # EXACT pattern: elements = [cl.Dataframe(...)] then await cl.Message(..., elements=elements).send()
                    dataframe_msg = cl.Message(
                        content=msg_content,
                        elements=elements
                    )
                    print(f"   ✅ Message object created")
                    print(f"   Message elements: {dataframe_msg.elements if hasattr(dataframe_msg, 'elements') else 'N/A'}")
                    
                    await dataframe_msg.send()
                    print(f"   ✅ Message.send() call completed without exception")
                    
                    # Verify by sending a simple test message
                    await asyncio.sleep(0.3)
                    await cl.Message(content="✅ Dataframe should be visible above this message").send()
                    print(f"✅ Test message sent - if you see this but not the dataframe, there's a display issue")
                    
                    if len(df) > 15:
                        await cl.Message(
                            content=f"*Note: Showing first 15 rows. Total records: {len(results)}*"
                        ).send()
                        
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
        
        # Skip LLM response for now (as requested)
        print(f"📊 Query completed. Retrieved {len(results)} records.")
        print(f"📊 Dataframe should be displayed above.")
        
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
    for i, record in enumerate(results, 1):
        lines = [f"Record {i}:"]
        for key, value in record.items():
            if key not in ["procedure_embedding", "similarity"] and value is not None:
                formatted_key = key.replace("_", " ").title()
                lines.append(f"  {formatted_key}: {value}")
        if "similarity" in record:
            lines.append(f"  Similarity Score: {record['similarity']:.3f}")
        formatted_lines.append("\n".join(lines))
    
    return "\n\n".join(formatted_lines)

