"""
Semantic search handler using vector similarity
"""

from supabase_handler.service import SupabaseService
from vectorstore.embedding import EmbeddingService
from typing import List, Dict, Any


async def execute_semantic_search(query_text: str, top_k: int = 10) -> List[Dict[str, Any]]:
    """
    Execute semantic search using vector similarity
    
    Args:
        query_text: User's query text
        top_k: Number of results to return
        
    Returns:
        List of records from the database
    """
    print("\n" + "-"*80)
    print("🔎 SEMANTIC SEARCH HANDLER - START")
    print("-"*80)
    print(f"  Query: {query_text}")
    print(f"  Top K: {top_k}")
    
    # Generate embedding for the query
    print("  Generating query embedding...")
    embedding_service = EmbeddingService()
    query_embedding = embedding_service.create_embedding(query_text)
    print(f"✅ Embedding generated. Dimension: {len(query_embedding)}")
    
    # Use Supabase's RPC (Remote Procedure Call) for vector similarity search
    # Supabase supports pgvector's cosine similarity search
    print("  Getting Supabase client...")
    client = SupabaseService.get_client()
    print("✅ Supabase client obtained")
    
    try:
        print("  Attempting RPC call for vector similarity search...")
        # Call RPC function for vector similarity search
        # The RPC function should be created in Supabase with this signature:
        # CREATE OR REPLACE FUNCTION match_crohns_hospitalizations(
        #   query_embedding vector(256),
        #   match_threshold float DEFAULT 0.7,
        #   match_count int DEFAULT 10
        # )
        # RETURNS TABLE (
        #   id bigint,
        #   year int,
        #   month text,
        #   region text,
        #   state text,
        #   main_procedure text,
        #   hospitalizations int,
        #   patients int,
        #   avg_age float,
        #   avg_stay float,
        #   avg_hosp_amount float,
        #   avg_icu_amount float,
        #   deaths float,
        #   readmissions int,
        #   similarity float
        # )
        # AS $$
        # BEGIN
        #   RETURN QUERY
        #   SELECT
        #     ch.*,
        #     1 - (ch.procedure_embedding <=> query_embedding) as similarity
        #   FROM crohns_hospitalizations ch
        #   WHERE ch.procedure_embedding IS NOT NULL
        #   ORDER BY ch.procedure_embedding <=> query_embedding
        #   LIMIT match_count;
        # END;
        # $$ LANGUAGE plpgsql;
        
        response = client.rpc(
            "match_crohns_hospitalizations",
            {
                "query_embedding": query_embedding,
                "match_threshold": 0.7,
                "match_count": top_k
            }
        ).execute()
        
        results = response.data if response.data else []
        print(f"✅ RPC call successful. Retrieved {len(results)} records")
        print("-"*80 + "\n")
        return results
        
    except Exception as e:
        # Fallback: if RPC doesn't exist, try direct query with PostgREST
        # Note: This is a workaround - proper vector search requires RPC or raw SQL
        print(f"⚠️  RPC call failed: {e}")
        print("  RPC function 'match_crohns_hospitalizations' not found in database.")
        print("  Trying alternative approach (Python-based similarity with pagination)...")
        print("  Note: For better performance, create the RPC function in Supabase (see README.md)")
        
        # Alternative: Use Supabase's query builder with pagination
        # This is less efficient but works if RPC isn't set up
        try:
            # Get all records with pagination and filter in Python (not ideal, but works)
            # In production, you should set up the RPC function
            print("  Fetching all records from database (with pagination)...")
            
            # Use pagination to get all records (not just 1000)
            BATCH_SIZE = 1000
            all_records_data = []
            offset = 0
            
            while True:
                # Fetch records in batches (we'll filter for embeddings in Python)
                batch_query = client.table("crohns_hospitalizations").select("*")
                batch_query = batch_query.range(offset, offset + BATCH_SIZE - 1)
                batch_response = batch_query.execute()
                batch_data = batch_response.data if batch_response.data else []
                
                if not batch_data:
                    break
                
                all_records_data.extend(batch_data)
                print(f"    Batch {offset // BATCH_SIZE + 1}: Retrieved {len(batch_data)} records (total so far: {len(all_records_data)})")
                
                if len(batch_data) < BATCH_SIZE:
                    break
                
                offset += BATCH_SIZE
            
            if not all_records_data:
                print("⚠️  No records found in database")
                print("-"*80 + "\n")
                return []
            
            print(f"  Retrieved {len(all_records_data)} total records for similarity calculation")
            
            # Calculate similarity for each record
            print("  Calculating similarity scores...")
            results = []
            try:
                import numpy as np
                has_numpy = True
                print("  Using numpy for similarity calculation")
            except ImportError:
                has_numpy = False
                print("⚠️  Warning: numpy not available, using simple dot product for similarity")
            
            records_with_embeddings = 0
            for record in all_records_data:
                if record.get("procedure_embedding"):
                    record_embedding = record["procedure_embedding"]
                    
                    if has_numpy:
                        # Calculate cosine similarity using numpy
                        similarity = np.dot(query_embedding, record_embedding) / (
                            np.linalg.norm(query_embedding) * np.linalg.norm(record_embedding)
                        )
                    else:
                        # Simple cosine similarity without numpy
                        dot_product = sum(a * b for a, b in zip(query_embedding, record_embedding))
                        norm_query = sum(a * a for a in query_embedding) ** 0.5
                        norm_record = sum(a * a for a in record_embedding) ** 0.5
                        similarity = dot_product / (norm_query * norm_record) if (norm_query * norm_record) > 0 else 0
                    
                    record["similarity"] = float(similarity)
                    results.append(record)
                    records_with_embeddings += 1
            
            print(f"  Calculated similarity for {records_with_embeddings} records with embeddings")
            
            # Sort by similarity and return top_k
            print(f"  Sorting by similarity and selecting top {top_k}...")
            results.sort(key=lambda x: x.get("similarity", 0), reverse=True)
            final_results = results[:top_k]
            print(f"✅ Semantic search complete. Returning {len(final_results)} records")
            print("-"*80 + "\n")
            return final_results
            
        except Exception as e2:
            print(f"❌ Error in semantic search fallback: {e2}")
            import traceback
            traceback.print_exc()
            print("-"*80 + "\n")
            return []

