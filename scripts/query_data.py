"""
Query Script for Pinecone
Search disease data using semantic similarity and metadata filters

Usage:
    # Basic query
    python scripts/query_data.py --query "epilepsy cases in 2018" --disease Epilepsia
    
    # Query with filters
    python scripts/query_data.py --query "hospitalization data" --disease Epilepsia --filters '{"year": 2018, "state": "AL"}'
    
    # Query with more results
    python scripts/query_data.py --query "high death rates" --disease Epilepsia --top-k 20
"""

import sys
import os
import json
import argparse
from typing import Dict, Any, Optional

# Add parent directory to path for imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from vectorstore import get_embedding_service, get_pinecone_service

# Get singleton instances
embedding_service = get_embedding_service()
pinecone_service = get_pinecone_service()


def format_result(result: Dict[str, Any], index: int) -> str:
    """
    Format a single search result for display
    
    Args:
        result: Result dictionary from Pinecone
        index: Result index number
        
    Returns:
        Formatted string
    """
    output = []
    output.append(f"\n{'='*80}")
    output.append(f"Result #{index + 1} (Score: {result['score']:.4f})")
    output.append(f"{'='*80}")
    output.append(f"ID: {result['id']}")
    
    metadata = result.get('metadata', {})
    
    # Show text first if available
    if 'text' in metadata:
        output.append(f"\nText:\n{metadata['text']}")
        output.append(f"\n{'-'*80}")
    
    # Show other metadata
    output.append("\nMetadata:")
    for key, value in sorted(metadata.items()):
        if key != 'text' and key != 'columns':
            formatted_key = key.replace('_', ' ').title()
            output.append(f"  {formatted_key}: {value}")
    
    return "\n".join(output)


def query_data(
    query_text: str,
    disease: str,
    top_k: int = 10,
    filters: Optional[Dict[str, Any]] = None,
    multiple_namespaces: bool = False
):
    """
    Query the Pinecone database
    
    Args:
        query_text: Natural language query
        disease: Disease name to search in (or comma-separated for multiple)
        top_k: Number of results to return
        filters: Optional metadata filters
        multiple_namespaces: Whether to search multiple namespaces
    """
    print(f"\n{'='*80}")
    print("QUERY DETAILS")
    print(f"{'='*80}")
    print(f"Query: {query_text}")
    print(f"Disease: {disease}")
    print(f"Top K: {top_k}")
    if filters:
        print(f"Filters: {json.dumps(filters, indent=2)}")
    print(f"Multiple Namespaces: {multiple_namespaces}")
    print(f"{'='*80}\n")
    
    # Create embedding for query
    print("Creating query embedding...")
    query_embedding = embedding_service.create_embedding(query_text)
    
    # Determine namespaces to search
    if multiple_namespaces and "," in disease:
        namespaces = [d.strip().lower().replace(" ", "_") for d in disease.split(",")]
        print(f"Searching in multiple namespaces: {namespaces}")
        results = pinecone_service.query_multiple_namespaces(
            query_embedding=query_embedding,
            namespaces=namespaces,
            top_k=top_k,
            filter_dict=filters,
            include_metadata=True
        )
    else:
        # Single namespace
        namespace = disease.lower().replace(" ", "_")
        print(f"Searching in namespace '{namespace}'...")
        results = pinecone_service.query(
            query_embedding=query_embedding,
            namespace=namespace,
            top_k=top_k,
            filter_dict=filters,
            include_metadata=True
        )
    
    # Display results
    if not results:
        print("\n✗ No results found")
        return
    
    print(f"\n✓ Found {len(results)} result(s)")
    
    for idx, result in enumerate(results):
        print(format_result(result, idx))
    
    print(f"\n{'='*80}")
    print(f"Total Results: {len(results)}")
    print(f"{'='*80}\n")


def main():
    parser = argparse.ArgumentParser(
        description="Query disease data from Pinecone vector database"
    )
    parser.add_argument(
        "--query",
        required=True,
        help="Natural language query text"
    )
    parser.add_argument(
        "--disease",
        required=True,
        help="Disease name to search in (e.g., Epilepsia)"
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=10,
        help="Number of results to return (default: 10)"
    )
    parser.add_argument(
        "--filters",
        help='Metadata filters as JSON (e.g., \'{"year": 2018, "state": "AL"}\')'
    )
    parser.add_argument(
        "--multiple-namespaces",
        action="store_true",
        help="Search multiple namespaces (use comma-separated disease names)"
    )
    parser.add_argument(
        "--year-range",
        help="Year range filter (e.g., '2018-2020')"
    )
    parser.add_argument(
        "--numeric-range",
        help="Numeric range filter (e.g., 'average_age:30-50')"
    )
    
    args = parser.parse_args()
    
    # Parse filters if provided
    filters = None
    if args.filters:
        try:
            filters = json.loads(args.filters)
        except json.JSONDecodeError as e:
            print(f"Error: Invalid JSON in filters: {e}")
            sys.exit(1)
    
    # Handle year range filter
    if args.year_range:
        try:
            start_year, end_year = map(int, args.year_range.split('-'))
            year_filter = pinecone_service.create_date_range_filter(start_year, end_year)
            if filters:
                filters = {"$and": [filters, year_filter]}
            else:
                filters = year_filter
        except ValueError:
            print(f"Error: Invalid year range format. Use 'start-end' (e.g., '2018-2020')")
            sys.exit(1)
    
    # Handle numeric range filter
    if args.numeric_range:
        try:
            field, range_str = args.numeric_range.split(':')
            min_val, max_val = map(float, range_str.split('-'))
            numeric_filter = pinecone_service.create_numeric_range_filter(field, min_val, max_val)
            if filters:
                filters = {"$and": [filters, numeric_filter]}
            else:
                filters = numeric_filter
        except ValueError:
            print(f"Error: Invalid numeric range format. Use 'field:min-max' (e.g., 'average_age:30-50')")
            sys.exit(1)
    
    try:
        query_data(
            query_text=args.query,
            disease=args.disease,
            top_k=args.top_k,
            filters=filters,
            multiple_namespaces=args.multiple_namespaces
        )
    except Exception as e:
        print(f"\n✗ Error during query: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
