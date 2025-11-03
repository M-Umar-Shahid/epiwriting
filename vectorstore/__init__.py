"""
Vectorstore module for embedding and retrieval services
"""

# Singleton instances
_embedding_service = None
_pinecone_service = None

def get_embedding_service():
    """Get singleton instance of EmbeddingService"""
    global _embedding_service
    if _embedding_service is None:
        from .embedding import EmbeddingService
        _embedding_service = EmbeddingService()
    return _embedding_service

def get_pinecone_service():
    """Get singleton instance of PineconeService"""
    global _pinecone_service
    if _pinecone_service is None:
        from .retrieval import PineconeService
        _pinecone_service = PineconeService()
    return _pinecone_service

__all__ = ['get_embedding_service', 'get_pinecone_service']
