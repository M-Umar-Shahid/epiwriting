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


def get_relevant_namespaces_for_current_profile() -> List[str]:
    """
    Return the list of Pinecone namespaces relevant to the currently selected
    chat profile (disease). Namespaces are filtered by a normalized disease
    prefix derived from the profile name.
    """
    pinecone_service = get_pinecone_service()
    selected_profile = cl.user_session.get("chat_profile")
    disease_name = (selected_profile or "").strip()
    normalized_prefix = disease_name.lower().replace(" ", "_") if disease_name else ""

    all_namespaces = pinecone_service.get_all_namespaces()
    if normalized_prefix:
        namespaces = [ns for ns in all_namespaces if ns.startswith(normalized_prefix)]
    else:
        namespaces = all_namespaces

    return namespaces


def namespaces_to_dataset_labels(namespaces: List[str], disease_name: str) -> List[str]:
    """
    Convert internal namespace strings to user-facing dataset labels.
    - Hides the term "namespace" from users
    - Removes the disease prefix when present
    - Adds the EW prefix: "EW <Dataset Name> - (Disease Name)"
    """
    labels: List[str] = []
    normalized_prefix = disease_name.lower().replace(" ", "_") if disease_name else ""
    prefix_with_sep = f"{normalized_prefix}_" if normalized_prefix else ""
    
    # Format disease name for display
    disease_display = disease_name.strip() if disease_name else ""

    for ns in namespaces:
        name_part = ns
        if prefix_with_sep and ns.startswith(prefix_with_sep):
            name_part = ns[len(prefix_with_sep):]
        # Humanize: underscores -> spaces, title case
        human = name_part.replace("_", " ").strip().title()
        # Format: "EW Dataset Name - (Disease Name)"
        if disease_display:
            labels.append(f"EW {human} - ({disease_display})")
        else:
            labels.append(f"EW {human}")
    return labels


def perform_rag_query(query_text: str, top_k: int = 1000, filter_dict: Optional[Dict[str, Any]] = None, target_namespaces: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """
    Perform RAG query using Pinecone vector store across specified or all available namespaces
    
    Args:
        query_text: User's query text
        top_k: Number of results to return per namespace
        filter_dict: Optional metadata filters to apply
        target_namespaces: Optional list of specific namespaces to query. If None, queries all namespaces for the current disease profile.
        
    Returns:
        List of relevant documents from Pinecone
    """
    try:
        embedding_service = get_embedding_service()
        pinecone_service = get_pinecone_service()
        
        # Create embedding for query
        query_embedding = embedding_service.create_embedding(query_text)
        
        # Determine which namespaces to query
        selected_profile = cl.user_session.get("chat_profile")
        disease_name = (selected_profile or "").strip()
        
        if target_namespaces is not None and len(target_namespaces) > 0:
            # Use the specified target namespaces from query analysis
            namespaces = target_namespaces
            print(f"Using target namespaces from query analysis: {namespaces}")
        else:
            # Fallback to all namespaces for the current disease profile
            namespaces = get_relevant_namespaces_for_current_profile()
            print(f"Using all available namespaces for disease profile: {namespaces}")
        
        print(f"Selected profile: '{disease_name}'")
        all_namespaces = get_pinecone_service().get_all_namespaces()
        # print(f"All namespaces: {all_namespaces}")
        print(f"Namespaces to be searched: {namespaces}")
        
        if not namespaces:
            print("Warning: No namespaces found in the index")
            return []
        
        print(f"Querying across {len(namespaces)} namespaces: {namespaces}")
        
        # Log original filters with better formatting
        print("\n" + "-"*80)
        print("🔍 RAG QUERY - FILTER PROCESSING")
        print("-"*80)
        print(f"  Original filters received: {filter_dict}")
        
        # Clean filter_dict to remove None values before sending to Pinecone
        cleaned_filter_dict = clean_filter_dict(filter_dict)
        
        # Log cleaned filters
        print(f"  Cleaned filters (after removing None values): {cleaned_filter_dict}")
        
        if cleaned_filter_dict:
            print(f"  ✅ Applying {len(cleaned_filter_dict)} filter(s) to Pinecone query")
            for key, value in cleaned_filter_dict.items():
                print(f"     - {key}: {value}")
        else:
            print(f"  ⚠️  No filters to apply (querying all records)")
        print("-"*80 + "\n")
        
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
        
        # Print first 10 records to verify filters are working
        print("\n" + "="*80)
        print("📋 FIRST 10 RAG RESULTS (to verify filters)")
        print("="*80)
        if cleaned_filter_dict:
            print(f"Applied filters: {cleaned_filter_dict}")
        else:
            print("No filters applied (querying all records)")
        print(f"Queried namespaces: {namespaces}")
        print(f"Top K requested: {top_k}")
        print()
        if results:
            print(f"✅ Total results returned: {len(results)}")
            print(f"\nShowing first {min(10, len(results))} records:\n")
            for i, result in enumerate(results[:10], 1):
                metadata = result.get('metadata', {})
                score = result.get('score', 0)
                print(f"[Record {i}] Score: {score:.4f}")
                # Print key metadata fields that are commonly filtered
                filter_keys = ['year', 'region', 'state', 'gender', 'city', 'icd_description', 'procedure', 'treatment']
                printed_keys = []
                for key in filter_keys:
                    if key in metadata:
                        print(f"  {key}: {metadata[key]}")
                        printed_keys.append(key)
                # Print a few more metadata keys if we haven't printed many
                remaining_keys = [k for k in metadata.keys() if k not in printed_keys and k not in ['text', 'columns', 'disease']]
                if remaining_keys and len(printed_keys) < 5:
                    for key in remaining_keys[:5-len(printed_keys)]:
                        print(f"  {key}: {metadata[key]}")
                # Print text snippet if available
                if 'text' in metadata:
                    text_preview = metadata['text'][:200] + "..." if len(metadata['text']) > 200 else metadata['text']
                    print(f"  text: {text_preview}")
                print()
        else:
            print("⚠️  No results returned!")
            if cleaned_filter_dict:
                print("   This might indicate that filters are too restrictive or no records match the criteria.")
        print("="*80 + "\n")
        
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
    context_parts.append("=" * 5)
    
    for i, result in enumerate(results, 1):
        metadata = result.get('metadata', {})
        # context_parts.append(f"\n[Source {i}]")
        context_parts.append("-" * 5)
        
        # Add only the text content
        if 'text' in metadata:
            context_parts.append(metadata.get('text', ''))
        
        context_parts.append("\n")

    print("Length of context parts ", len(context_parts))
    
    return "\n".join(context_parts)

