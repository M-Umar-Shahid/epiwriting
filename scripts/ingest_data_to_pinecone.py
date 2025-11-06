"""
Data Ingestion Script for Pinecone with Parallel Processing
Processes JSON/CSV/Excel files and creates embeddings for disease data

Usage:
    python scripts/ingest_data_to_pinecone.py --file data/epilepsy.json
    python scripts/ingest_data_to_pinecone.py --file data/epilepsy.xlsx --disease Epilepsia
    python scripts/ingest_data_to_pinecone.py --file data/dengue.csv
    python scripts/ingest_data_to_pinecone.py --file data/epilepsy.json --limit 900
    python scripts/ingest_data_to_pinecone.py --file data/epilepsy.json --max-workers 30
    
Performance:
    - Default: 1 row per embedding with 50 parallel workers
    - Use --max-workers to control parallel threads (default: 50, can go higher for more speed)
    - Higher values = faster processing but more API load
    - For very large datasets (10000+ rows), consider --max-workers 100
"""

import sys
import os
import json
import argparse
import time
import threading
import csv
import re
from pathlib import Path
from typing import List, Dict, Any, Optional
from tqdm import tqdm
import pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed

# Add parent directory to path for imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from vectorstore import get_embedding_service, get_pinecone_service

# Get singleton instances
embedding_service = get_embedding_service()
pinecone_service = get_pinecone_service()


# Rate limiter to prevent overwhelming the API
class RateLimiter:
    """Simple rate limiter using token bucket algorithm"""
    def __init__(self, max_calls_per_minute: int = 8000):
        """
        Initialize rate limiter
        
        Args:
            max_calls_per_minute: Maximum API calls per minute (default: 8000, 20% buffer below 10k)
        """
        self.max_calls_per_minute = max_calls_per_minute
        self.max_calls_per_second = max_calls_per_minute / 60.0  # ~133 calls/second
        self.min_interval = 1.0 / self.max_calls_per_second  # Minimum time between calls
        
        self.last_call_time = 0
        self.lock = threading.Lock()
        
        # Token bucket: allow burst but maintain average rate
        self.tokens = max_calls_per_minute
        self.last_refill = time.time()
        self.refill_rate = max_calls_per_minute / 60.0  # Tokens per second
    
    def wait_if_needed(self):
        """Wait if necessary to respect rate limit"""
        with self.lock:
            now = time.time()
            
            # Refill tokens
            elapsed = now - self.last_refill
            tokens_to_add = elapsed * self.refill_rate
            self.tokens = min(self.max_calls_per_minute, self.tokens + tokens_to_add)
            self.last_refill = now
            
            # Check if we have tokens
            if self.tokens >= 1:
                self.tokens -= 1
                return  # We can proceed
            
            # Need to wait - calculate wait time
            wait_time = (1.0 - self.tokens) / self.refill_rate
            
            # Also ensure minimum interval between calls
            time_since_last = now - self.last_call_time
            if time_since_last < self.min_interval:
                wait_time = max(wait_time, self.min_interval - time_since_last)
            
            self.last_call_time = now + wait_time
            
        if wait_time > 0:
            time.sleep(wait_time)


# Global rate limiter instance
_rate_limiter = None

def get_rate_limiter(max_workers: int) -> RateLimiter:
    """Get or create rate limiter based on worker count"""
    global _rate_limiter
    if _rate_limiter is None:
        # Calculate safe rate: use 80% of limit, divided by worker count
        # This ensures we don't overwhelm even with all workers active
        safe_rate = int(10000 * 0.8)  # 8000 RPM as safe limit
        _rate_limiter = RateLimiter(max_calls_per_minute=safe_rate)
    return _rate_limiter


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


