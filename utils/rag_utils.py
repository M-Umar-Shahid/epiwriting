"""
RAG (Retrieval-Augmented Generation) utility functions
"""

from typing import List, Dict, Any, Optional
import chainlit as cl
from vectorstore import get_embedding_service, get_pinecone_service


def clean_filter_dict(filter_dict: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Remove None values from filter dictionary before sending to Pinecone
    
    Args:
        filter_dict: Dictionary with potentially None values
        
    Returns:
        Cleaned dictionary with only non-None values, or None if empty
    """
    if not filter_dict:
        return None
    # Remove keys where value is None or empty
    cleaned = {k: v for k, v in filter_dict.items() if v is not None}
    return cleaned if cleaned else None


def perform_rag_query(query_text: str, top_k: int = 1000, filter_dict: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """
    Perform RAG query using Pinecone vector store across all available namespaces
    
    Args:
        query_text: User's query text
        top_k: Number of results to return per namespace
        filter_dict: Optional metadata filters to apply
        
    Returns:
        List of relevant documents from Pinecone
    """
    try:
        embedding_service = get_embedding_service()
        pinecone_service = get_pinecone_service()
        
        # Create embedding for query
        query_embedding = embedding_service.create_embedding(query_text)
        
        # Figure out relevant namespaces for the selected disease profile
        selected_profile = cl.user_session.get("chat_profile")
        disease_name = (selected_profile or "").strip()
        normalized_prefix = disease_name.lower().replace(" ", "_") if disease_name else ""
        
        # Get all namespaces and filter to relevant ones
        all_namespaces = pinecone_service.get_all_namespaces()
        if normalized_prefix:
            namespaces = [ns for ns in all_namespaces if ns.startswith(normalized_prefix)]
        else:
            namespaces = all_namespaces
        
        print(f"Selected profile: '{disease_name}', normalized prefix: '{normalized_prefix}'")
        print(f"All namespaces: {all_namespaces}")
        print(f"Filtered namespaces (to be searched): {namespaces}")
        
        if not namespaces:
            print("Warning: No namespaces found in the index")
            return []
        
        print(f"Querying across {len(namespaces)} namespaces: {namespaces}")
        
        # Clean filter_dict to remove None values before sending to Pinecone
        cleaned_filter_dict = clean_filter_dict(filter_dict)
        
        # Query multiple namespaces
        if len(namespaces) > 1:
            results = pinecone_service.query_multiple_namespaces(
                query_embedding=query_embedding,
                namespaces=namespaces,
                top_k=top_k,
                filter_dict=cleaned_filter_dict,
                include_metadata=True
            )
        else:
            # Single namespace query
            results = pinecone_service.query(
                query_embedding=query_embedding,
                namespace=namespaces[0],
                top_k=top_k,
                filter_dict=cleaned_filter_dict,
                include_metadata=True
            )
        
        return results
    except Exception as e:
        print(f"Error in RAG query: {e}")
        return []


def format_context_for_openai(results: List[Dict[str, Any]]) -> str:
    """
    Format Pinecone results as context for OpenAI
    
    Args:
        results: List of results from Pinecone
        
    Returns:
        Formatted context string (only text content from metadata)
    """
    if not results:
        return "No relevant information found in the knowledge base."
    
    context_parts = []
    context_parts.append("Relevant information from the knowledge base:")
    context_parts.append("=" * 50)
    
    for i, result in enumerate(results, 1):
        metadata = result.get('metadata', {})
        score = result.get('score', 0)
        
        context_parts.append(f"\n[Source {i}] (Relevance: {score:.3f})")
        context_parts.append("-" * 30)
        
        # Add only the text content
        if 'text' in metadata:
            context_parts.append(metadata.get('text', ''))
        
        context_parts.append("")

    print("Length of context parts ", len(context_parts))
    
    return "\n".join(context_parts)

