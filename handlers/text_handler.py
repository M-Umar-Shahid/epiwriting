"""
Text handler for Epiwriting application
Handles all text-based responses with RAG integration
"""

import chainlit as cl
import asyncio
from services.openai import get_openai_service
from utils.prompts import get_system_instructions, format_rag_context_message
from utils.rag_utils import perform_rag_query, format_context_for_openai


async def handle_text_response(query: str, needs_rag: bool, filters: dict, openai_service, chat_history: list):
    """
    Handle text-based responses with optional RAG integration
    
    Args:
        query: User's query text
        needs_rag: Whether to fetch data from knowledge base
        filters: Filters to apply to RAG query (if any)
        openai_service: OpenAI service instance
        chat_history: Previous conversation history
    """
    try:
        # Determine context based on whether RAG is needed
        if needs_rag:
            print("\n" + "🔎"*40)
            print("🔎 RAG QUERY - STARTING")
            print("🔎"*40)
            print(f"Query: {query}")
            print(f"Filters: {filters}")
            print("🔎"*40 + "\n")
            
            # Perform RAG query with extracted filters (in thread to avoid blocking)
            rag_results = await asyncio.to_thread(
                perform_rag_query, 
                query, 
                filter_dict=filters
            )
            context = format_context_for_openai(rag_results)
            
            print("\n" + "📊"*40)
            print("📊 RAG QUERY - RESULTS")
            print("📊"*40)
            print(f"Results found: {len(rag_results)}")
            print(f"Context length: {len(context)} characters")
            context_preview = context[:200] + "..." if len(context) > 200 else context
            print(f"Context preview: {context_preview}")
            print("📊"*40 + "\n")
        else:
            print("\n" + "💬"*40)
            print("💬 GENERAL CONVERSATION (No RAG)")
            print("💬"*40)
            print("Skipping RAG query - general conversation mode")
            print("💬"*40 + "\n")
            
            # No RAG needed - general conversation
            context = "No specific knowledge base data needed for this query."
        
        # Prepare messages for OpenAI with clear structure:
        # 1. System message = Model instructions ONLY
        # 2. RAG context = Presented as separate message if needed
        # 3. Chat history = Previous conversation
        
        print("\n" + "🏗️ "*40)
        print("🏗️  BUILDING MESSAGE ARRAY FOR GPT")
        print("🏗️ "*40)
        
        system_message = {
            "role": "system",
            "content": get_system_instructions()  # Pure model instructions
        }
        
        messages = [system_message]
        print("✓ [1] Added SYSTEM message (model instructions)")
        
        # If we have RAG context, add it as a clear context message BEFORE history
        if needs_rag and context != "No specific knowledge base data needed for this query.":
            context_message = {
                "role": "user",
                "content": format_rag_context_message(context)
            }
            # Add a system acknowledgment
            context_ack = {
                "role": "assistant", 
                "content": "I understand. I will use this knowledge base context to answer the user's questions accurately."
            }
            messages.extend([context_message, context_ack])
            print("✓ [2] Added RAG CONTEXT message (knowledge base data)")
            print("✓ [3] Added RAG ACKNOWLEDGMENT (assistant confirmation)")
        
        # Now add the actual chat history (clearly marked as conversation)
        history_start_index = len(messages)
        messages.extend(chat_history)
        print(f"✓ [{history_start_index+1}-{len(messages)}] Added CHAT HISTORY ({len(chat_history)} messages)")
        
        print("\n📝 FINAL MESSAGE STRUCTURE:")
        for i, msg in enumerate(messages):
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            content_preview = content[:80].replace("\n", " ") + "..." if len(content) > 80 else content.replace("\n", " ")
            print(f"  [{i}] {role.upper()}: {content_preview}")
        print(f"\nTotal messages to GPT: {len(messages)}")
        print("🏗️ "*40 + "\n")
        
        # Create streaming response
        print("\n" + "🚀"*40)
        print("🚀 STREAMING RESPONSE FROM GPT")
        print("🚀"*40)
        print("Model: gpt-5-2025-08-07")
        print("Temperature: 0.1")
        print("Max tokens: 16000")
        print("🚀"*40 + "\n")
        
        msg = cl.Message(content="")
        
        # Stream chat completion
        stream = await openai_service.stream_chat_completion(
            messages=messages,
            model="gpt-5-2025-08-07",
            temperature=0.1,
            max_completion_tokens=16000
        )
        
        async for part in stream:
            if token := part.choices[0].delta.content or "":
                await msg.stream_token(token)
        
        await msg.update()
        
        print("\n" + "✨"*40)
        print("✨ RESPONSE COMPLETED")
        print("✨"*40)
        print(f"Response length: {len(msg.content)} characters")
        print("✨"*40 + "\n\n")
        
    except Exception as e:
        print("\n" + "❌"*40)
        print("❌ TEXT HANDLER ERROR")
        print("❌"*40)
        print(f"Error: {str(e)}")
        print("❌"*40 + "\n")
        await cl.Message(content=f"Error: {str(e)}").send()


async def generate_text_analysis(query: str, data_context: str, openai_service, chat_history: list) -> str:
    """
    Generate brief text analysis/explanation for data before showing visualization
    
    Args:
        query: User's original query
        data_context: RAG data context
        openai_service: OpenAI service instance
        chat_history: Previous conversation history
        
    Returns:
        Text analysis string or None if failed
    """
    try:
        print("\n" + "📝"*40)
        print("📝 GENERATING TEXT ANALYSIS FOR VISUALIZATION")
        print("📝"*40)
        
        # Build messages for text analysis
        # Use a minimal system prompt for text analysis only
        system_message = {
            "role": "system",
            "content": "You are a data analyst providing brief text summaries. Provide ONLY plain text analysis - no images, no charts, no visualization markdown syntax, no image links. Keep it concise (2-3 sentences)."
        }
        
        messages = [system_message]
        
        # Add RAG context if available
        if data_context and data_context != "No specific knowledge base data needed for this query.":
            context_message = {
                "role": "user",
                "content": format_rag_context_message(data_context)
            }
            context_ack = {
                "role": "assistant",
                "content": "I understand. I will use this knowledge base context to answer the user's questions accurately."
            }
            messages.extend([context_message, context_ack])
        
        # Add chat history
        messages.extend(chat_history)
        
        # Add instruction to provide brief analysis
        analysis_instruction = {
            "role": "user",
            "content": f"{query}\n\nPlease provide a brief TEXT ONLY analysis (2-3 sentences) of the key findings from the data. DO NOT include any images, charts, or visualization markdown. Just provide the text analysis. A visualization will be automatically generated separately."
        }
        messages.append(analysis_instruction)
        
        print("📝 Streaming text analysis from GPT-4o-mini...")
        
        # Create a message to stream into
        msg = cl.Message(content="")
        
        # Get streaming response for text
        stream = await openai_service.stream_chat_completion(
            messages=messages,
            model="gpt-4o-mini",
            temperature=0.1,
            max_completion_tokens=300
        )
        
        # Stream the analysis
        async for part in stream:
            if token := part.choices[0].delta.content or "":
                await msg.stream_token(token)
        
        await msg.update()
        
        print(f"✅ Text analysis streamed")
        print("📝"*40 + "\n")
        
    except Exception as e:
        print(f"⚠️  Text analysis generation failed: {e}")

