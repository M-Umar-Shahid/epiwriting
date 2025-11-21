from typing import List, Dict, Any
import numpy as np
from supabase_handler.service import SupabaseService
from vectorstore.embedding import EmbeddingService


async def execute_semantic_search(
    query_text: str,
    top_k: int = 10,
    return_text: bool = False,
    text_column: str = "text_representation",
    selected_tables: List[str] = None,
    available_tables: List[Dict[str, Any]] = None
) -> List[Dict[str, Any]]:
    """
    Execute semantic search using vector similarity via PostgreSQL vector operations.
    
    Supports querying multiple tables and combines results, similar to RAG namespace querying.
    Uses RPC function to perform vector similarity search at the database level,
    which is much more efficient than fetching all records and computing similarity in Python.

    Args:
        query_text: User's query text
        top_k: Number of results to return per table (for general queries) or total (for specific queries)
        return_text: If True, fetch only the text column for context
        text_column: Column name containing the text to return
        selected_tables: List of table names to query (e.g., ["crohns_hospitalizations"])
        available_tables: List of table info dicts with schema information

    Returns:
        List of records or text contexts from the database, sorted by similarity
    """
    print("\n" + "-"*80)
    print("🔎 SEMANTIC SEARCH HANDLER - START")
    print("-"*80)
    print(f"  Query: {query_text}")
    print(f"  Top K: {top_k}")
    print(f"  Return text: {return_text}")
    
    # Default to single table if not provided (backward compatibility)
    if selected_tables is None or not selected_tables:
        selected_tables = ["crohns_hospitalizations"]
    
    print(f"  Selected tables: {selected_tables}")

    # Generate embedding for the query
    embedding_service = EmbeddingService()
    query_embedding = embedding_service.create_embedding(query_text)
    print(f"✅ Embedding generated. Dimension: {len(query_embedding)}")

    # Supabase client
    client = SupabaseService.get_client()
    print("✅ Supabase client obtained")

    try:
        # Query multiple tables and combine results (similar to RAG namespace querying)
        all_results = []
        
        for table_name in selected_tables:
            print(f"\n🔍 Querying table: {table_name}")
            
            try:
                # Map table name to RPC function name
                rpc_function_name = _get_rpc_function_name(table_name)
                print(f"  Using RPC function: {rpc_function_name}")
                
                # Call RPC function for vector similarity search
                # Get top_k from each table (for general queries, we want top_k from each)
                rpc_response = client.rpc(
                    rpc_function_name,
                    {
                        "query_embedding": query_embedding,
                        "match_count": top_k  # Get top_k from each table
                    }
                ).execute()
                
                table_results = rpc_response.data if rpc_response.data else []
                
                if table_results:
                    # Add table name to each result for tracking
                    for result in table_results:
                        result["_table_name"] = table_name
                    
                    all_results.extend(table_results)
                    print(f"  ✅ {table_name}: {len(table_results)} results")
                    
                    # Log similarity scores for this table
                    if table_results:
                        top_similarity = table_results[0].get("similarity", 0)
                        bottom_similarity = table_results[-1].get("similarity", 0)
                        print(f"  📊 Similarity - Top: {top_similarity:.4f}, Bottom: {bottom_similarity:.4f}")
                else:
                    print(f"  ⚠️  {table_name}: No results from RPC function")
                    
            except Exception as rpc_error:
                # RPC function might not exist for this table, try fallback
                print(f"  ⚠️  RPC function failed for {table_name}: {rpc_error}")
                print(f"  📦 Trying fallback Python-based search for {table_name}...")
                
                try:
                    fallback_results = await _fallback_python_similarity_search(
                        client, query_embedding, top_k, return_text, text_column, table_name
                    )
                    if fallback_results:
                        # Add table name to each result
                        for result in fallback_results:
                            result["_table_name"] = table_name
                        all_results.extend(fallback_results)
                        print(f"  ✅ {table_name} (fallback): {len(fallback_results)} results")
                except Exception as fallback_error:
                    print(f"  ❌ Fallback also failed for {table_name}: {fallback_error}")
        
        if not all_results:
            print("⚠️ No results from any table")
            print("-"*80 + "\n")
            return []
        
        # Sort all results by similarity (highest first) and return top_k overall
        all_results.sort(key=lambda x: x.get("similarity", 0), reverse=True)
        final_results = all_results[:top_k]
        
        print(f"\n✅ Combined results from {len(selected_tables)} table(s):")
        print(f"   Total results: {len(all_results)}")
        print(f"   Returning top {len(final_results)} results")
        
        # Log overall similarity scores
        if final_results:
            top_similarity = final_results[0].get("similarity", 0)
            bottom_similarity = final_results[-1].get("similarity", 0)
            print(f"📊 Overall similarity scores - Top: {top_similarity:.4f}, Bottom: {bottom_similarity:.4f}")
        
        # If return_text=True, reduce results to just text context
        if return_text:
            final_results = [
                {"text": r.get(text_column, ""), "similarity": r.get("similarity", 0), "_table_name": r.get("_table_name", "")} 
                for r in final_results
            ]
            # Filter out empty text
            final_results = [r for r in final_results if r.get("text", "").strip()]
        
        print(f"✅ Semantic search complete. Returning {len(final_results)} records")
        print("-"*80 + "\n")
        return final_results

    except Exception as e:
        print(f"❌ Error during semantic search: {e}")
        import traceback
        traceback.print_exc()
        return []


