import asyncpg
from typing import Optional

# Global variable to hold the database connection pool
_db_pool: Optional[asyncpg.Pool] = None


async def init_db_pool(database_url: str):
    """
    Initialize a global asyncpg connection pool.
    Should be called once at startup.
    """
    global _db_pool
    if _db_pool is None:
        _db_pool = await asyncpg.create_pool(
            dsn=database_url,
            min_size=1,
            max_size=5,
            command_timeout=60
        )
        print("✅ Database connection pool initialized")
    return _db_pool


async def get_db_pool() -> asyncpg.Pool:
    """
    Returns the initialized pool.
    Throws an error if init_db_pool() hasn't been called yet.
    """
    global _db_pool
    if _db_pool is None:
        raise RuntimeError("Database pool not initialized. Call init_db_pool() first.")
    return _db_pool


async def close_db_pool():
    """Gracefully close the connection pool."""
    global _db_pool
    if _db_pool:
        await _db_pool.close()
        _db_pool = None
        print("🛑 Database pool closed")
