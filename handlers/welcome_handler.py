"""
Welcome handler: manages welcome message display on chat start.
Prevents duplicate welcome messages when switching between chat profiles.
"""

import chainlit as cl
from utils.constants import DISCLAIMER, WELCOME_MESSAGE


async def handle_chat_start():
    """
    Handle chat start event - sends welcome message if not already sent.
    
    Uses multiple checks to prevent duplicate welcome messages:
    1. Session tracking (primary) - checks if welcome was sent for this thread/profile
    2. Chat history check (secondary) - verifies if welcome message exists in history
    3. Marks as sent before sending to prevent race conditions
    """
    welcome_content = f"{DISCLAIMER}\n\n{WELCOME_MESSAGE}"
    
    # Check user session first to see if we've already sent welcome message
    # This is the primary check to prevent duplicates
    thread_id = None
    try:
        thread_id = cl.chat_context.thread_id if hasattr(cl.chat_context, 'thread_id') else None
    except Exception:
        pass
    
    # Use thread_id for tracking if available, otherwise use profile
    if thread_id:
        welcome_sent_key = f"welcome_sent_thread_{thread_id}"
        if cl.user_session.get(welcome_sent_key):
            # Welcome message already sent for this thread
            return
    else:
        # Fallback: use profile-based tracking
        current_profile = cl.user_session.get("chat_profile")
        if current_profile:
            welcome_sent_key = f"welcome_sent_{current_profile}"
            if cl.user_session.get(welcome_sent_key):
                return
    
    # Also check chat history to see if welcome message already exists
    try:
        chat_history = cl.chat_context.to_openai()
        if chat_history and len(chat_history) > 0:
            # Check if the welcome message already exists in the chat history
            for msg in chat_history:
                if msg.get("role") == "assistant":
                    content = msg.get("content", "")
                    # Check if this message contains our welcome message
                    if DISCLAIMER in content and WELCOME_MESSAGE in content:
                        # Welcome message already exists, mark as sent and return
                        if thread_id:
                            cl.user_session.set(f"welcome_sent_thread_{thread_id}", True)
                        else:
                            current_profile = cl.user_session.get("chat_profile")
                            if current_profile:
                                cl.user_session.set(f"welcome_sent_{current_profile}", True)
                        return
    except Exception as e:
        # If we can't check chat context, continue to send welcome message
        print(f"Warning: Could not check chat context in on_chat_start: {e}")
    
    # Mark as sent before sending to prevent race conditions
    if thread_id:
        cl.user_session.set(f"welcome_sent_thread_{thread_id}", True)
    else:
        current_profile = cl.user_session.get("chat_profile")
        if current_profile:
            cl.user_session.set(f"welcome_sent_{current_profile}", True)
    
    # Send welcome message
    await cl.Message(content=welcome_content).send()

