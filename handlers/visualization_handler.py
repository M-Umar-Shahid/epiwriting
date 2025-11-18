"""
Visualization handler for Epiwriting application
Handles all visualization requests: charts, dataframes, and images
"""

from typing import Optional, List
import chainlit as cl
import asyncio
import re
from utils.prompts import get_image_generation_prompt
from utils.rag_utils import perform_rag_query, format_context_for_openai
from utils.visuals import csv_to_cl_dataframe, is_tabular_data
from utils.chart_utils import create_chart, validate_chart_config
from utils.image_utils import generate_hd_image
from utils.message_utils import format_chat_history, format_chat_history_with_visualizations
from handlers.text_handler import generate_text_analysis


async def handle_visualization_request(query: str, needs_rag: bool, filters: dict, target_namespaces: Optional[List[str]], openai_service, chat_history: list, loading_msg: cl.Message = None, include_text_analysis: bool = True):
    """
    Handle requests that need visualization with priority order:
    1. Interactive Plotly charts (PRIMARY - best user experience)
    2. CSV/Tabular data via cl.Dataframe
    3. HD Image generation (FALLBACK ONLY)
    
    NOW INCLUDES: Optional text analysis before visualization for better context!
    
    Args:
        query: User's original query
        needs_rag: Whether to include data from knowledge base
        filters: Filters to apply (if any)
        target_namespaces: Optional list of specific namespaces to query
        openai_service: OpenAI service instance
        chat_history: Previous conversation history for context
        loading_msg: Optional existing loading message to reuse
        include_text_analysis: Whether to generate brief text analysis before visualization (default: True)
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
        
        # Use fixed top_k of 1500 (same as text handler) for visualization requests
        top_k = 1500
        
        data_context = ""
        if needs_rag:
            loading_msg.content = "📚 Fetching data from knowledge base..."
            await loading_msg.update()
            await asyncio.sleep(0.3)  # Smooth transition
            data_context = await _fetch_rag_data(query, filters, top_k=top_k, target_namespaces=target_namespaces)
        
        loading_msg.content = "📈 Generating interactive chart..."
        await loading_msg.update()
        await asyncio.sleep(0.3)  # Smooth transition
        chart_success = await _try_plotly_chart(query, data_context, history_text, openai_service, chat_history, loading_msg, include_text_analysis)
        if chart_success:
            return
        
        loading_msg.content = "📋 Preparing data table..."
        await loading_msg.update()
        await asyncio.sleep(0.3)  # Smooth transition
        dataframe_success = await _try_dataframe(query, data_context, openai_service, chat_history, loading_msg, include_text_analysis)
        if dataframe_success:
            return

        loading_msg.content = "🎨 Generating high-quality image visualization..."
        await loading_msg.update()
        await asyncio.sleep(0.3)  # Smooth transition
        await _generate_hd_image(query, data_context, history_text, openai_service, chat_history, loading_msg, include_text_analysis)
            
    except Exception as e:
        print(f"Error in visualization handler: {str(e)}")
        import traceback
        print(traceback.format_exc())
        await cl.Message(content=f"Error generating visualization: {str(e)}").send()


async def _handle_multiple_charts_request(query: str, filters: dict, target_namespaces: Optional[List[str]], openai_service, chat_history: list, loading_msg: cl.Message = None):
    """
    Dynamic handler for multiple charts/datasets requests.
    Generates trend charts for specified or all available datasets/namespaces.
    
    For each namespace:
    1. Fetch 1500 records (all years, no year filter unless specified)
    2. Generate a trend chart showing volume over time
    3. Display all charts together
    
    Args:
        query: User's original query
        filters: Filters to apply (year filter will be removed for trend charts)
        target_namespaces: List of namespaces to generate charts for (if empty, uses all available)
        openai_service: OpenAI service instance
        chat_history: Previous conversation history
        loading_msg: Optional loading message
    """
    from utils.rag_utils import get_relevant_namespaces_for_current_profile, namespaces_to_dataset_labels
    from utils.message_utils import format_chat_history_with_visualizations
    from utils.chart_utils import create_chart, validate_chart_config
    import chainlit as cl
    
    try:
        if loading_msg is None:
            loading_msg = cl.Message(content=f"📊 Preparing charts for {len(target_namespaces) if target_namespaces else 'all'} dataset(s)...")
            await loading_msg.send()
        else:
            loading_msg.content = f"📊 Preparing charts for {len(target_namespaces) if target_namespaces else 'all'} dataset(s)..."
            await loading_msg.update()
        
        # Use provided namespaces or get all available
        if not target_namespaces:
            namespaces = get_relevant_namespaces_for_current_profile()
        else:
            namespaces = target_namespaces
        
        if not namespaces:
            await cl.Message(content="⚠️ No datasets found for the current disease profile.").send()
            return
        
        # Get disease name for dataset labels
        profile_name = cl.user_session.get("chat_profile") or ""
        disease_name = profile_name
        
        # Format chat history
        history_text = format_chat_history_with_visualizations(chat_history, exclude_last=True)
        
        # Remove year filter if present (we want all years for trend charts)
        filters_no_year = {}
        if filters:
            filters_no_year = {k: v for k, v in filters.items() if k.lower() != 'year'}
        
        top_k = 1500
        charts_generated = 0
        
        # Loop through each namespace and generate a trend chart
        for i, namespace in enumerate(namespaces, 1):
            try:
                # Update loading message
                # Get proper dataset label using namespaces_to_dataset_labels
                dataset_labels = namespaces_to_dataset_labels([namespace], disease_name)
                dataset_label = dataset_labels[0] if dataset_labels else namespace.replace("_", " ").title()
                loading_msg.content = f"📊 Generating trend chart {i}/{len(namespaces)}: {dataset_label}..."
                await loading_msg.update()
                
                # Fetch data for this namespace (all years, no year filter)
                data_context = await _fetch_rag_data(
                    query="trend over time all years",
                    filters=filters_no_year,
                    top_k=top_k,
                    target_namespaces=[namespace]
                )
                
                if not data_context or data_context == "No relevant information found in the knowledge base.":
                    print(f"⚠️ No data found for namespace: {namespace}")
                    continue
                
                # Generate trend chart for this dataset
                # Use a specific query for trend charts
                trend_query = f"Create a line chart showing trend over time (all years) for {dataset_label}. X-axis should be Year, Y-axis should be Volume (sum of Number of Hospitalizations or Number of Patients or Number of Procedures, depending on what's available in the data)."
                
                chart_config = await openai_service.generate_chart_config(
                    data_context=data_context,
                    user_query=trend_query,
                    chat_history=history_text
                )
                
                if not chart_config:
                    print(f"❌ Chart config generation failed for namespace: {namespace}")
                    continue
                
                is_valid, error_msg = validate_chart_config(chart_config)
                if not is_valid:
                    print(f"❌ Chart config validation failed for {namespace}: {error_msg}")
                    continue
                
                # Create and display the chart
                fig = create_chart(chart_config)
                if fig:
                    # Extract chart title
                    chart_title = "Trend Over Time"
                    if "layout" in chart_config and "title" in chart_config["layout"]:
                        title_obj = chart_config["layout"]["title"]
                        if isinstance(title_obj, dict) and "text" in title_obj:
                            chart_title = title_obj["text"]
                        elif isinstance(title_obj, str):
                            chart_title = title_obj
                    
                    # Display the chart
                    await cl.Message(
                        content=f"**{chart_title}**",
                        elements=[cl.Plotly(name=f"chart_{namespace}", figure=fig)]
                    ).send()
                    
                    charts_generated += 1
                    print(f"✅ Generated trend chart for {namespace}")
                
            except Exception as e:
                print(f"Error generating chart for namespace {namespace}: {e}")
                import traceback
                traceback.print_exc()
                continue
        
        # Remove loading message
        await loading_msg.remove()
        
        if charts_generated > 0:
            await cl.Message(content=f"✅ Generated {charts_generated} trend chart(s) for available datasets.").send()
        else:
            await cl.Message(content="⚠️ Could not generate charts for any datasets.").send()
            
    except Exception as e:
        print(f"Error in main charts handler: {str(e)}")
        import traceback
        traceback.print_exc()
        await cl.Message(content=f"Error generating main charts: {str(e)}").send()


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


async def _try_plotly_chart(query: str, data_context: str, history_text: str, openai_service, chat_history: list, loading_msg: cl.Message, include_text_analysis: bool = True) -> bool:
    """
    Attempt to generate interactive Plotly chart using chart_utils
    
    This function now handles the new professional chart format with full Plotly JSON
    (data, layout, config) for beautiful, publication-ready charts with interactive toolbars.
    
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
        print("❌ Chart config generation returned None")
        return False
    
    is_valid, error_msg = validate_chart_config(chart_config)
    if not is_valid:
        print(f"❌ Chart config validation failed: {error_msg}")
        return False
    
    try:
        fig = create_chart(chart_config)
        
        if fig:
            # Keep loading message visible during text analysis (if enabled)
            if include_text_analysis:
                await generate_text_analysis(query, data_context, openai_service, chat_history)
            
            # Remove loading message just before showing chart
            await loading_msg.remove()
            
            # Extract chart title and type from config (supports both new and old formats)
            chart_title = "Interactive Chart"
            chart_type = "Chart"
            
            # NEW FORMAT: Extract from layout.title
            if "layout" in chart_config and "title" in chart_config["layout"]:
                title_obj = chart_config["layout"]["title"]
                if isinstance(title_obj, dict) and "text" in title_obj:
                    # Extract text from HTML-formatted title (remove HTML tags for display)
                    title_text = title_obj["text"]
                    # Remove HTML tags for clean display in message
                    chart_title = re.sub(r'<[^>]+>', '', title_text).strip()
                elif isinstance(title_obj, str):
                    chart_title = title_obj
            
            # Extract chart type from first trace
            if "data" in chart_config and len(chart_config["data"]) > 0:
                first_trace = chart_config["data"][0]
                trace_type = first_trace.get("type", "chart")
                chart_type = trace_type.title() if trace_type else "Chart"
            
            # OLD FORMAT: Fallback to old format fields
            elif "chart_type" in chart_config:
                ct = chart_config.get("chart_type", "").lower()
                chart_type = ct.title() if ct else "Chart"
                chart_title = chart_config.get("title", f"{chart_type} Chart")
            
            # Send the chart with proper title
            await cl.Message(
                content=f"**{chart_type}: {chart_title}**",
                elements=[cl.Plotly(name="chart", figure=fig)]
            ).send()
            
            print(f"✅ Successfully rendered {chart_type} chart: {chart_title}")
            return True
        else:
            print("❌ Chart creation returned None")
            return False
            
    except Exception as chart_error:
        print(f"❌ Chart creation failed: {chart_error}")
        import traceback
        print(traceback.format_exc())
        return False


async def _try_dataframe(query: str, data_context: str, openai_service, chat_history: list, loading_msg: cl.Message, include_text_analysis: bool = True) -> bool:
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
    
    # Keep loading message visible during text analysis (if enabled)
    if include_text_analysis:
        await generate_text_analysis(query, data_context, openai_service, chat_history)
    
    # Remove loading message just before showing dataframe
    await loading_msg.remove()
    
    await cl.Message(
        content=f"**Tabular Data:**",
        elements=[dataframe]
    ).send()
    return True


async def _generate_hd_image(query: str, data_context: str, history_text: str, openai_service, chat_history: list, loading_msg: cl.Message, include_text_analysis: bool = True):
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
        # Keep loading message visible during text analysis (if enabled)
        if include_text_analysis:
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

