"""
Chat handler for Epiwriting application
"""

import chainlit as cl
import asyncio
from services.openai import get_openai_service
from utils.prompts import get_system_instructions, format_rag_context_message, get_image_generation_prompt
from utils.rag_utils import perform_rag_query, format_context_for_openai


async def handle_message(message: cl.Message):
    """
    Handle incoming chat messages with intelligent routing:
    - RAG integration for knowledge base queries
    - Direct chat for general conversation
    - Image generation for visualization requests
    
    Args:
        message: Chainlit message object
    """
    # Get OpenAI service
    openai_service = get_openai_service()
    
    try:
        # Check if OpenAI service is available
        if not await openai_service.is_available():
            await cl.Message(content="Error: OpenAI client is not available. Please check your API key configuration.").send()
            return
        
        # Get chat history for context-aware decisions
        chat_history = cl.chat_context.to_openai()
        
        print("\n" + "="*80)
        print("📋 CHAT HISTORY RETRIEVED")
        print("="*80)
        print(f"Total messages in history: {len(chat_history)}")
        for i, msg in enumerate(chat_history):
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            content_preview = content[:100] + "..." if len(content) > 100 else content
            print(f"  [{i}] {role.upper()}: {content_preview}")
        print("="*80 + "\n")
        
        # Analyze query to make three decisions (with chat history for better context)
        print("\n" + "🔍"*40)
        print("🔍 QUERY ANALYSIS - INPUT")
        print("🔍"*40)
        print(f"Current Query: {message.content}")
        print(f"History Length: {len(chat_history)} messages")
        print("🔍"*40 + "\n")
        
        needs_rag, filters, needs_visualization = await openai_service.analyze_query(
            message.content, 
            chat_history=chat_history
        )
        
        print("\n" + "✅"*40)
        print("✅ QUERY ANALYSIS - RESULTS")
        print("✅"*40)
        print(f"  needs_rag: {needs_rag}")
        print(f"  filters: {filters}")
        print(f"  needs_visualization: {needs_visualization}")
        print("✅"*40 + "\n")
        
        # Handle visualization request
        if needs_visualization:
            await handle_visualization_request(message.content, needs_rag, filters, openai_service, chat_history)
            return
        
        # Determine context based on whether RAG is needed
        if needs_rag:
            print("\n" + "🔎"*40)
            print("🔎 RAG QUERY - STARTING")
            print("🔎"*40)
            print(f"Query: {message.content}")
            print(f"Filters: {filters}")
            print("🔎"*40 + "\n")
            
            # Perform RAG query with extracted filters (in thread to avoid blocking)
            rag_results = await asyncio.to_thread(
                perform_rag_query, 
                message.content, 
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
        print("Max tokens: 2000")
        print("🚀"*40 + "\n")
        
        msg = cl.Message(content="")
        
        # Stream chat completion
        stream = await openai_service.stream_chat_completion(
            messages=messages,
            model="gpt-5-2025-08-07",
            temperature=0.1,
            max_completion_tokens=2000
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
        print("❌ ERROR OCCURRED")
        print("❌"*40)
        print(f"Error: {str(e)}")
        print("❌"*40 + "\n")
        await cl.Message(content=f"Error: {str(e)}").send()


async def handle_visualization_request(query: str, needs_rag: bool, filters: dict, openai_service, chat_history: list):
    """
    Handle requests that need image/chart visualization
    
    Args:
        query: User's original query
        needs_rag: Whether to include data from knowledge base
        filters: Filters to apply (if any)
        openai_service: OpenAI service instance
        chat_history: Previous conversation history for context
    """
    try:
        print("\n" + "🎨"*40)
        print("🎨 VISUALIZATION REQUEST")
        print("🎨"*40)
        print(f"Query: {query}")
        print(f"Needs RAG: {needs_rag}")
        print(f"Filters: {filters}")
        print("🎨"*40 + "\n")
        
        # Format chat history for context
        history_text = ""
        if chat_history and len(chat_history) > 0:
            history_messages = []
            for msg in chat_history[:-1]:  # Exclude current message
                role = msg.get("role", "user")
                content = msg.get("content", "")
                if role != "system" and content:
                    history_messages.append(f"{role.capitalize()}: {content}")
            
            if history_messages:
                history_text = "\n".join(history_messages)
        
        print("\n" + "📝"*40)
        print("📝 FORMATTING IMAGE PROMPT WITH CONTEXT")
        print("📝"*40)
        print(f"History messages: {len(history_text.split(chr(10))) if history_text else 0}")
        print("📝"*40 + "\n")
        
        # Get data context if RAG is needed
        data_context = ""
        if needs_rag:
            # Perform RAG query in thread to avoid blocking
            rag_results = await asyncio.to_thread(
                perform_rag_query,
                query,
                filter_dict=filters
            )
            if rag_results:
                # Format the actual data for the image prompt
                data_context = format_context_for_openai(rag_results)
                
                print("\n" + "📊"*40)
                print("📊 RAG DATA RETRIEVED FOR IMAGE")
                print("📊"*40)
                print(f"Data points: {len(rag_results)}")
                print(f"Context length: {len(data_context)} characters")
                print("📊"*40 + "\n")
        
        # Build professional image generation prompt
        enhanced_prompt = get_image_generation_prompt(
            user_query=query,
            data_context=data_context,
            chat_history=history_text
        )
        
        print("\n" + "✍️ "*40)
        print("✍️  FINAL IMAGE PROMPT GENERATED")
        print("✍️ "*40)
        print(f"Total prompt length: {len(enhanced_prompt)} characters")
        prompt_preview = enhanced_prompt[:300].replace("\n", " ") + "..." if len(enhanced_prompt) > 300 else enhanced_prompt.replace("\n", " ")
        print(f"Prompt preview: {prompt_preview}")
        print("✍️ "*40 + "\n")
        
        # Send initial message
        processing_msg = cl.Message(content="🎨 Generating visualization...")
        await processing_msg.send()
        
        print("\n" + "🖼️ "*40)
        print("🖼️  CALLING IMAGE GENERATION API")
        print("🖼️ "*40)
        print(f"Prompt length: {len(enhanced_prompt)} characters")
        print("🖼️ "*40 + "\n")
        
        # Generate image in thread to avoid blocking
        image_result = await asyncio.to_thread(
            openai_service.generate_image,
            enhanced_prompt
        )
        
        if image_result:
            print("\n" + "✅"*40)
            print("✅ IMAGE GENERATED SUCCESSFULLY")
            print("✅"*40)
            print(f"Type: {image_result['type']}")
            if image_result["type"] == "url":
                print(f"URL: {image_result['data']}")
            else:
                print(f"Content size: {len(image_result['data'])} bytes")
            print("✅"*40 + "\n")
            
            # Create image element based on type
            if image_result["type"] == "url":
                image = cl.Image(name="visualization", display="inline", url=image_result["data"])
            else:
                image = cl.Image(name="visualization", display="inline", content=image_result["data"])
            
            # Send image with the original query as context
            await cl.Message(
                content=f"Here's the generated visualization for: *{query}*",
                elements=[image]
            ).send()
        else:
            print("\n" + "⚠️ "*40)
            print("⚠️  IMAGE GENERATION FAILED")
            print("⚠️ "*40 + "\n")
            await cl.Message(content="Sorry, I couldn't generate the visualization. Please try rephrasing your request.").send()
            
    except Exception as e:
        print("\n" + "❌"*40)
        print("❌ VISUALIZATION ERROR")
        print("❌"*40)
        print(f"Error: {str(e)}")
        print("❌"*40 + "\n")
        await cl.Message(content=f"Error generating visualization: {str(e)}").send()

