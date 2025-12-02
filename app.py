import chainlit as cl
from handlers.auth_handler import auth_callback as auth_handler
from handlers.chat_handler import handle_message
from handlers.profile_handler import chat_profile as build_chat_profiles
from handlers.welcome_handler import handle_chat_start
from supabase_handler.handler import handle_supabase_query
import os

@cl.password_auth_callback
async def auth_callback(username: str, password: str):
    """Authentication callback"""
    return await auth_handler(username, password)


@cl.set_chat_profiles
async def chat_profile(current_user: cl.User):
    """Delegate to profile handler to build chat profiles."""
    return await build_chat_profiles(current_user)


@cl.on_chat_start
async def on_chat_start():
    """On chat start callback - delegates to welcome handler."""
    await handle_chat_start()


@cl.on_message
async def main(message: cl.Message):
    """Main message handler"""
    print("\n" + "="*80)
    print("📨 MESSAGE RECEIVED")
    print("="*80)
    print(f"  Query: {message.content}")
    print("="*80 + "\n")
    
    # Always route to Supabase for now (for testing)
    print("🔄 Routing to Supabase handler...")
    chat_history = cl.chat_context.to_openai()
    # await handle_message(message)
    # Get disease name from chat profile
    disease_name = ""
    try:
        selected_profile = cl.user_session.get("chat_profile")
        disease_name = (selected_profile or "").strip()
    except Exception as e:
        print(f"Warning: failed to get disease name: {e}")
    
    await handle_supabase_query(message.content, chat_history, disease_name=disease_name)


@cl.on_chat_resume
async def on_chat_resume(thread):
    pass
