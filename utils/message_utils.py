"""
Message and chat history formatting utilities
Centralized functions for formatting messages, history, and context
"""

from typing import List, Dict, Any
import tiktoken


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


def format_chat_history_with_visualizations(chat_history: List[Dict[str, Any]], exclude_last: bool = True) -> str:
    """
    Format chat history with special handling for visualizations (charts, figures, images).
    Includes information about previous visualizations so users can ask questions about them.
    
    This function detects visualizations through multiple methods:
    1. Checks message elements (if available in Chainlit format)
    2. Checks message content for visualization indicators
    3. Handles both object and dictionary element formats
    
    Args:
        chat_history: List of chat messages with 'role' and 'content'
        exclude_last: Whether to exclude the last message (current query)
        
    Returns:
        Formatted history text with visualization context or empty string if no history
    """
    if not chat_history or len(chat_history) == 0:
        return ""
    
    # Determine which messages to include
    messages_to_format = chat_history[:-1] if exclude_last else chat_history
    
    history_messages = []
    visualization_count = 0
    
    for msg in messages_to_format:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        elements = msg.get("elements", [])
        
        if role != "system" and content:
            # Check if this message contains a visualization
            has_visualization = False
            viz_type = None
            viz_title = None
            
            # METHOD 1: Check elements array (Chainlit stores elements here)
            if elements:
                for elem in elements:
                    # Handle both object and dictionary formats
                    elem_name = None
                    elem_type = None
                    
                    # Check if element is an object with attributes
                    if hasattr(elem, 'name'):
                        elem_name = elem.name
                    elif isinstance(elem, dict):
                        elem_name = elem.get("name")
                        elem_type = elem.get("type")
                    
                    # Check for Plotly charts
                    if elem_name == "chart" or elem_type == "plotly":
                        has_visualization = True
                        viz_type = "Interactive Plotly Chart"
                        # Try to extract title from figure if available
                        if hasattr(elem, 'figure'):
                            figure = elem.figure
                        elif isinstance(elem, dict) and 'figure' in elem:
                            figure = elem.get('figure')
                        else:
                            figure = None
                            
                        if figure:
                            # Try to get title from figure layout
                            if hasattr(figure, 'layout') and hasattr(figure.layout, 'title'):
                                title_obj = figure.layout.title
                                if hasattr(title_obj, 'text'):
                                    viz_title = title_obj.text
                                elif isinstance(title_obj, dict):
                                    viz_title = title_obj.get('text')
                        break
                    
                    # Check for images (multiple ways to detect)
                    elif (elem_name in ["visualization", "image"] or 
                          elem_type in ["image", "img"]):
                        has_visualization = True
                        viz_type = "Image Visualization"
                        # Try to extract description from content or name
                        if isinstance(elem, dict):
                            viz_title = elem.get("description") or elem.get("name")
                        break
                    
                    # Check for dataframes
                    elif elem_name == "dataframe" or elem_type == "dataframe":
                        has_visualization = True
                        viz_type = "Data Table"
                        break
            
            # METHOD 2: Check content for visualization indicators (fallback)
            # This helps when elements aren't available in history format
            if not has_visualization and content:
                content_lower = content.lower()
                # Check for chart indicators
                if any(phrase in content_lower for phrase in [
                    "interactive", "chart", "plotly", "bar chart", "pie chart", 
                    "line chart", "visualization chart"
                ]):
                    has_visualization = True
                    viz_type = "Interactive Plotly Chart"
                    # Try to extract title from content
                    if "chart:" in content:
                        parts = content.split("chart:", 1)
                        if len(parts) > 1:
                            viz_title = parts[1].strip().replace("**", "").strip()
                
                # Check for image indicators
                elif any(phrase in content_lower for phrase in [
                    "image visualization", "generated image", "hd image",
                    "visualization image"
                ]):
                    has_visualization = True
                    viz_type = "Image Visualization"
                
                # Check for dataframe indicators
                elif any(phrase in content_lower for phrase in [
                    "tabular data", "data table", "dataframe"
                ]):
                    has_visualization = True
                    viz_type = "Data Table"
            
            # Format the message with visualization context
            if has_visualization:
                visualization_count += 1
                viz_label = f"Visualization #{visualization_count}"
                if viz_title:
                    viz_label = f"{viz_label}: {viz_title}"
                
                # Format with visualization context
                history_messages.append(f"{role.capitalize()}: {content}")
                history_messages.append(f"  → Generated {viz_type} ({viz_label})")
            else:
                # Regular message
                history_messages.append(f"{role.capitalize()}: {content}")
    
    if history_messages:
        formatted = "\n".join(history_messages)
        if visualization_count > 0:
            formatted = f"""Previous conversation and visualizations:
{formatted}

Note: {visualization_count} visualization(s) were generated in this conversation. Users can reference these when asking follow-up questions."""
        return formatted
    
    return ""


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


def _get_encoding():
    """Get tiktoken encoding for GPT-5 (cl100k_base encoding)"""
    try:
        return tiktoken.get_encoding("cl100k_base")
    except Exception:
        # Fallback to o200k_base if cl100k_base not available (for newer models)
        try:
            return tiktoken.get_encoding("o200k_base")
        except Exception:
            # Last resort: use cl100k_base (should always be available)
            return tiktoken.encoding_for_model("gpt-4")


