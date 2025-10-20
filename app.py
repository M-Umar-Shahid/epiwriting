import chainlit as cl
from services.db_service import init_db_pool, get_db_pool
from passlib.context import CryptContext
from core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


@cl.password_auth_callback
async def auth_callback(username: str, password: str):
    try:
        pool = await get_db_pool()
    except RuntimeError:
        # Initialize pool if not ready
        await init_db_pool(settings.DATABASE_URL)
        pool = await get_db_pool()

    async with pool.acquire() as conn:
        user = await conn.fetchrow("SELECT * FROM users WHERE email = $1", username)
        if not user:
            return None
        if not pwd_context.verify(password, user["password_hash"]):
            return None

        return cl.User(
            identifier=user["email"],
            metadata={"name": user["name"], "email": user["email"]},
        )


@cl.on_chat_start
async def on_chat_start():
    await cl.Message(content="Welcome to Chainlit!").send()
