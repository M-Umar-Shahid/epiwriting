"""
Chat handler for Epiwriting application
Main router that delegates to text or visualization handlers
"""

import chainlit as cl
from services.openai import get_openai_service
from handlers.text_handler import handle_text_response
from handlers.visualization_handler import handle_visualization_request


async def handle_message(message: cl.Message):
    """
    Main message handler - routes to appropriate sub-handler based on query analysis
    
    Flow:
    1. Get chat history
    2. Analyze query (needs_rag, filters, needs_visualization)
    3. Route to:
       - visualization_handler if needs_visualization=True
       - text_handler if needs_visualization=False
    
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
        
        # Route to appropriate handler
        if needs_visualization:
            print("🎨 Routing to VISUALIZATION HANDLER\n")
            await handle_visualization_request(
                query=message.content,
                needs_rag=needs_rag,
                filters=filters,
                openai_service=openai_service,
                chat_history=chat_history
            )
        else:
            print("💬 Routing to TEXT HANDLER\n")
            await handle_text_response(
                query=message.content,
                needs_rag=needs_rag,
                filters=filters,
                openai_service=openai_service,
                chat_history=chat_history
            )
        
    except Exception as e:
        print("\n" + "❌"*40)
        print("❌ CHAT HANDLER ERROR")
        print("❌"*40)
        print(f"Error: {str(e)}")
        print("❌"*40 + "\n")
        await cl.Message(content=f"Error: {str(e)}").send()