def count_message_tokens(messages: List[Dict[str, Any]], model: str = "gpt-5-2025-08-07") -> int:
    """
    Count exact tokens for a list of messages using tiktoken
    
    Args:
        messages: List of message dictionaries
        model: Model name (default: gpt-5-2025-08-07)
        
    Returns:
        Exact token count
    """
    try:
        encoding = tiktoken.encoding_for_model(model)
    except Exception:
        # Fallback to cl100k_base if model not found
        encoding = _get_encoding()
    
    tokens_per_message = 4  # Every message follows <|start|>{role/name}\n{content}<|end|>\n
    tokens_per_name = -1  # If there's a name, the role is omitted
    
    num_tokens = 0
    for message in messages:
        num_tokens += tokens_per_message
        for key, value in message.items():
            if isinstance(value, str):
                num_tokens += len(encoding.encode(value))
            if key == "name":
                num_tokens += tokens_per_name
    
    num_tokens += 3  # Every reply is primed with <|start|>assistant<|message|>
    return num_tokens


def count_text_tokens(text: str, model: str = "gpt-5-2025-08-07") -> int:
    """
    Count exact tokens for a text string using tiktoken
    
    Args:
        text: Text string
        model: Model name (default: gpt-5-2025-08-07)
        
    Returns:
        Exact token count
    """
    try:
        encoding = tiktoken.encoding_for_model(model)
    except Exception:
        # Fallback to cl100k_base if model not found
        encoding = _get_encoding()
    
    return len(encoding.encode(text))


# Keep old function names for backward compatibility but use exact counting
def count_message_tokens_estimate(messages: List[Dict[str, Any]]) -> int:
    """
    Count exact tokens for a list of messages using tiktoken (renamed from estimate)
    
    Args:
        messages: List of message dictionaries
        
    Returns:
        Exact token count
    """
    return count_message_tokens(messages)


def count_text_tokens_estimate(text: str) -> int:
    """
    Count exact tokens for a text string using tiktoken (renamed from estimate)
    
    Args:
        text: Text string
        
    Returns:
        Exact token count
    """
    return count_text_tokens(text)


def truncate_text_by_tokens(text: str, max_tokens: int, truncate_at_end: bool = False) -> str:
    """
    Truncate text to fit within token budget
    
    Args:
        text: Text to truncate
        max_tokens: Maximum number of tokens allowed
        truncate_at_end: If True, truncate from end. If False, truncate from beginning (keep most recent)
        
    Returns:
        Truncated text
    """
    if not text:
        return text
    
    # Calculate max characters (4 chars per token, conservative)
    max_chars = max_tokens * 4
    
    if len(text) <= max_chars:
        return text
    
    if truncate_at_end:
        # Truncate from end
        return text[:max_chars] + "\n\n[Context truncated due to length...]"
    else:
        # Truncate from beginning (keep most recent content)
        # Try to truncate at a reasonable boundary (newline or space)
        truncated = text[-max_chars:]
        # Find first newline after truncation point for cleaner cut
        first_newline = truncated.find('\n')
        if first_newline > 0 and first_newline < 100:  # If newline is close to start
            truncated = truncated[first_newline+1:]
        return "[Context truncated due to length...]\n\n" + truncated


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
    chat_history: List[Dict[str, Any]],
    user_query: str = None,
    max_total_input_tokens: int = 200000  # GPT-5 input limit is 200k tokens
) -> List[Dict[str, Any]]:
    """
    Build message list for GPT-5 input (NO TRUNCATION - includes all data)
    
    Priority order:
    1. System message (always included)
    2. RAG context (always included - no truncation)
    3. Chat history with heading (always included if available - no truncation)
    4. User query with heading (always included if provided - appears after chat history)
    
    Args:
        system_message: System instructions
        rag_context_message: RAG context from knowledge base
        chat_history: Full chat history
        user_query: User's current query
        max_total_input_tokens: Maximum total input tokens (default: 200k for GPT-5)
        
    Returns:
        Complete message list with all data (no truncation)
    """
    # Start with required messages
    messages = [system_message]
    
    # Add RAG context if available (NO TRUNCATION)
    if rag_context_message :
        messages.extend([rag_context_message])
    
    # Add full chat history (NO TRUNCATION) with heading
    # Filter out system messages from history (they're added separately)
    filtered_history = [msg for msg in chat_history if msg.get("role") != "system"]
    
    # Build a combined message with chat history and user query sections
    sections = []
    
    # Add chat history section with heading
    if filtered_history:
        sections.append("=== CHAT HISTORY ===")
        # Format chat history as text
        for msg in filtered_history:
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            sections.append(f"{role.capitalize()}: {content}")
    
    # Add user query section with heading (appears after chat history)
    if user_query:
        sections.append("\n=== USER QUERY ===")
        sections.append(user_query)
    
    # Create a single user message with all sections if we have content
    if sections:
        combined_content = "\n\n".join(sections)
        combined_message = build_user_message(combined_content)
        messages.append(combined_message)

    total_tokens = count_message_tokens(messages)
    system_tokens = count_message_tokens([system_message])
    rag_tokens = 0
    if rag_context_message :
        rag_tokens = count_message_tokens([rag_context_message])
    history_tokens = count_message_tokens(filtered_history) if filtered_history else 0
    
    print(f"\n💰 Token Count (Exact - using tiktoken):")
    print(f"  System: {system_tokens} tokens")
    if rag_context_message:
        print(f"  RAG Context: {rag_tokens} tokens")
    print(f"  Chat History ({len(filtered_history)} messages): {history_tokens} tokens")
    print(f"  Total Input: {total_tokens} tokens (GPT-5 Limit: {max_total_input_tokens})")
    print(f"  Remaining Buffer: {max_total_input_tokens - total_tokens} tokens")
    
    # Warn if over limit (but don't truncate)
    if total_tokens > max_total_input_tokens:
        print(f"  ⚠️  WARNING: Input tokens ({total_tokens}) exceed limit ({max_total_input_tokens})")
        print(f"  ⚠️  Request may fail - consider reducing RAG top_k or chat history")
    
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
    print(f"Exact tokens (tiktoken): {count_message_tokens(messages)}\n")

