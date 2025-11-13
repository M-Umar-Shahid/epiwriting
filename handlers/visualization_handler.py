"""
Visualization handler for Epiwriting application
Handles all visualization requests: charts, dataframes, and images
"""

from typing import Optional, List
import chainlit as cl
import asyncio
from utils.prompts import get_image_generation_prompt
from utils.rag_utils import perform_rag_query, format_context_for_openai
from utils.visuals import csv_to_cl_dataframe, is_tabular_data
from utils.chart_utils import create_chart, validate_chart_config
from utils.image_utils import generate_hd_image
from utils.message_utils import format_chat_history, format_chat_history_with_visualizations
from handlers.text_handler import generate_text_analysis


async def handle_visualization_request(query: str, needs_rag: bool, filters: dict, target_namespaces: Optional[List[str]], openai_service, chat_history: list, loading_msg: cl.Message = None):
    """
    Handle requests that need visualization with priority order:
    1. Interactive Plotly charts (PRIMARY - best user experience)
    2. CSV/Tabular data via cl.Dataframe
    3. HD Image generation (FALLBACK ONLY)
    
    NOW INCLUDES: Text analysis before visualization for better context!
    
    Args:
        query: User's original query
        needs_rag: Whether to include data from knowledge base
        filters: Filters to apply (if any)
        target_namespaces: Optional list of specific namespaces to query
        openai_service: OpenAI service instance
        chat_history: Previous conversation history for context
        loading_msg: Optional existing loading message to reuse
    """
    try:
        # Use provided loading message or create new one
        if loading_msg is None:
            loading_msg = cl.Message(content="📊 Preparing visualization...")
            await loading_msg.send()
            await asyncio.sleep(1.5)  # Give user time to see the preparing message
        else:
            loading_msg.content = "📊 Preparing visualization..."
            await loading_msg.update()
            await asyncio.sleep(1.5)  # Give user time to see the preparing message
        
        # Format chat history with visualization context for better follow-up questions
        history_text = format_chat_history_with_visualizations(chat_history, exclude_last=True)
        
        # Determine dynamic top_k for visualization requests
        top_k = 1000  # Default
        if needs_rag:
            try:
                # Get optimal top_k for this visualization request
                top_k = await openai_service.determine_top_k(
                    query_text=query,
                    chat_history=history_text,
                    is_visualization=True
                )
                print(f"Using dynamic top_k: {top_k} for visualization")
            except Exception as e:
                print(f"Warning: failed to determine dynamic top_k, using default 5000: {e}")
                top_k = 5000  # Higher default for visualizations
        
        data_context = ""
        if needs_rag:
            loading_msg.content = "📚 Fetching data from knowledge base..."
            await loading_msg.update()
            await asyncio.sleep(0.3)  # Smooth transition
            data_context = await _fetch_rag_data(query, filters, top_k=top_k, target_namespaces=target_namespaces)
        
        loading_msg.content = "📈 Generating interactive chart..."
        await loading_msg.update()
        await asyncio.sleep(0.3)  # Smooth transition
        chart_success = await _try_plotly_chart(query, data_context, history_text, openai_service, chat_history, loading_msg)
        if chart_success:
            return
        
        loading_msg.content = "📋 Preparing data table..."
        await loading_msg.update()
        await asyncio.sleep(0.3)  # Smooth transition
        dataframe_success = await _try_dataframe(query, data_context, openai_service, chat_history, loading_msg)
        if dataframe_success:
            return

        loading_msg.content = "🎨 Generating high-quality image visualization..."
        await loading_msg.update()
        await asyncio.sleep(0.3)  # Smooth transition
        await _generate_hd_image(query, data_context, history_text, openai_service, chat_history, loading_msg)
            
    except Exception as e:
        print(f"Error in visualization handler: {str(e)}")
        import traceback
        print(traceback.format_exc())
        await cl.Message(content=f"Error generating visualization: {str(e)}").send()


