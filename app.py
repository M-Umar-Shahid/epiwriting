import chainlit as cl
from services.db_service import get_db_pool, init_db_pool
from passlib.context import CryptContext
from openai import AsyncOpenAI
from core.config import settings
from vectorstore import get_embedding_service, get_pinecone_service
import json
import os
from typing import List, Dict, Any, Optional

# Disable Pinecone plugin discovery to avoid repeated loading
os.environ["PINECONE_DISABLE_PLUGIN_DISCOVERY"] = "true"

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Initialize OpenAI client
try:
    # Use async client to avoid compatibility issues
    client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
except Exception as e:
    print(f"Warning: Could not initialize OpenAI client: {e}")
    client = None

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
        )

def perform_rag_query(query_text: str, disease: str = "Epilepsia", top_k: int = 10) -> List[Dict[str, Any]]:
    """
    Perform RAG query using Pinecone vector store
    
    Args:
        query_text: User's query text
        disease: Disease name to search in (default: Epilepsia)
        top_k: Number of results to return
        
    Returns:
        List of relevant documents from Pinecone
    """
    try:
        # Get services using lazy initialization
        embedding_service = get_embedding_service()
        pinecone_service = get_pinecone_service()
        
        # Create embedding for query
        query_embedding = embedding_service.create_embedding(query_text)
        
        # Query Pinecone
        namespace = disease.lower().replace(" ", "_")
        results = pinecone_service.query(
            query_embedding=query_embedding,
            namespace=namespace,
            top_k=top_k,
            filter_dict=None,
            include_metadata=True
        )
        
        return results
    except Exception as e:
        print(f"Error in RAG query: {e}")
        return []


def format_context_for_openai(results: List[Dict[str, Any]]) -> str:
    """
    Format Pinecone results as context for OpenAI
    
    Args:
        results: List of results from Pinecone
        
    Returns:
        Formatted context string
    """
    if not results:
        return "No relevant information found in the knowledge base."
    
    context_parts = []
    context_parts.append("Relevant information from the knowledge base:")
    context_parts.append("=" * 50)
    
    for i, result in enumerate(results, 1):
        metadata = result.get('metadata', {})
        text = metadata.get('text', '')
        score = result.get('score', 0)
        
        context_parts.append(f"\n[Source {i}] (Relevance: {score:.3f})")
        context_parts.append("-" * 30)
        context_parts.append(text)
        context_parts.append("")
    
    return "\n".join(context_parts)


@cl.on_chat_start
async def on_chat_start():
    # Initialize message history for the session
    cl.user_session.set("message_history", [])
    await cl.Message(content="👋 Welcome to the Epi Writing Assistant! I can help you with disease data analysis and insights. Ask me anything about the data!").send()


@cl.on_message
async def main(message: cl.Message):
    """
    Main message handler with RAG integration and streaming
    """
    # Get or initialize message history
    message_history = cl.user_session.get("message_history", [])
    
    # Perform RAG query to get relevant context
    rag_results = perform_rag_query(message.content)
    context = format_context_for_openai(rag_results)
    
    # Prepare messages for OpenAI
    system_message = {
        "role": "system",
        "content": f"""You are a helpful medical data analysis assistant. You provide detailed, accurate information based on the provided context.

Context from knowledge base:
{context}

Instructions:
- Analyze the provided data carefully
- Provide insights and analysis in English (unless specifically asked for another language)
- If the context doesn't contain relevant information, say so politely
- Be specific about data points, numbers, and trends
- Use professional medical terminology when appropriate
- Always cite the sources when referencing specific data
- Respond in a clear, professional manner. Please respond in english"""
    }
    
    # Add user message
    user_message = {"role": "user", "content": message.content}
    
    # Prepare full message history
    full_messages = [system_message] + message_history + [user_message]
    
    # Create streaming response
    msg = cl.Message(content="")
    
    try:
        if client is None:
            await cl.Message(content="Error: OpenAI client is not available. Please check your API key configuration.").send()
            return
            
        stream = await client.chat.completions.create(
            model="gpt-4",
            messages=full_messages,
            stream=True,
            temperature=0.7,
            max_tokens=2000
        )
        
        async for part in stream:
            if token := part.choices[0].delta.content or "":
                await msg.stream_token(token)
        
        # Update message history
        message_history.append({"role": "user", "content": message.content})
        message_history.append({"role": "assistant", "content": msg.content})
        cl.user_session.set("message_history", message_history)
        
        await msg.update()
        
    except Exception as e:
        await cl.Message(content=f"Error: {str(e)}").send()