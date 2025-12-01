from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    APP_NAME: str = "Epi Writing Assistant"
    APP_DESCRIPTION: str = "Backend for Epi Writing App"

    DATABASE_URL: str
    CHAINLIT_AUTH_SECRET: str
    VITE_API_URL: str | None = None
    VITE_CHAINLIT_API_URL: str | None = None

    PINECONE_API_KEY: Optional[str] = None
    PINECONE_ENVIRONMENT: Optional[str] = None
    PINECONE_INDEX_NAME: str = ""
    
    # OpenAI Configuration
    OPENAI_API_KEY: Optional[str] = None
    ANTHROPIC_API_KEY: Optional[str] = None

    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"  # Faster, cheaper, higher rate limits (10k RPM)
    OPENAI_EMBEDDING_DIMENSION: int = 256

    
    # Supabase Configuration
    SUPABASE_URL: Optional[str] = None
    SUPABASE_KEY: Optional[str] = None

    class Config:
        env_file = ".env"


settings = Settings()
