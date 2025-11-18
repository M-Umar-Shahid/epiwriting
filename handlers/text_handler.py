"""
Text handler for Epiwriting application
Handles all text-based responses with RAG integration
"""

from typing import Optional, List
import chainlit as cl
import asyncio
from services.openai import get_openai_service
from services.db_service import get_db_pool
from utils.prompts import get_system_instructions, format_rag_context_message
from utils.rag_utils import (
    perform_rag_query,
    format_context_for_openai,
    get_relevant_namespaces_for_current_profile,
    namespaces_to_dataset_labels,
)
from utils.message_utils import (
    build_system_message,
    build_user_message,
    build_assistant_message,
    manage_token_budget
)


async def handle_text_response(query: str, needs_rag: bool, filters: dict, target_namespaces: Optional[List[str]], openai_service, chat_history: list, loading_msg: cl.Message = None):
    """
    Handle text-based responses with optional RAG integration
    
    Args:
        query: User's query text
        needs_rag: Whether to fetch data from knowledge base
        filters: Filters to apply to RAG query (if any)
        target_namespaces: Optional list of specific namespaces to query
        openai_service: OpenAI service instance
        chat_history: Previous conversation history
        loading_msg: Optional existing loading message to reuse
    """
    try:
        # Use provided loading message or create new one
        if loading_msg is None:
            loading_msg = cl.Message(content="🔍 Analyzing your question and preparing response...")
            await loading_msg.send()
        
        if needs_rag:
            loading_msg.content = "📚 Searching knowledge base..."
            await loading_msg.update()
            await asyncio.sleep(0.3)  # Smooth transition
            
            # Log filters before RAG query with better formatting
            print("\n" + "="*80)
            print("📊 TEXT HANDLER - RAG QUERY")
            print("="*80)
            print(f"  Query: {query}")
            print(f"  Filters: {filters}")
            print("="*80 + "\n")
            
            rag_results = await asyncio.to_thread(
                perform_rag_query, 
                query, 
                filter_dict=filters,
                target_namespaces=target_namespaces
            )
            context = format_context_for_openai(rag_results)
        else:
            context = "No specific knowledge base data needed for this query."
        
        loading_msg.content = "💭 Generating response..."
        await loading_msg.update()
        await asyncio.sleep(1.5)  # Give user time to see the generating message
        
        # Get disease name explicitly from database using the chat profile name
        # The chat profile name IS the disease name (set in profile_handler.py)
        profile_name = cl.user_session.get("chat_profile") or ""
        disease_name = profile_name  # Default to profile name
        
        # Fetch the explicit disease name from database to ensure accuracy
        if profile_name:
            try:
                pool = await get_db_pool()
                query = """
                    SELECT d.name FROM "Disease" d
                    WHERE lower(d.name) = lower($1)
                    LIMIT 1
                """
                async with pool.acquire() as conn:
                    row = await conn.fetchrow(query, profile_name)
                    if row and row.get("name"):
                        disease_name = row.get("name")
            except Exception as e:
                print(f"Warning: failed to fetch disease name for profile '{profile_name}': {e}")
                # Fallback to profile name if DB query fails
        
        # Get available datasets (EW namespaces) for this disease to include in prompt
        available_datasets = []
        try:
            namespaces = get_relevant_namespaces_for_current_profile()
            available_datasets = namespaces_to_dataset_labels(namespaces, disease_name)
        except Exception as e:
            print(f"Warning: failed to get available datasets for '{disease_name}': {e}")
        
        # Try to get prompt from database first, then fallback to function
        base_prompt_from_db = None
        if disease_name:
            try:
                pool = await get_db_pool()
                query = """
                    SELECT d."systemPrompt" FROM "Disease" d
                    WHERE lower(d.name) = lower($1)
                    LIMIT 1
                """
                async with pool.acquire() as conn:
                    row = await conn.fetchrow(query, disease_name)
                    if row and row.get("systemPrompt"):
                        base_prompt_from_db = row.get("systemPrompt")
                        print(f"Found prompt in database for '{disease_name}'")
            except Exception as e:
                print(f"Warning: failed to fetch system prompt from database for '{disease_name}': {e}")
        
        # Get system instructions with base prompt from DB (if found) and append disease name + datasets
        default_prompt = get_system_instructions(
            disease_name=disease_name,
            available_datasets=available_datasets,
            base_prompt=base_prompt_from_db
        )
        
        if base_prompt_from_db:
            print(f"Using prompt from database with appended disease info and datasets for '{disease_name}'")
        else:
            print(f"Using default system instructions (no database prompt found) for '{disease_name}'")
        
        system_message = build_system_message(default_prompt)
        
        context_message = None
        context_ack = None
        if needs_rag and context != "No specific knowledge base data needed for this query.":
            context_message = build_user_message(format_rag_context_message(context))
            context_ack = build_assistant_message(
                "I understand. I will use this knowledge base context to answer the user's questions accurately."
            )
        
        messages = manage_token_budget(
            system_message=system_message,
            rag_context_message=context_message,
            rag_ack_message=context_ack,
            chat_history=chat_history,
            max_total_input_tokens=200000  # GPT-5 input limit is 200k tokens
        )

        
        msg = cl.Message(content="")
        
        stream = await openai_service.stream_chat_completion(
            messages=messages,
            model="gpt-5-2025-08-07",
            temperature=0.1,
            max_completion_tokens=32000  # Increased output tokens (GPT-5 default is ~32k)
        )
        
        finish_reason = None
        first_token = True
        async for part in stream:
            if token := part.choices[0].delta.content or "":
                # Remove loading message when first token arrives
                if first_token:
                    await loading_msg.remove()
                    first_token = False
                await msg.stream_token(token)
            
            if part.choices[0].finish_reason:
                finish_reason = part.choices[0].finish_reason
        
        await msg.update()
        
        if finish_reason == "length":
            await cl.Message(content="⚠️ *Note: The response above was truncated due to length. Try asking for a more specific subset of the data.*").send()
        
    except Exception as e:
        print(f"Error in text handler: {str(e)}")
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
        system_message = build_system_message(
            "You are a data analyst providing brief text summaries. Provide ONLY plain text analysis - no images, no charts, no visualization markdown syntax, no image links. Keep it concise (2-3 sentences)."
        )
        
        context_message = None
        context_ack = None
        if data_context and data_context != "No specific knowledge base data needed for this query.":
            context_message = build_user_message(format_rag_context_message(data_context))
            context_ack = build_assistant_message(
                "I understand. I will use this knowledge base context to answer the user's questions accurately."
            )
        
        # Use token management for this shorter task
        messages = manage_token_budget(
            system_message=system_message,
            rag_context_message=context_message,
            rag_ack_message=context_ack,
            chat_history=chat_history,
            max_total_input_tokens=200000  # GPT-5 input limit is 200k tokens
        )
        
        analysis_instruction = build_user_message(
            f"{query}\n\nPlease provide a brief TEXT ONLY analysis (2-3 sentences) of the key findings from the data. DO NOT include any images, charts, or visualization markdown. Just provide the text analysis. A visualization will be automatically generated separately."
        )
        messages.append(analysis_instruction)
        
        msg = cl.Message(content="")
        
        stream = await openai_service.stream_chat_completion(
            messages=messages,
            model="gpt-4o-mini",
            temperature=0.1,
            max_completion_tokens=300
        )
        
        finish_reason = None
        async for part in stream:
            if token := part.choices[0].delta.content or "":
                await msg.stream_token(token)
            
            if part.choices[0].finish_reason:
                finish_reason = part.choices[0].finish_reason
        
        await msg.update()
        
    except Exception as e:
        print(f"Error generating text analysis: {e}")