def load_csv_data(file_path: str, disease_name: str = "Dengue") -> Dict[str, List[Dict[str, Any]]]:
    """
    Load data from CSV file with semicolon delimiter
    
    Args:
        file_path: Path to CSV file
        disease_name: Name of the disease (default: "Dengue")
        
    Returns:
        Dictionary with disease name as key and list of rows as values
    """
    print(f"Reading CSV file: {file_path}")
    
    rows = []
    with open(file_path, 'r', encoding='utf-8') as f:
        # Use csv.reader with semicolon delimiter
        reader = csv.DictReader(f, delimiter=';')
        
        for row in reader:
            # Clean the row - remove None values and convert to proper types
            cleaned_row = {}
            for key, value in row.items():
                # Strip whitespace from keys and values
                clean_key = key.strip() if key else key
                clean_value = value.strip() if value and isinstance(value, str) else value
                
                # Skip empty values or convert to empty string
                if clean_value == '' or clean_value is None:
                    cleaned_row[clean_key] = ""
                else:
                    # Try to convert numeric values
                    try:
                        # Check if it's a float (has decimal point)
                        if '.' in str(clean_value):
                            cleaned_row[clean_key] = float(clean_value)
                        else:
                            cleaned_row[clean_key] = int(clean_value)
                    except (ValueError, TypeError):
                        # Keep as string if conversion fails
                        cleaned_row[clean_key] = clean_value
            
            rows.append(cleaned_row)
    
    print(f"Loaded {len(rows)} rows from CSV")
    
    return {disease_name: rows}


def normalize_key(key: str) -> str:
    """Normalize column names"""
    return key.strip().lower().replace(" ", "_")


def generate_namespace_from_filename(file_path: str, disease_name: str) -> str:
    """
    Generate namespace from filename pattern
    Examples:
        "EW ANS Hospitalizations - Dengue.csv" -> "dengue_ans_hospitalizations"
        "EW Outpatients - Dengue.csv" -> "dengue_outpatients"
        "EW Hospitalizations - Dengue.csv" -> "dengue_hospitalizations"
        "EW Out Specialty - Dengue.csv" -> "dengue_out_specialty"
    
    Args:
        file_path: Path to the file
        disease_name: Name of the disease
        
    Returns:
        Generated namespace string
    """
    # Get filename without extension
    filename = Path(file_path).stem
    
    # Remove disease name from filename (case insensitive)
    # Pattern: "EW <Type> - DiseaseName" -> extract <Type>
    pattern = r'EW\s+(.+?)\s*-\s*' + re.escape(disease_name) + r'$'
    match = re.search(pattern, filename, re.IGNORECASE)
    
    if match:
        file_type = match.group(1).strip()
    else:
        # Fallback: try to extract anything before " - DiseaseName"
        pattern = r'(.+?)\s*-\s*' + re.escape(disease_name) + r'$'
        match = re.search(pattern, filename, re.IGNORECASE)
        if match:
            file_type = match.group(1).strip()
            # Remove "EW " prefix if present
            file_type = re.sub(r'^EW\s+', '', file_type, flags=re.IGNORECASE)
        else:
            # Last resort: use filename without disease name
            file_type = filename.replace(disease_name, '').strip(' -')
    
    # Normalize: lowercase, replace spaces with underscores
    file_type_normalized = file_type.lower().replace(' ', '_').replace('-', '_')
    disease_normalized = disease_name.lower().replace(' ', '_').replace('-', '_')
    
    # Build namespace: disease_filetype
    namespace = f"{disease_normalized}_{file_type_normalized}"
    
    # Clean up multiple underscores
    namespace = re.sub(r'_+', '_', namespace).strip('_')
    
    return namespace


