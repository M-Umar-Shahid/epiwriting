"""
Authentication handler for Epiwriting application
"""

import chainlit as cl
from services.db_service import get_db_pool, init_db_pool
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


async def auth_callback(username: str, password: str):
    """
    Authenticate user credentials
    
    Args:
        username: User identifier
        password: User password
        
    Returns:
        cl.User if authenticated, None otherwise
    """
    pool = await get_db_pool()

    async with pool.acquire() as conn:
        query = """
        SELECT "user".*, "userprofile".role
        FROM "User" AS "user"
        JOIN "UserProfile" AS "userprofile"
        ON "user"."userProfileId" = "userprofile".id
        WHERE "user".identifier = $1
        """
        user = await conn.fetchrow(query, username)
        if not user:
            return None

        if not pwd_context.verify(password, user["password"]):
            return None

        return cl.User(
            identifier=user["identifier"],
            metadata={"role": user["role"]}
        )

