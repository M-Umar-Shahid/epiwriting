import chainlit as cl
from handlers.auth_handler import auth_callback as auth_handler
from handlers.chat_handler import handle_message
from utils.constants import DISCLAIMER, WELCOME_MESSAGE
import os

# Disable Pinecone plugin discovery to avoid repeated loading
# os.environ["PINECONE_DISABLE_PLUGIN_DISCOVERY"] = "true"


@cl.password_auth_callback
async def auth_callback(username: str, password: str):
    """Authentication callback"""
    return await auth_handler(username, password)


@cl.on_chat_start
async def on_chat_start():
    """On chat start callback"""
    await cl.Message(content=f"{DISCLAIMER}\n\n{WELCOME_MESSAGE}").send()


@cl.on_message
async def main(message: cl.Message):
    """Main message handler"""
    await handle_message(message)