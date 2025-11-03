import chainlit as cl
from handlers.auth_handler import auth_callback as auth_handler
from handlers.chat_handler import handle_message
from handlers.profile_handler import chat_profile as build_chat_profiles
from utils.constants import DISCLAIMER, WELCOME_MESSAGE
import os

@cl.password_auth_callback
async def auth_callback(username: str, password: str):
    """Authentication callback"""
    return await auth_handler(username, password)


@cl.set_chat_profiles
async def chat_profile(current_user: cl.User):
    """Delegate to profile handler to build chat profiles."""
    return await build_chat_profiles(current_user)


@cl.on_chat_start
async def on_chat_start():
    """On chat start callback"""
    await cl.Message(content=f"{DISCLAIMER}\n\n{WELCOME_MESSAGE}").send()


@cl.on_message
async def main(message: cl.Message):
    """Main message handler"""
    await handle_message(message)


@cl.on_chat_resume
async def on_chat_resume(thread):
    pass
