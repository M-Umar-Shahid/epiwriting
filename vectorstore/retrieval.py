"""
Pinecone Service for vector storage and retrieval
Handles all Pinecone operations for disease data
"""

from typing import List, Dict, Any, Optional
import os
# Disable Pinecone plugin discovery to avoid repeated loading
os.environ["PINECONE_DISABLE_PLUGIN_DISCOVERY"] = "true"
from pinecone import Pinecone, ServerlessSpec
from core.config import settings


class PineconeService:
    """Service for managing Pinecone vector database operations"""
    
    def __init__(self):
        """Initialize Pinecone client and index"""
        if not settings.PINECONE_API_KEY:
            raise ValueError("PINECONE_API_KEY is not set in environment variables")
        
        self.pc = Pinecone(api_key=settings.PINECONE_API_KEY)
        self.index_name = settings.PINECONE_INDEX_NAME
        self.dimension = settings.OPENAI_EMBEDDING_DIMENSION
        
        # Initialize index
        self._ensure_index_exists()
        self.index = self.pc.Index(self.index_name)
    
    def _ensure_index_exists(self, replace_existing=False):
        """Create index if it doesn't exist"""
        existing_indexes = [index.name for index in self.pc.list_indexes()]
        
        if self.index_name not in existing_indexes:
            print(f"Creating Pinecone index: {self.index_name}")
            
            # Determine spec based on environment
            if settings.PINECONE_ENVIRONMENT:
                spec = ServerlessSpec(
                    cloud="aws",
                    region=settings.PINECONE_ENVIRONMENT
                )
            else:
                # Default to us-east-1
                spec = ServerlessSpec(
                    cloud="aws",
                    region="us-east-1"
                )
            
            self.pc.create_index(
                name=self.index_name,
                dimension=self.dimension,
                metric="cosine",
                spec=spec
            )
            print(f"Index {self.index_name} created successfully")
        elif replace_existing:
            print(f"Replacing existing index: {self.index_name}")
            self.pc.delete_index(self.index_name)
            self._ensure_index_exists(replace_existing=False)
    
    @staticmethod
    def normalize_metadata(row: dict, disease: str) -> Dict[str, Any]:
        """
        Normalize row data to Pinecone-compatible metadata
        
        Args:
            row: Dictionary containing row data
            disease: Name of the disease
            
        Returns:
            Normalized metadata dictionary
        """
        metadata = {"disease": disease}
        columns_present = []
        
        for key, value in row.items():
            if value is None:
                continue
            
            # Normalize key name
            normalized_key = key.lower().replace(" ", "_")
            columns_present.append(normalized_key)
            
            # Convert to Pinecone-compatible types (string, number, boolean)
            if isinstance(value, (int, float, bool)):
                # Convert decimal values to int for better filter compatibility
                if isinstance(value, float) and value.is_integer():
                    metadata[normalized_key] = int(value)
                else:
                    metadata[normalized_key] = value
            else:
                metadata[normalized_key] = str(value)
        
        # Add columns list to metadata
        metadata["columns"] = columns_present
        
        return metadata
    
    def upsert_vector(
        self,
        vector_id: str,
        embedding: List[float],
        metadata: Dict[str, Any],
        text: str,
        namespace: str
    ):
        """
        Insert or update a single vector
        
        Args:
            vector_id: Unique identifier for the vector
            embedding: The embedding vector
            metadata: Metadata dictionary
            text: Original text (stored in metadata)
            namespace: Pinecone namespace (typically the disease name)
        """
        # Add text to metadata
        metadata["text"] = text
        
        self.index.upsert(
            vectors=[{
                "id": vector_id,
                "values": embedding,
                "metadata": metadata
            }],
            namespace=namespace
        )
    
    def upsert_vectors_batch(
        self,
        vectors: List[Dict[str, Any]],
        namespace: str,
        batch_size: int = 100
    ):
        """
        Insert or update multiple vectors in batches
        
        Args:
            vectors: List of vector dictionaries with 'id', 'values', and 'metadata'
            namespace: Pinecone namespace
            batch_size: Number of vectors per batch
        """
        for i in range(0, len(vectors), batch_size):
            batch = vectors[i:i + batch_size]
            self.index.upsert(vectors=batch, namespace=namespace)
    
    def query(
        self,
        query_embedding: List[float],
        namespace: str,
        top_k: int = 10,
        filter_dict: Optional[Dict[str, Any]] = None,
        include_metadata: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Query vectors by similarity
        
        Args:
            query_embedding: Query vector
            namespace: Pinecone namespace to search
            top_k: Number of results to return
            filter_dict: Metadata filters (e.g., {"year": 2018, "state": "AL"})
            include_metadata: Whether to include metadata in results
            
        Returns:
            List of matching results with scores and metadata
        """
        results = self.index.query(
            vector=query_embedding,
            namespace=namespace,
            top_k=top_k,
            filter=filter_dict,
            include_metadata=include_metadata
        )
        
        return [
            {
                "id": match.id,
                "score": match.score,
                "metadata": match.metadata if include_metadata else {}
            }
            for match in results.matches
        ]
    
    def query_multiple_namespaces(
        self,
        query_embedding: List[float],
        namespaces: List[str],
        top_k: int = 10,
        filter_dict: Optional[Dict[str, Any]] = None,
        include_metadata: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Query vectors across multiple namespaces in parallel for faster performance
        
        Args:
            query_embedding: Query vector
            namespaces: List of namespaces to search
            top_k: Total number of results to return (queries top_k from each namespace, then returns top_k best overall)
            filter_dict: Metadata filters
            include_metadata: Whether to include metadata in results
            
        Returns:
            Combined and sorted results from all namespaces (limited to top_k total)
        """
        import concurrent.futures
        
        def query_single_namespace(ns: str) -> List[Dict[str, Any]]:
            """Query a single namespace"""
            return self.query(
                query_embedding=query_embedding,
                namespace=ns,
                top_k=top_k,
                filter_dict=filter_dict,
                include_metadata=include_metadata
            )
        
        # Query all namespaces in parallel using ThreadPoolExecutor
        all_results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(namespaces)) as executor:
            # Submit all namespace queries in parallel
            future_to_namespace = {
                executor.submit(query_single_namespace, ns): ns 
                for ns in namespaces
            }
            
            # Collect results as they complete
            for future in concurrent.futures.as_completed(future_to_namespace):
                ns = future_to_namespace[future]
                try:
                    results = future.result()
                    all_results.extend(results)
                except Exception as e:
                    print(f"Error querying namespace {ns}: {e}")
        
        # Sort by score (highest first) and return top_k total
        all_results.sort(key=lambda x: x["score"], reverse=True)
        return all_results[:top_k]
    
    @staticmethod
    def convert_range_filter(filters: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert range filter to Pinecone format
        
        Args:
            filters: Dictionary with 'start' and 'end' keys
            
        Returns:
            Pinecone-compatible range filter
        """
        return {
            "$and": [
                {"year": {"$gte": filters["start"]}},
                {"year": {"$lte": filters["end"]}}
            ]
        }
    
    @staticmethod
    def create_date_range_filter(start_year: int, end_year: int) -> Dict[str, Any]:
        """
        Create a date range filter for years
        
        Args:
            start_year: Starting year (inclusive)
            end_year: Ending year (inclusive)
            
        Returns:
            Pinecone-compatible date range filter
        """
        return {
            "$and": [
                {"year": {"$gte": start_year}},
                {"year": {"$lte": end_year}}
            ]
        }
    
    @staticmethod
    def create_numeric_range_filter(field: str, min_val: float, max_val: float) -> Dict[str, Any]:
        """
        Create a numeric range filter
        
        Args:
            field: Field name to filter on
            min_val: Minimum value (inclusive)
            max_val: Maximum value (inclusive)
            
        Returns:
            Pinecone-compatible numeric range filter
        """
        return {
            "$and": [
                {field: {"$gte": min_val}},
                {field: {"$lte": max_val}}
            ]
        }
    
    def delete_namespace(self, namespace: str):
        """
        Delete all vectors in a namespace
        
        Args:
            namespace: Namespace to delete
        """
        self.index.delete(delete_all=True, namespace=namespace)
    
    def get_index_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the index
        
        Returns:
            Dictionary with index statistics
        """
        return self.index.describe_index_stats()
    
    def get_all_namespaces(self) -> List[str]:
        """
        Get all namespaces in the index
        
        Returns:
            List of namespace names
        """
        stats = self.get_index_stats()
        # Extract namespaces from the stats
        if 'namespaces' in stats:
            return list(stats['namespaces'].keys())
        return []


# Note: Singleton instance is managed in __init__.py to avoid repeated initialization
# Do not create module-level instance here

