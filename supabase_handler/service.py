"""
Supabase service for database connections
"""

from supabase import create_client, Client
from core.config import settings
from typing import Optional


class SupabaseService:
    """Service for managing Supabase client"""
    
    _client: Optional[Client] = None
    
    @classmethod
    def get_client(cls) -> Client:
        """Get or create Supabase client singleton"""
        if cls._client is None:
            print("  Creating new Supabase client...")
            if not settings.SUPABASE_URL or not settings.SUPABASE_KEY:
                print("❌ SUPABASE_URL and SUPABASE_KEY must be set in environment variables")
                raise ValueError("SUPABASE_URL and SUPABASE_KEY must be set in environment variables")
            
            print(f"  Supabase URL: {settings.SUPABASE_URL[:50]}...")
            cls._client = create_client(settings.SUPABASE_URL, settings.SUPABASE_KEY)
            print("✅ Supabase client created")
        else:
            print("  Using existing Supabase client")
        
        return cls._client
    
    @classmethod
    def is_available(cls) -> bool:
        """Check if Supabase is configured"""
        return settings.SUPABASE_URL is not None and settings.SUPABASE_KEY is not None

