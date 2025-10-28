"""
Data Ingestion Script for Pinecone
Processes JSON/Excel files and creates embeddings for disease data

Usage:
    python scripts/ingest_data.py --file data/epilepsy.json
    python scripts/ingest_data.py --file data/epilepsy.xlsx --disease Epilepsia
    python scripts/ingest_data.py --file data/epilepsy.json --limit 900 --rows-per-embedding 1
"""

import sys
import os
import json
import argparse
from pathlib import Path
from typing import List, Dict, Any, Optional
from tqdm import tqdm
import pandas as pd

# Add parent directory to path for imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from vectorstore import get_embedding_service, get_pinecone_service

# Get singleton instances
embedding_service = get_embedding_service()
pinecone_service = get_pinecone_service()


def load_json_data(file_path: str) -> Dict[str, List[Dict[str, Any]]]:
    """
    Load data from JSON file
    Expected format: {"DiseaseName": [{row1}, {row2}, ...]}
    
    Args:
        file_path: Path to JSON file
        
    Returns:
        Dictionary with disease names as keys and list of rows as values
    """
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    # Validate structure
    if not isinstance(data, dict):
        raise ValueError("JSON must be a dictionary with disease names as keys")
    
    return data


def load_excel_data(file_path: str, disease_name: str) -> Dict[str, List[Dict[str, Any]]]:
    """
    Load data from Excel file
    
    Args:
        file_path: Path to Excel file
        disease_name: Name of the disease (since Excel doesn't have this structure)
        
    Returns:
        Dictionary with disease name as key and list of rows as values
    """
    df = pd.read_excel(file_path, engine='openpyxl')
    
    # Convert DataFrame to list of dictionaries
    rows = df.to_dict('records')
    
    # Clean None/NaN values
    cleaned_rows = []
    for row in rows:
        cleaned_row = {k: v for k, v in row.items() if pd.notna(v)}
        cleaned_rows.append(cleaned_row)
    
    return {disease_name: cleaned_rows}


def normalize_key(key: str) -> str:
    """Normalize column names"""
    return key.strip().lower().replace(" ", "_")


def process_and_ingest(
    data: Dict[str, List[Dict[str, Any]]],
    batch_size: int = 50,
    rows_per_embedding: int = 10,
    limit_rows: Optional[int] = None,
    namespace: Optional[str] = None
):
    """
    Process data and ingest into Pinecone
    
    Args:
        data: Dictionary with disease names and rows
        batch_size: Number of embeddings to create in one batch
        rows_per_embedding: Number of rows to combine into one embedding
        limit_rows: Optional limit on number of rows to process (for testing)
        namespace: Optional Pinecone namespace (default: epilespy_hospitalizations)
    """
    total_rows = sum(len(rows) for rows in data.values())
    
    # Apply limit if specified
    if limit_rows is not None:
        total_rows = min(total_rows, limit_rows)
        print(f"\n⚠️  Limiting ingestion to {limit_rows} rows (out of {sum(len(rows) for rows in data.values())} total)")
    
    print(f"\nProcessing {total_rows} total rows across {len(data)} disease(s)...")
    print(f"Using {rows_per_embedding} rows per embedding")
    
    for disease, rows in data.items():
        # Apply limit to rows if specified
        if limit_rows is not None:
            rows = rows[:limit_rows]
            limit_rows = max(0, limit_rows - len(rows))  # Update remaining limit
        print(f"\n{'='*60}")
        print(f"Processing disease: {disease}")
        print(f"Total rows: {len(rows)}")
        print(f"{'='*60}\n")
        
        # Normalize disease name for namespace
        final_namespace = "epilespy_outpatients_drug_distribution"
        
        # Process in batches
        all_vectors = []
        
        # Group rows into chunks for embedding
        row_chunks = []
        for i in range(0, len(rows), rows_per_embedding):
            chunk = rows[i:i + rows_per_embedding]
            row_chunks.append(chunk)
        
        print(f"Created {len(row_chunks)} embedding chunks from {len(rows)} rows")
        
        for chunk_idx, chunk_rows in enumerate(tqdm(row_chunks, desc=f"Creating embeddings for {disease}")):
            # Normalize all rows in chunk
            normalized_chunk = []
            for row in chunk_rows:
                normalized_row = {normalize_key(k): v for k, v in row.items()}
                normalized_chunk.append(normalized_row)
            
            # Create combined text for the chunk
            combined_text = embedding_service.create_text_from_batch(normalized_chunk, disease)
            
            # Create embedding for the combined text
            embedding = embedding_service.create_embedding(combined_text)
            
            # Create metadata from the first row (representative)
            representative_metadata = pinecone_service.normalize_metadata(normalized_chunk[0], disease)
            
            # Add batch information to metadata
            representative_metadata["chunk_index"] = chunk_idx

            
            # Create unique ID for the chunk
            chunk_id = f"{final_namespace}_chunk_{chunk_idx}_{hash(combined_text) % 1000000}"
            
            # Create vector
            vector = {
                "id": chunk_id,
                "values": embedding,
                "metadata": {**representative_metadata, "text": combined_text}
            }
            all_vectors.append(vector)
        
        # Upsert all vectors
        print(f"\nUpserting {len(all_vectors)} vectors to Pinecone...")
        pinecone_service.upsert_vectors_batch(all_vectors, namespace=final_namespace)
        print(f"✓ Successfully ingested {len(all_vectors)} embedding chunks for {disease}")
        print(f"  (representing {len(rows)} total rows)")
    
    # Show index stats
    print(f"\n{'='*60}")
    print("Pinecone Index Statistics:")
    print(f"{'='*60}")
    stats = pinecone_service.get_index_stats()
    print(json.dumps(stats, indent=2, default=str))


def main():
    parser = argparse.ArgumentParser(
        description="Ingest disease data into Pinecone vector database"
    )
    parser.add_argument(
        "--file",
        required=True,
        help="Path to data file (JSON or Excel)"
    )
    parser.add_argument(
        "--disease",
        help="Disease name (required for Excel files)"
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=50,
        help="Batch size for embedding creation (default: 50)"
    )
    parser.add_argument(
        "--rows-per-embedding",
        type=int,
        default=10,
        help="Number of rows to combine into one embedding (default: 10)"
    )
    parser.add_argument(
        "--limit",
        type=int,
        help="Limit the number of rows to process (for testing/sampling)"
    )
    parser.add_argument(
        "--namespace",
        type=str,
        help="Pinecone namespace to use (default: epilespy_hospitalizations)"
    )
    
    args = parser.parse_args()
    
    # Validate file exists
    if not os.path.exists(args.file):
        print(f"Error: File not found: {args.file}")
        sys.exit(1)
    
    # Determine file type and load data
    file_ext = Path(args.file).suffix.lower()
    
    try:
        if file_ext == '.json':
            print(f"Loading JSON file: {args.file}")
            data = load_json_data(args.file)
        elif file_ext in ['.xlsx', '.xls']:
            if not args.disease:
                print("Error: --disease argument is required for Excel files")
                sys.exit(1)
            print(f"Loading Excel file: {args.file}")
            data = load_excel_data(args.file, args.disease)
        else:
            print(f"Error: Unsupported file type: {file_ext}")
            print("Supported types: .json, .xlsx, .xls")
            sys.exit(1)
        
        # Process and ingest
        process_and_ingest(
            data, 
            batch_size=args.batch_size, 
            rows_per_embedding=args.rows_per_embedding,
            limit_rows=args.limit,
            namespace=args.namespace
        )
        
        print("\n✓ Ingestion completed successfully!")
        
    except Exception as e:
        print(f"\n✗ Error during ingestion: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