def _get_rpc_function_name(table_name: str) -> str:
    """
    Map table name to corresponding RPC function name.
    
    Args:
        table_name: Table name (e.g., "crohns_hospitalizations")
        
    Returns:
        RPC function name (e.g., "match_crohns_hospitalizations")
    """
    # Convert table name to RPC function name
    # e.g., "crohns_hospitalizations" -> "match_crohns_hospitalizations"
    return f"match_{table_name}"


async def _fallback_python_similarity_search(
    client,
    query_embedding: List[float],
    top_k: int,
    return_text: bool,
    text_column: str,
    table_name: str = "crohns_hospitalizations"
) -> List[Dict[str, Any]]:
    """
    Fallback method: Fetch all records and compute similarity in Python.
    Uses parallel batch fetching for better performance.
    This is slower but works if RPC function is not available.
    
    Args:
        client: Supabase client
        query_embedding: Query embedding vector
        top_k: Number of results to return
        return_text: If True, return only text column
        text_column: Column name for text
        table_name: Table name to query
    """
    import concurrent.futures
    
    # Decide which columns to fetch
    if return_text:
        select_cols = f"{text_column},procedure_embedding"
    else:
        select_cols = "*"

    # First, get total count to determine how many batches we need
    BATCH_SIZE = 1000
    PARALLEL_BATCHES = 50  # Number of parallel batch calls
    
    try:
        # Get total count (with a limit check to avoid fetching everything)
        count_query = client.table(table_name).select("id", count="exact").limit(1)
        count_response = count_query.execute()
        total_count = count_response.count if hasattr(count_response, 'count') else None
        
        # If we can't get count, estimate based on first batch
        if total_count is None:
            first_batch = client.table(table_name).select(select_cols).limit(BATCH_SIZE).execute()
            if not first_batch.data or len(first_batch.data) < BATCH_SIZE:
                # Small table, just use sequential
                all_records_data = first_batch.data if first_batch.data else []
            else:
                # Large table, use parallel fetching
                total_count = 10000  # Estimate, will fetch in parallel batches
        else:
            # Cap at reasonable limit for fallback (don't fetch millions)
            total_count = min(total_count, 50000)  # Max 50k records for fallback
    except Exception as e:
        print(f"⚠️  Could not get count, using sequential fetching: {e}")
        total_count = None
    
    all_records_data = []
    
    if total_count and total_count > BATCH_SIZE:
        # Use parallel batch fetching for large tables
        print(f"📦 Fetching {total_count} records in parallel batches (10 at a time)...")
        
        def fetch_batch(offset: int) -> List[Dict[str, Any]]:
            """Fetch a single batch"""
            try:
                batch_query = client.table(table_name).select(select_cols)
                batch_query = batch_query.range(offset, offset + BATCH_SIZE - 1)
                batch_response = batch_query.execute()
                return batch_response.data if batch_response.data else []
            except Exception as e:
                print(f"⚠️  Error fetching batch at offset {offset}: {e}")
                return []
        
        # Calculate number of batches needed
        num_batches = (total_count + BATCH_SIZE - 1) // BATCH_SIZE
        
        # Fetch batches in parallel (10 at a time)
        with concurrent.futures.ThreadPoolExecutor(max_workers=PARALLEL_BATCHES) as executor:
            # Submit all batch fetch tasks
            future_to_offset = {
                executor.submit(fetch_batch, offset): offset
                for offset in range(0, total_count, BATCH_SIZE)
            }
            
            # Collect results as they complete
            for future in concurrent.futures.as_completed(future_to_offset):
                offset = future_to_offset[future]
                try:
                    batch_data = future.result()
                    if batch_data:
                        all_records_data.extend(batch_data)
                        print(f"  ✅ Fetched batch at offset {offset}: {len(batch_data)} records")
                except Exception as e:
                    print(f"  ⚠️  Error in batch at offset {offset}: {e}")
    else:
        # Sequential fetching for small tables or when count is unknown
        print(f"📦 Fetching records sequentially...")
        offset = 0
        while True:
            batch_query = client.table(table_name).select(select_cols)
            batch_query = batch_query.range(offset, offset + BATCH_SIZE - 1)
            batch_response = batch_query.execute()
            batch_data = batch_response.data if batch_response.data else []

            if not batch_data:
                break

            all_records_data.extend(batch_data)
            if len(batch_data) < BATCH_SIZE:
                break
            offset += BATCH_SIZE

    if not all_records_data:
        print("⚠️ No records found in database")
        return []

    # Compute similarity for records with embeddings
    results = []
    records_with_embeddings = 0

    for record in all_records_data:
        if "procedure_embedding" in record and record["procedure_embedding"]:
            raw_emb = record["procedure_embedding"]
            if isinstance(raw_emb, str):
                record_embedding = np.array([float(x) for x in raw_emb.strip("[]").split(",")], dtype=float)
            else:
                record_embedding = np.array(raw_emb, dtype=float)

            similarity = np.dot(query_embedding, record_embedding) / (
                np.linalg.norm(query_embedding) * np.linalg.norm(record_embedding)
            )
            record["similarity"] = float(similarity)
            results.append(record)
            records_with_embeddings += 1

    print(f"✅ Calculated similarity for {records_with_embeddings} records")
    
    if records_with_embeddings == 0:
        print("⚠️  WARNING: No records with embeddings found! Cannot compute similarity.")
        print("   This might mean embeddings haven't been generated for the records yet.")
        return []

    # Sort by similarity and pick top_k
    results.sort(key=lambda x: x.get("similarity", 0), reverse=True)
    final_results = results[:top_k]
    
    # Log similarity scores for debugging
    if final_results:
        top_similarity = final_results[0].get("similarity", 0)
        bottom_similarity = final_results[-1].get("similarity", 0)
        print(f"📊 Similarity scores - Top: {top_similarity:.4f}, Bottom: {bottom_similarity:.4f}")

    # If return_text=True, reduce results to just text context
    if return_text:
        final_results = [{"text": r.get(text_column, ""), "similarity": r.get("similarity", 0)} for r in final_results]
        # Filter out empty text
        final_results = [r for r in final_results if r.get("text", "").strip()]

    print(f"✅ Semantic search complete. Returning {len(final_results)} records")
    print("-"*80 + "\n")
    return final_results