async def _fetch_rag_data(query: str, filters: dict, top_k: int = 2000, target_namespaces: Optional[List[str]] = None) -> str:
    """
    Fetch data from RAG/knowledge base with dynamic top_k
    
    Args:
        query: User's query text
        filters: Filters to apply (if any)
        top_k: Number of records to fetch (default: 1000)
        target_namespaces: Optional list of specific namespaces to query
    
    Returns:
        Formatted data context string
    """
    # Log filters before RAG query with better formatting
    print("\n" + "="*80)
    print("📊 VISUALIZATION HANDLER - RAG QUERY")
    print("="*80)
    print(f"  Query: {query}")
    print(f"  Filters: {filters}")
    print(f"  Top K: {top_k}")
    print("="*80 + "\n")
    
    rag_results = await asyncio.to_thread(
        perform_rag_query,
        query,
        top_k=top_k,
        filter_dict=filters,
        target_namespaces=target_namespaces
    )
    
    if rag_results:
        data_context = format_context_for_openai(rag_results)
        print(f"Fetched {len(rag_results)} records for visualization")
        return data_context
    
    return ""


async def _try_plotly_chart(query: str, data_context: str, history_text: str, openai_service, chat_history: list, loading_msg: cl.Message) -> bool:
    """
    Attempt to generate interactive Plotly chart using chart_utils
    
    Returns:
        True if successful, False otherwise
    """
    # Include formatted history with visualization context
    chart_config = await openai_service.generate_chart_config(
        data_context=data_context,
        user_query=query,
        chat_history=history_text
    )
    
    if not chart_config:
        return False
    
    is_valid, error_msg = validate_chart_config(chart_config)
    if not is_valid:
        return False
    
    ct = chart_config.get("chart_type", "").lower()
    
    try:
        fig = create_chart(chart_config)
        
        if fig:
            # Keep loading message visible during text analysis
            await generate_text_analysis(query, data_context, openai_service, chat_history)
            
            # Remove loading message just before showing chart
            await loading_msg.remove()
            
            # Include chart type and title in the message for history context
            chart_title = chart_config.get("title", f"{ct.title()} Chart")
            await cl.Message(
                content=f"**Interactive {ct.title()} Chart: {chart_title}**",
                elements=[cl.Plotly(name="chart", figure=fig)]
            ).send()
            return True
            
    except Exception as chart_error:
        print(f"Chart creation failed: {chart_error}")
    
    return False


async def _try_dataframe(query: str, data_context: str, openai_service, chat_history: list, loading_msg: cl.Message) -> bool:
    """
    Attempt to generate dataframe from CSV-like data using dataframe utilities
    
    Returns:
        True if successful, False otherwise
    """
    if not data_context.strip():
        return False
    
    if not is_tabular_data(data_context):
        return False
    
    dataframe = csv_to_cl_dataframe(data_context)
    if not dataframe:
        return False
    
    # Keep loading message visible during text analysis
    await generate_text_analysis(query, data_context, openai_service, chat_history)
    
    # Remove loading message just before showing dataframe
    await loading_msg.remove()
    
    await cl.Message(
        content=f"**Tabular Data:**",
        elements=[dataframe]
    ).send()
    return True


async def _generate_hd_image(query: str, data_context: str, history_text: str, openai_service, chat_history: list, loading_msg: cl.Message):
    """
    Generate HD image as fallback visualization method using image_utils
    """
    enhanced_prompt = get_image_generation_prompt(
        user_query=query,
        data_context=data_context,
        chat_history=history_text
    )
    
    image_result = await generate_hd_image(
        openai_service=openai_service,
        prompt=enhanced_prompt,
        size="1792x1024"
    )
    
    if image_result:
        # Keep loading message visible during text analysis
        await generate_text_analysis(query, data_context, openai_service, chat_history)
        
        # Remove loading message just before showing image
        await loading_msg.remove()
        
        if image_result["type"] == "url":
            img_el = cl.Image(
                name="visualization",
                display="inline",
                url=image_result["data"]
            )
        else:
            img_el = cl.Image(
                name="visualization",
                display="inline",
                content=image_result["data"]
            )
        
        await cl.Message(
            content=f"**Image Visualization:**",
            elements=[img_el]
        ).send()
    else:
        await loading_msg.remove()
        await cl.Message(content="Sorry, I couldn't generate any visualization. Please try rephrasing your request or ensure there's data available.").send()

