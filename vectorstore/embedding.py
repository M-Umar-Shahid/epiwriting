"""
Embedding Service for OpenAI text-embedding-3-large
Handles text embedding generation for disease data
"""

from typing import List
from openai import OpenAI
from core.config import settings


class EmbeddingService:
    """Service for generating text embeddings using OpenAI"""
    
    def __init__(self):
        """Initialize OpenAI client"""
        if not settings.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY is not set in environment variables")
        
        # Initialize OpenAI client with minimal parameters to avoid compatibility issues
        self.client = OpenAI(api_key=settings.OPENAI_API_KEY)
        self.model = settings.OPENAI_EMBEDDING_MODEL
        self.dimension = settings.OPENAI_EMBEDDING_DIMENSION
    
    def create_embedding(self, text: str) -> List[float]:
        """
        Create embedding for a single text
        
        Args:
            text: Text to embed
            
        Returns:
            List of floats representing the embedding vector
        """
        response = self.client.embeddings.create(
            input=text,
            model=self.model,
            dimensions=self.dimension
        )
        return response.data[0].embedding
    
    def create_embeddings_batch(self, texts: List[str]) -> List[List[float]]:
        """
        Create embeddings for multiple texts in batch
        
        Args:
            texts: List of texts to embed
            
        Returns:
            List of embedding vectors
        """
        if not texts:
            return []
        
        response = self.client.embeddings.create(
            input=texts,
            model=self.model,
            dimensions=self.dimension
        )
        
        # Sort by index to maintain order
        sorted_embeddings = sorted(response.data, key=lambda x: x.index)
        return [item.embedding for item in sorted_embeddings]
    
    @staticmethod
    def create_text_from_row(row: dict, disease: str) -> str:
        """
        Create a comprehensive text representation from a data row
        
        Args:
            row: Dictionary containing row data
            disease: Name of the disease
            
        Returns:
            Formatted text string for embedding
        """
        text_parts = [f"Disease: {disease}"]
        
        # Add all fields dynamically
        for key, value in row.items():
            if value is not None and value != "":
                # Format the key nicely
                formatted_key = key.replace("_", " ").title()
                text_parts.append(f"{formatted_key}: {value}")
        
        return ". ".join(text_parts)
    
    @staticmethod
    def create_text_from_batch(rows: List[dict], disease: str) -> str:
        """
        Create a comprehensive text representation from multiple rows (batch)
        
        Args:
            rows: List of dictionaries containing row data
            disease: Name of the disease
            
        Returns:
            Formatted text string for embedding (combines all rows)
        """
        batch_texts = []
        
        for i, row in enumerate(rows):
            row_text = f"Record {i+1}: "
            row_parts = []
            
            # Add all fields dynamically
            for key, value in row.items():
                if value is not None and value != "":
                    # Format the key nicely
                    formatted_key = key.replace("_", " ").title()
                    row_parts.append(f"{formatted_key}: {value}")
            
            if row_parts:
                row_text += ". ".join(row_parts)
                batch_texts.append(row_text)
        
        # Combine all rows with separators
        combined_text = f"Disease: {disease}. " + " | ".join(batch_texts)
        return combined_text


# Note: Singleton instance is managed in __init__.py to avoid repeated initialization
# Do not create module-level instance here

