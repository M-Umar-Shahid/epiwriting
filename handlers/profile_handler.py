"""
Profile handler: builds chat profiles per user based on active disease subscriptions.
"""

import chainlit as cl
from services.db_service import get_db_pool


async def chat_profile(current_user: cl.User):
    """Return chat profiles based on the user's active disease subscriptions."""
    # Ensure DB pool is ready (get_db_pool auto-initializes if needed)
    pool = await get_db_pool()
        
    query = """
        SELECT d.id, d.name, d.description, d."systemPrompt"
        FROM "User" u
        JOIN "UserProfile" up ON up.id = u."userProfileId"
        JOIN "Subscription" s ON s."userProfileId" = up.id
        JOIN "Disease" d ON d.id = s."diseaseId"
        WHERE u.identifier = $1
          AND (s.status IS NULL OR s.status NOT IN ('canceled', 'inactive'))
        ORDER BY s."createdAt" DESC NULLS LAST, d.name ASC
    """

    profiles = []
    async with pool.acquire() as conn:
        rows = await conn.fetch(query, current_user.identifier)
        for row in rows:
            name = row["name"]
            description = row.get("description") or ""
            system_prompt = row.get("systemPrompt") or "This is the default system prompt text."
            profiles.append(
                cl.ChatProfile(
                    name=name,
                    markdown_description=f"Access to disease knowledge base: **{name}**.\n{description}",
                    metadata={"system_prompt": system_prompt}
                )
            )

    return profiles if profiles else None


