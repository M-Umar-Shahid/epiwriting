"""
Chat handler for Epiwriting application
Main router that delegates to text or visualization handlers
"""

import chainlit as cl
import asyncio
from services.openai import get_openai_service
from handlers.text_handler import handle_text_response
from handlers.visualization_handler import handle_visualization_request, _handle_multiple_charts_request
from utils.rag_utils import get_relevant_namespaces_for_current_profile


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

        # Get available namespaces and disease name for query analysis
        available_namespaces = None
        disease_name = ""
        try:
            selected_profile = cl.user_session.get("chat_profile")
            disease_name = (selected_profile or "").strip()
            available_namespaces = get_relevant_namespaces_for_current_profile()
            print(f"Available namespaces for query analysis: {available_namespaces}")
        except Exception as e:
            print(f"Warning: failed to get namespaces for query analysis: {e}")

        needs_rag, filters, needs_visualization, response_type, target_namespaces = await openai_service.analyze_query(
            message.content, 
            chat_history=chat_history,
            available_namespaces=available_namespaces,
            disease_name=disease_name
        )
        
        # Log filters extracted from query analysis with better formatting
        print("\n" + "="*80)
        print("🔍 QUERY ANALYSIS RESULTS")
        print("="*80)
        print(f"  Query: {message.content}")
        print(f"  Needs RAG: {needs_rag}")
        print(f"  Needs Visualization: {needs_visualization}")
        print(f"  Response Type: {response_type}")
        print(f"  Filters Applied: {filters}")
        print(f"  Target Namespaces: {target_namespaces}")
        print("="*80 + "\n")
        
        # Handle different response types dynamically
        if response_type == "text_only":
            # Only text response
            await handle_text_response(
                query=message.content,
                needs_rag=needs_rag,
                filters=filters,
                target_namespaces=target_namespaces,
                openai_service=openai_service,
                chat_history=chat_history,
                loading_msg=loading_msg
            )
        
        elif response_type == "visualization_only":
            # Only visualization, no text
            await handle_visualization_request(
                query=message.content,
                needs_rag=needs_rag,
                filters=filters,
                target_namespaces=target_namespaces,
                openai_service=openai_service,
                chat_history=chat_history,
                loading_msg=loading_msg,
                include_text_analysis=False  # Skip text analysis for visualization_only
            )
        
        elif response_type == "text_and_visualization":
            # Both full text AND visualization (1 RAG call, then 2 GPT calls)
            # Generate text first, then visualization
            await handle_text_response(
                query=message.content,
                needs_rag=needs_rag,
                filters=filters,
                target_namespaces=target_namespaces,
                openai_service=openai_service,
                chat_history=chat_history,
                loading_msg=loading_msg
            )
            # Small delay to let text render
            await asyncio.sleep(1)
            # Generate visualization
            await handle_visualization_request(
                query=message.content,
                needs_rag=needs_rag,
                filters=filters,
                target_namespaces=target_namespaces,
                openai_service=openai_service,
                chat_history=chat_history,
                loading_msg=None  # Don't show loading for follow-up visualization
            )
        
        elif response_type == "multiple_visualizations":
            # Multiple charts/images - call directly
            await _handle_multiple_charts_request(
                query=message.content,
                filters=filters,
                target_namespaces=target_namespaces,
                openai_service=openai_service,
                chat_history=chat_history,
                loading_msg=loading_msg
            )
            return  # Exit after handling multiple visualizations
        
        elif response_type == "visualization_with_text":
            # Visualization with brief text explanation (default behavior)
            await handle_visualization_request(
                query=message.content,
                needs_rag=needs_rag,
                filters=filters,
                target_namespaces=target_namespaces,
                openai_service=openai_service,
                chat_history=chat_history,
                loading_msg=loading_msg
            )
        
        else:
            # Fallback: default to text if unknown response type
            print(f"⚠️  Unknown response_type '{response_type}', defaulting to text_only")
            await handle_text_response(
                query=message.content,
                needs_rag=needs_rag,
                filters=filters,
                target_namespaces=target_namespaces,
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
