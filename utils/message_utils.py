"""
Message and chat history formatting utilities
Centralized functions for formatting messages, history, and context
"""

from typing import List, Dict, Any


def format_chat_history(chat_history: List[Dict[str, Any]], exclude_last: bool = True) -> str:
    """
    Format chat history as a text string
    
    Args:
        chat_history: List of chat messages with 'role' and 'content'
        exclude_last: Whether to exclude the last message (current query)
        
    Returns:
        Formatted history text or empty string if no history
    """
    if not chat_history or len(chat_history) == 0:
        return ""
    
    # Determine which messages to include
    messages_to_format = chat_history[:-1] if exclude_last else chat_history
    
    history_messages = []
    for msg in messages_to_format:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role != "system" and content:
            history_messages.append(f"{role.capitalize()}: {content}")
    
    return "\n".join(history_messages) if history_messages else ""


def build_message_preview(message: Dict[str, Any], max_length: int = 80) -> str:
    """
    Create a preview of a message for logging
    
    Args:
        message: Message dictionary with 'role' and 'content'
        max_length: Maximum length of preview
        
    Returns:
        Formatted preview string
    """
    role = message.get("role", "unknown")
    content = message.get("content", "")
    content_preview = content[:max_length].replace("\n", " ")
    if len(content) > max_length:
        content_preview += "..."
    return f"{role.upper()}: {content_preview}"


def build_system_message(system_instructions: str) -> Dict[str, str]:
    """
    Build a system message dictionary
    
    Args:
        system_instructions: System instructions text
        
    Returns:
        System message dictionary
    """
    return {
        "role": "system",
        "content": system_instructions
    }


def build_user_message(content: str) -> Dict[str, str]:
    """
    Build a user message dictionary
    
    Args:
        content: Message content
        
    Returns:
        User message dictionary
    """
    return {
        "role": "user",
        "content": content
    }


def build_assistant_message(content: str) -> Dict[str, str]:
    """
    Build an assistant message dictionary
    
    Args:
        content: Message content
        
    Returns:
        Assistant message dictionary
    """
    return {
        "role": "assistant",
        "content": content
    }


def count_message_tokens_estimate(messages: List[Dict[str, Any]]) -> int:
    """
    Estimate token count for a list of messages (rough approximation)
    
    Args:
        messages: List of message dictionaries
        
    Returns:
        Estimated token count
    """
    total_chars = sum(len(msg.get("content", "")) for msg in messages)
    # Rough estimate: ~4 characters per token (conservative)
    return total_chars // 4


def truncate_chat_history(
    chat_history: List[Dict[str, Any]], 
    max_messages: int = 30,
    max_tokens: int = 40000
) -> List[Dict[str, Any]]:
    """
    Intelligently truncate chat history to stay within token limits
    
    Strategy:
    1. Keep the most recent messages (they're most relevant)
    2. Limit by both message count and token count
    3. Always keep complete user-assistant pairs
    
    Args:
        chat_history: Full chat history
        max_messages: Maximum number of messages to keep (default: 30 = ~15 exchanges)
        max_tokens: Maximum estimated tokens (default: 40k tokens)
        
    Returns:
        Truncated chat history
    """
    if not chat_history:
        return []
    
    # Filter out system messages from history (they're added separately)
    filtered_history = [msg for msg in chat_history if msg.get("role") != "system"]
    
    # If we're under limits, return as-is
    if len(filtered_history) <= max_messages:
        estimated_tokens = count_message_tokens_estimate(filtered_history)
        if estimated_tokens <= max_tokens:
            return filtered_history
    
    # Take the most recent messages
    recent_history = filtered_history[-max_messages:]
    
    # Check token count and further truncate if needed
    estimated_tokens = count_message_tokens_estimate(recent_history)
    
    if estimated_tokens <= max_tokens:
        return recent_history
    
    # If still over limit, progressively remove older messages
    # Keep at least the last 10 messages (5 exchanges)
    min_messages = 10
    while len(recent_history) > min_messages and estimated_tokens > max_tokens:
        # Remove the oldest message pair (user + assistant)
        recent_history = recent_history[2:]
        estimated_tokens = count_message_tokens_estimate(recent_history)
    
    return recent_history


def manage_token_budget(
    system_message: Dict[str, Any],
    rag_context_message: Dict[str, Any],
    rag_ack_message: Dict[str, Any],
    chat_history: List[Dict[str, Any]],
    max_total_input_tokens: int = 150000
) -> List[Dict[str, Any]]:
    """
    Manage total token budget for GPT-5 input
    
    Priority order:
    1. System message (always included)
    2. RAG context (always included - it's why we did the query)
    3. Recent chat history (truncated if needed)
    
    Args:
        system_message: System instructions
        rag_context_message: RAG context from knowledge base
        rag_ack_message: Assistant acknowledgment of context
        chat_history: Full chat history
        max_total_input_tokens: Maximum total input tokens (default: 150k, leaves 50k buffer)
        
    Returns:
        Optimized message list within token budget
    """
    # Start with required messages
    messages = [system_message]
    current_tokens = count_message_tokens_estimate([system_message])
    
    # Add RAG context (priority 2 - essential)
    if rag_context_message and rag_ack_message:
        rag_tokens = count_message_tokens_estimate([rag_context_message, rag_ack_message])
        current_tokens += rag_tokens
        messages.extend([rag_context_message, rag_ack_message])
    
    # Calculate remaining budget for chat history
    remaining_tokens = max_total_input_tokens - current_tokens
    
    # Reserve at least 10k tokens for history, cap at 50k
    history_token_budget = min(max(remaining_tokens, 10000), 50000)
    
    # Truncate chat history to fit budget
    truncated_history = truncate_chat_history(
        chat_history=chat_history,
        max_messages=30,  # ~15 exchanges
        max_tokens=history_token_budget
    )
    
    messages.extend(truncated_history)
    
    # Log token usage for monitoring
    total_tokens = count_message_tokens_estimate(messages)
    print(f"\n💰 Token Budget:")
    print(f"  System: ~{count_message_tokens_estimate([system_message])} tokens")
    if rag_context_message:
        print(f"  RAG Context: ~{rag_tokens} tokens")
    print(f"  Chat History ({len(truncated_history)} messages): ~{count_message_tokens_estimate(truncated_history)} tokens")
    print(f"  Total Input: ~{total_tokens} tokens (Budget: {max_total_input_tokens})")
    print(f"  Remaining Buffer: ~{max_total_input_tokens - total_tokens} tokens")
    
    return messages


def print_message_structure(messages: List[Dict[str, Any]], title: str = "MESSAGE STRUCTURE"):
    """
    Print a formatted view of message structure for debugging
    
    Args:
        messages: List of message dictionaries
        title: Title for the output
    """
    print(f"\n📝 {title}:")
    for i, msg in enumerate(messages):
        preview = build_message_preview(msg, max_length=80)
        print(f"  [{i}] {preview}")
    print(f"\nTotal messages: {len(messages)}")
    print(f"Estimated tokens: ~{count_message_tokens_estimate(messages)}\n")