def process_single_chunk(
    chunk_idx: int,
    chunk_rows: List[Dict[str, Any]],
    disease: str,
    final_namespace: str,
    embedding_service,
    pinecone_service,
    max_retries: int = 5,
    rate_limiter: Optional[RateLimiter] = None
) -> Dict[str, Any]:
    """
    Process a single chunk of rows to create an embedding vector.
    This function is designed to be run in parallel with rate limit handling.
    
    Args:
        chunk_idx: Index of this chunk
        chunk_rows: List of rows in this chunk
        disease: Disease name
        final_namespace: Pinecone namespace
        embedding_service: Embedding service instance
        pinecone_service: Pinecone service instance
        max_retries: Maximum number of retries for rate limit errors
        
    Returns:
        Vector dictionary ready for Pinecone upsert
    """
    # Normalize all rows in chunk
    normalized_chunk = []
    for row in chunk_rows:
        normalized_row = {normalize_key(k): v for k, v in row.items()}
        normalized_chunk.append(normalized_row)
    
    # Create combined text for the chunk
    combined_text = embedding_service.create_text_from_batch(normalized_chunk, disease)
    
    # Apply rate limiting before API call
    if rate_limiter:
        rate_limiter.wait_if_needed()
    else:
        # Fallback: small delay to prevent all workers hitting API at once
        if chunk_idx % 10 == 0:
            time.sleep(0.05)  # Small delay every 10th chunk
    
    # Create embedding with retry logic for rate limits and timeouts
    embedding = None
    for attempt in range(max_retries):
        try:
            embedding = embedding_service.create_embedding(combined_text)
            break
        except Exception as e:
            error_str = str(e)
            # Check if it's a retryable error (rate limit or timeout)
            is_rate_limit = "429" in error_str or "rate_limit" in error_str.lower() or "rate limit" in error_str.lower()
            is_timeout = "timeout" in error_str.lower() or "timed out" in error_str.lower() or "request timed out" in error_str.lower()
            
            if (is_rate_limit or is_timeout) and attempt < max_retries - 1:
                # Exponential backoff: wait longer each retry
                wait_time = (2 ** attempt) + (attempt * 0.1)  # 1s, 2s, 4s, 8s, 16s
                error_type = "rate limit" if is_rate_limit else "timeout"
                print(f"⚠️  Chunk {chunk_idx}: {error_type} error, retrying in {wait_time:.1f}s (attempt {attempt + 1}/{max_retries})...")
                time.sleep(wait_time)
                continue
            else:
                raise  # Re-raise on final attempt or non-retryable errors
    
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
    
    return vector


