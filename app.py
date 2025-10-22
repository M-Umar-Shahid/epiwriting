import chainlit as cl
from services.db_service import get_db_pool, init_db_pool
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

@cl.password_auth_callback
async def auth_callback(username: str, password: str):
    try:
        pool = await get_db_pool()
    except RuntimeError:
        await init_db_pool()
        pool = await get_db_pool()

    async with pool.acquire() as conn:
        user = await conn.fetchrow('SELECT * FROM "User" WHERE identifier=$1', username)
        if not user:
            return None

        if not pwd_context.verify(password, user["password"]):
            return None

        return cl.User(
            identifier=user["identifier"],
            # metadata={
            #     "id": str(user["id"]),
            #     "name": user["name"],
            #     "email": user["email"]
            # }
        )

@cl.on_chat_start
async def on_chat_start():
    await cl.Message(content="👋 Welcome back! Your chat is stored in PostgreSQL.").send()
