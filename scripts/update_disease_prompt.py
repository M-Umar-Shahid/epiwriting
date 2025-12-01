#!/usr/bin/env python3
"""
Script to update all Disease records with the new system prompt.
"""
import asyncio
import asyncpg
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Add parent directory to path to import utils
sys.path.insert(0, str(Path(__file__).parent.parent))

from utils.prompts import get_base_system_prompt

# Load .env file
load_dotenv()

DB_URL = os.getenv("DATABASE_URL")
if not DB_URL:
    print("ERROR: DATABASE_URL not set in environment.")
    exit(1)


async def update_all_diseases():
    """Update all Disease records with the new system prompt."""
    print("🔗 Connecting to database...")
    conn = await asyncpg.connect(DB_URL)
    
    try:
        # Get the base system prompt from utils.prompts
        base_prompt = get_base_system_prompt()
        
        # Get count of diseases
        count = await conn.fetchval('SELECT COUNT(*) FROM "Disease"')
        print(f"📊 Found {count} disease(s) in database")
        
        if count == 0:
            print("⚠️  No diseases found. Nothing to update.")
            return
        
        # Update all diseases with the static prompt (no placeholders, no variables)
        result = await conn.execute(
            'UPDATE "Disease" SET "systemPrompt" = $1',
            base_prompt
        )
        
        # Parse the result to get number of rows updated
        # Result format: "UPDATE <count>"
        rows_updated = result.split()[-1] if result else "0"
        
        print(f"✅ Successfully updated {rows_updated} disease record(s) with the new system prompt")
        print("🎉 Update completed successfully!")
        
    except Exception as e:
        print(f"❌ Error updating diseases: {e}")
        raise
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(update_all_diseases())

