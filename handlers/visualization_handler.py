"""
Visualization handler for Epiwriting application
Handles all visualization requests: charts, dataframes, and images
"""

import chainlit as cl
import asyncio
from utils.prompts import get_image_generation_prompt
from utils.rag_utils import perform_rag_query, format_context_for_openai
from utils.visuals import csv_to_cl_dataframe, is_tabular_data
from utils.chart_utils import create_chart, validate_chart_config
from utils.image_utils import generate_hd_image
from handlers.text_handler import generate_text_analysis


async def handle_visualization_request(query: str, needs_rag: bool, filters: dict, openai_service, chat_history: list):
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
        
        # ---------- 1. GET RAG DATA ----------
        data_context = ""
        if needs_rag:
            data_context = await _fetch_rag_data(query, filters)
        
        # ---------- 2. FORMAT CHAT HISTORY ----------
        history_text = _format_chat_history(chat_history)
        
        # ---------- 3. TRY PLOTLY CHART (PRIMARY) ----------
        chart_success = await _try_plotly_chart(query, data_context, history_text, openai_service, chat_history)
        if chart_success:
            return
        
        # ---------- 4. TRY CSV → cl.Dataframe ----------
        dataframe_success = await _try_dataframe(query, data_context, openai_service, chat_history)
        if dataframe_success:
            return
        
        # ---------- 5. FALLBACK: HD IMAGE (LAST RESORT) ----------
        await _generate_hd_image(query, data_context, history_text, openai_service, chat_history)
            
    except Exception as e:
        print("\n" + "❌"*40)
        print("❌ VISUALIZATION ERROR")
        print("❌"*40)
        print(f"Error: {str(e)}")
        import traceback
        print(traceback.format_exc())
        print("❌"*40 + "\n")
        await cl.Message(content=f"Error generating visualization: {str(e)}").send()


async def _fetch_rag_data(query: str, filters: dict) -> str:
    """
    Fetch data from RAG/knowledge base
    
    Returns:
        Formatted data context string
    """
    print("\n" + "🔎"*40)
    print("🔎 FETCHING RAG DATA FOR VISUALIZATION")
    print("🔎"*40)
    
    rag_results = await asyncio.to_thread(
        perform_rag_query,
        query,
        filter_dict=filters
    )
    
    if rag_results:
        data_context = format_context_for_openai(rag_results)
        print(f"✅ Data points retrieved: {len(rag_results)}")
        print(f"✅ Context length: {len(data_context)} characters")
        print("🔎"*40 + "\n")
        return data_context
    
    print("⚠️  No RAG data retrieved")
    print("🔎"*40 + "\n")
    return ""


def _format_chat_history(chat_history: list) -> str:
    """
    Format chat history as text string
    
    Returns:
        Formatted history text
    """
    if not chat_history or len(chat_history) == 0:
        return ""
    
    history_messages = []
    for msg in chat_history[:-1]:  # Exclude current message
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role != "system" and content:
            history_messages.append(f"{role.capitalize()}: {content}")
    
    return "\n".join(history_messages) if history_messages else ""


async def _try_plotly_chart(query: str, data_context: str, history_text: str, openai_service, chat_history: list) -> bool:
    """
    Attempt to generate interactive Plotly chart using chart_utils
    
    Returns:
        True if successful, False otherwise
    """
    print("\n" + "📊"*40)
    print("📊 ATTEMPTING PLOTLY CHART GENERATION")
    print("📊"*40)
    
    # Get chart configuration from GPT
    chart_config = await openai_service.generate_chart_config(
        data_context=data_context,
        user_query=query,
        chat_history=history_text
    )
    
    if not chart_config:
        print("⚠️  No chart config returned from GPT")
        print("📊"*40 + "\n")
        return False
    
    # Validate configuration
    is_valid, error_msg = validate_chart_config(chart_config)
    if not is_valid:
        print(f"⚠️  Invalid chart config: {error_msg}")
        print("📊"*40 + "\n")
        return False
    
    ct = chart_config.get("chart_type", "").lower()
    print(f"✅ Chart config received: {ct}")
    print(f"✅ Title: {chart_config.get('title', 'N/A')}")
    
    # Create chart using utility function
    try:
        fig = create_chart(chart_config)
        
        if fig:
            print(f"✅ Successfully created {ct} chart")
            print("📊"*40 + "\n")
            
            # Generate and stream text analysis to accompany the chart
            await generate_text_analysis(query, data_context, openai_service, chat_history)
            
            # Then send the chart
            await cl.Message(
                content=f"**Interactive {ct.title()} Chart:**",
                elements=[cl.Plotly(name="chart", figure=fig)]
            ).send()
            return True
        else:
            print(f"⚠️  Failed to create {ct} chart")
            
    except Exception as chart_error:
        print(f"⚠️  Chart creation failed: {chart_error}")
    
    print("📊"*40 + "\n")
    return False


async def _try_dataframe(query: str, data_context: str, openai_service, chat_history: list) -> bool:
    """
    Attempt to generate dataframe from CSV-like data using dataframe utilities
    
    Returns:
        True if successful, False otherwise
    """
    print("\n" + "📋"*40)
    print("📋 ATTEMPTING DATAFRAME GENERATION")
    print("📋"*40)
    
    if not data_context.strip():
        print("⚠️  No data context available for dataframe")
        print("📋"*40 + "\n")
        return False
    
    # Check if data looks tabular using utility function
    if not is_tabular_data(data_context):
        print("⚠️  Data doesn't appear to be in tabular format")
        print("📋"*40 + "\n")
        return False
    
    print("✅ Data appears to be tabular, attempting dataframe conversion")
    
    # Convert to dataframe using utility function
    dataframe = csv_to_cl_dataframe(data_context)
    if not dataframe:
        print("⚠️  Dataframe conversion failed")
        print("📋"*40 + "\n")
        return False
    
    print("✅ Dataframe created successfully")
    print("📋"*40 + "\n")
    
    # Generate and stream text analysis to accompany the dataframe
    await generate_text_analysis(query, data_context, openai_service, chat_history)
    
    # Then send the dataframe
    await cl.Message(
        content=f"**Tabular Data:**",
        elements=[dataframe]
    ).send()
    return True


async def _generate_hd_image(query: str, data_context: str, history_text: str, openai_service, chat_history: list):
    """
    Generate HD image as fallback visualization method using image_utils
    """
    print("\n" + "🖼️ "*40)
    print("🖼️  FALLING BACK TO HD IMAGE GENERATION")
    print("🖼️ "*40)
    
    # Build enhanced prompt
    enhanced_prompt = get_image_generation_prompt(
        user_query=query,
        data_context=data_context,
        chat_history=history_text
    )
    
    processing_msg = cl.Message(content="🎨 Generating high-quality image visualization...")
    await processing_msg.send()
    
    # Generate HD image using utility function
    image_result = await generate_hd_image(
        openai_service=openai_service,
        prompt=enhanced_prompt,
        size="1792x1024"
    )
    
    if image_result:
        # Generate and stream text analysis to accompany the image
        await generate_text_analysis(query, data_context, openai_service, chat_history)
        
        # Create image element based on type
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
        
        # Then send the image
        await cl.Message(
            content=f"**Image Visualization:**",
            elements=[img_el]
        ).send()
    else:
        print("\n" + "❌"*40)
        print("❌ ALL VISUALIZATION METHODS FAILED")
        print("❌"*40 + "\n")
        await cl.Message(content="Sorry, I couldn't generate any visualization. Please try rephrasing your request or ensure there's data available.").send()