def process_and_ingest(
    data: Dict[str, List[Dict[str, Any]]],
    batch_size: int = 400,
    rows_per_embedding: int = 1,
    limit_rows: Optional[int] = None,
    namespace: Optional[str] = None,
    max_workers: int = 60,  # Reduced default: safer for rate limits (60 workers = ~3600 RPM)
    file_path: Optional[str] = None  # For namespace generation
):
    """
    Process data and ingest into Pinecone with parallel processing
    
    Args:
        data: Dictionary with disease names and rows
        batch_size: Number of embeddings to create in one batch
        rows_per_embedding: Number of rows to combine into one embedding (default: 1)
        limit_rows: Optional limit on number of rows to process (for testing)
        namespace: Optional Pinecone namespace (default: epilespy_hospitalizations)
        max_workers: Number of parallel threads for embedding creation (default: 50)
    """
    total_rows = sum(len(rows) for rows in data.values())
    
    # Apply limit if specified
    if limit_rows is not None:
        total_rows = min(total_rows, limit_rows)
        print(f"\n⚠️  Limiting ingestion to {limit_rows} rows (out of {sum(len(rows) for rows in data.values())} total)")
    
    print(f"\nProcessing {total_rows} total rows across {len(data)} disease(s)...")
    print(f"Using 1 row per embedding (1:1 mapping)")
    print(f"Parallel workers: {max_workers} threads")
    
    for disease, rows in data.items():
        # Apply limit to rows if specified
        if limit_rows is not None:
            rows = rows[:limit_rows]
            limit_rows = max(0, limit_rows - len(rows))  # Update remaining limit
        print(f"\n{'='*60}")
        print(f"Processing disease: {disease}")
        print(f"Total rows: {len(rows)}")
        print(f"{'='*60}\n")
        
        # Generate or use provided namespace
        if namespace:
            final_namespace = namespace
        elif file_path:
            # Generate namespace from filename
            final_namespace = generate_namespace_from_filename(file_path, disease)
        else:
            # Fallback: use disease name
            final_namespace = disease.lower().replace(' ', '_').replace('-', '_')
        
        print(f"Final namespace: {final_namespace}")
        
        # Group rows into chunks for embedding
        row_chunks = []
        chunk_data_map = {}  # Map chunk_idx to chunk data for retries
        for i in range(0, len(rows), rows_per_embedding):
            chunk = rows[i:i + rows_per_embedding]
            chunk_idx = i // rows_per_embedding
            row_chunks.append((chunk_idx, chunk))  # (index, chunk)
            chunk_data_map[chunk_idx] = chunk  # Store for retry access
        
        print(f"Created {len(row_chunks)} embedding chunks from {len(rows)} rows")
        print(f"Processing chunks in parallel with {max_workers} workers...\n")
        
        # Initialize rate limiter
        rate_limiter = get_rate_limiter(max_workers)
        print(f"Rate limiting: Max 8000 RPM (~133 req/sec) to stay under 10k limit\n")
        
        # Process chunks in parallel with retry logic for failed chunks
        all_vectors = []
        failed_chunks = []  # Track chunks that failed after all retries
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all tasks
            future_to_chunk = {
                executor.submit(
                    process_single_chunk,
                    chunk_idx,
                    chunk_rows,
                    disease,
                    final_namespace,
                    embedding_service,
                    pinecone_service,
                    max_retries=5,  # Retry up to 5 times for rate limits and timeouts
                    rate_limiter=rate_limiter
                ): chunk_idx
                for chunk_idx, chunk_rows in row_chunks
            }
            
            # Collect results with progress bar
            with tqdm(total=len(row_chunks), desc=f"Creating embeddings for {disease}") as pbar:
                for future in as_completed(future_to_chunk):
                    try:
                        vector = future.result()
                        all_vectors.append(vector)
                        pbar.update(1)
                    except Exception as e:
                        chunk_idx = future_to_chunk[future]
                        chunk_rows = chunk_data_map.get(chunk_idx)  # Get chunk data from map
                        failed_chunks.append((chunk_idx, chunk_rows, str(e)))
                        print(f"\n⚠️  Error processing chunk {chunk_idx} after retries: {str(e)}")
                        pbar.update(1)
        
        # Retry failed chunks one more time (with longer backoff)
        if failed_chunks:
            print(f"\n{'='*60}")
            print(f"Retrying {len(failed_chunks)} failed chunks...")
            print(f"{'='*60}\n")
            
            retry_vectors = []
            for chunk_idx, chunk_rows, error_msg in failed_chunks:
                if chunk_rows is None:
                    print(f"⚠️  Skipping chunk {chunk_idx} - cannot retrieve chunk data")
                    continue  # Skip if we can't get chunk data
                    
                try:
                    # Final retry attempt with longer wait
                    print(f"Retrying chunk {chunk_idx} (previous error: {error_msg[:50]}...)")
                    time.sleep(2)  # Wait a bit before retry
                    
                    vector = process_single_chunk(
                        chunk_idx,
                        chunk_rows,
                        disease,
                        final_namespace,
                        embedding_service,
                        pinecone_service,
                        max_retries=3,  # Fewer retries on second attempt
                        rate_limiter=rate_limiter
                    )
                    retry_vectors.append(vector)
                    print(f"✓ Successfully processed chunk {chunk_idx} on retry")
                except Exception as e:
                    print(f"✗ Chunk {chunk_idx} failed again: {str(e)}")
                    print(f"⚠️  WARNING: Chunk {chunk_idx} will be SKIPPED - all retries exhausted")
            
            # Add successfully retried vectors
            all_vectors.extend(retry_vectors)
            
            if len(retry_vectors) < len(failed_chunks):
                print(f"\n⚠️  {len(failed_chunks) - len(retry_vectors)} chunks could not be recovered and will be skipped")
        
        # Sort vectors by chunk_index to maintain order
        all_vectors.sort(key=lambda v: v["metadata"]["chunk_index"])
        
        # Upsert all vectors in batches with retry logic for 403 errors
        total_batches = (len(all_vectors) - 1) // batch_size + 1
        print(f"\nUpserting {len(all_vectors)} vectors to Pinecone in batches of {batch_size} ({total_batches} batches)...")
        
        failed_batches = []
        for i in range(0, len(all_vectors), batch_size):
            batch = all_vectors[i:i + batch_size]
            batch_num = i // batch_size + 1
            
            # Retry logic for upsert with exponential backoff
            max_upsert_retries = 3
            success = False
            for attempt in range(max_upsert_retries):
                try:
                    pinecone_service.upsert_vectors_batch(batch, namespace=final_namespace)
                    print(f"  ✓ Upserted batch {batch_num}/{total_batches}")
                    success = True
                    break
                except Exception as e:
                    error_str = str(e)
                    is_forbidden = "403" in error_str or "Forbidden" in error_str
                    
                    if is_forbidden and attempt < max_upsert_retries - 1:
                        wait_time = (2 ** attempt) * 2  # 2s, 4s, 8s
                        print(f"  ⚠️  Batch {batch_num}: 403 Forbidden, retrying in {wait_time}s (attempt {attempt + 1}/{max_upsert_retries})...")
                        time.sleep(wait_time)
                        continue
                    else:
                        print(f"  ✗ Batch {batch_num}: Failed after retries - {str(e)[:100]}")
                        failed_batches.append((batch_num, batch, str(e)))
                        break
            
            if not success:
                # Small delay before trying next batch
                time.sleep(1)
        
        if failed_batches:
            print(f"\n⚠️  {len(failed_batches)} batches failed to upsert. Retrying failed batches...")
            for batch_num, batch, error_msg in failed_batches:
                try:
                    time.sleep(5)  # Longer wait before retry
                    pinecone_service.upsert_vectors_batch(batch, namespace=final_namespace)
                    print(f"  ✓ Successfully upserted batch {batch_num} on retry")
                except Exception as e:
                    print(f"  ✗ Batch {batch_num} failed again: {str(e)[:100]}")
                    print(f"    WARNING: Batch {batch_num} will not be in Pinecone")
        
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
        help="Path to data file (JSON, CSV, or Excel)"
    )
    parser.add_argument(
        "--disease",
        help="Disease name (required for Excel files)"
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=500,
        help="Batch size for Pinecone upsert batches (default: 400)"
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
    parser.add_argument(
        "--max-workers",
        type=int,
        default=200,
        help="Number of parallel threads for embedding creation (default: 60, safe for 10k RPM limit. Use lower (30-40) if hitting rate limits.)"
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
        elif file_ext == '.csv':
            # For CSV files, use provided disease name or default to "Dengue"
            disease_name = args.disease if args.disease else "Heart Failure"
            print(f"Loading CSV file: {args.file}")
            data = load_csv_data(args.file, disease_name)
        elif file_ext in ['.xlsx', '.xls']:
            if not args.disease:
                print("Error: --disease argument is required for Excel files")
                sys.exit(1)
            print(f"Loading Excel file: {args.file}")
            data = load_excel_data(args.file, args.disease)
        else:
            print(f"Error: Unsupported file type: {file_ext}")
            print("Supported types: .json, .csv, .xlsx, .xls")
            sys.exit(1)
        
        # Process and ingest
        process_and_ingest(
            data, 
            batch_size=args.batch_size, 
            rows_per_embedding=1,  # Fixed at 1 row per embedding
            limit_rows=args.limit,
            namespace=args.namespace,
            max_workers=args.max_workers,
            file_path=args.file  # Pass file path for namespace generation
        )
        
        print("\n✓ Ingestion completed successfully!")
        
    except Exception as e:
        print(f"\n✗ Error during ingestion: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
