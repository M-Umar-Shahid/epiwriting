from typing import List, Dict, Any
import numpy as np
from supabase_handler.service import SupabaseService
from vectorstore.embedding import EmbeddingService


async def execute_semantic_search(
    query_text: str,
    top_k: int = 10,
    return_text: bool = False,
    text_column: str = "text_representation"
) -> List[Dict[str, Any]]:
    """
    Execute semantic search using vector similarity.

    Args:
        query_text: User's query text
        top_k: Number of results to return
        return_text: If True, fetch only the text column for context
        text_column: Column name containing the text to return

    Returns:
        List of records or text contexts from the database
    """
    print("\n" + "-"*80)
    print("🔎 SEMANTIC SEARCH HANDLER - START")
    print("-"*80)
    print(f"  Query: {query_text}")
    print(f"  Top K: {top_k}")
    print(f"  Return text: {return_text}")

    # Generate embedding for the query
    embedding_service = EmbeddingService()
    query_embedding = embedding_service.create_embedding(query_text)
    print(f"✅ Embedding generated. Dimension: {len(query_embedding)}")

    # Supabase client
    client = SupabaseService.get_client()
    print("✅ Supabase client obtained")

    # Decide which columns to fetch
    # When return_text=True, we still need procedure_embedding to calculate similarity
    # We'll filter to just text_column in the final results
    if return_text:
        select_cols = f"{text_column},procedure_embedding"
    else:
        select_cols = "*"

    try:
        # Fetch all records (RPC version is optional)
        BATCH_SIZE = 1000
        all_records_data = []
        offset = 0

        while True:
            batch_query = client.table("crohns_hospitalizations").select(select_cols)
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

    except Exception as e:
        print(f"❌ Error during semantic search: {e}")
        import traceback
        traceback.print_exc()
        return []
