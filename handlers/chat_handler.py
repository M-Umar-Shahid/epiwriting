"""
Chat handler for Epiwriting application
Main router that delegates to text or visualization handlers
"""

import chainlit as cl
import asyncio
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
    openai_service = get_openai_service()
    
    try:
        # Show loading message immediately to avoid default Chainlit bubble
        loading_msg = cl.Message(content="🔍 Analyzing your question...")
        await loading_msg.send()
        await asyncio.sleep(1.5)  # Give user time to see the analyzing message
        
        if not await openai_service.is_available():
            await loading_msg.remove()
            await cl.Message(content="Error: OpenAI client is not available. Please check your API key configuration.").send()
            return
        
        chat_history = cl.chat_context.to_openai()

        needs_rag, filters, needs_visualization = await openai_service.analyze_query(
            message.content, 
            chat_history=chat_history
        )
        
        if needs_visualization:
            await handle_visualization_request(
                query=message.content,
                needs_rag=needs_rag,
                filters=filters,
                openai_service=openai_service,
                chat_history=chat_history,
                loading_msg=loading_msg
            )
        else:
            await handle_text_response(
                query=message.content,
                needs_rag=needs_rag,
                filters=filters,
                openai_service=openai_service,
                chat_history=chat_history,
                loading_msg=loading_msg
            )
        
    except Exception as e:
        print(f"Error in chat handler: {str(e)}")
        # Try to remove loading message if it exists
        try:
            if 'loading_msg' in locals():
                await loading_msg.remove()
        except:
            pass
        await cl.Message(content=f"Error: {str(e)}").send()
