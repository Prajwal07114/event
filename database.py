"""
Database connection management using Motor (async MongoDB driver).
"""

import os
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

load_dotenv()

MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")
DB_NAME   = os.getenv("DB_NAME", "event_trust_db")

# Global client and db references
client: AsyncIOMotorClient = None
db = None


async def connect_db():
    """Initialize the MongoDB connection on app startup."""
    global client, db
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]
    # Create indexes for performance
    await _create_indexes()
    print(f"✅  Connected to MongoDB → {DB_NAME}")


async def close_db():
    """Close the MongoDB connection on app shutdown."""
    global client
    if client:
        client.close()
        print("🔌  MongoDB connection closed.")


async def _create_indexes():
    """Create indexes to support fast queries."""
    await db.users.create_index("email", unique=True)
    await db.events.create_index("organizer_id")
    await db.events.create_index("status")
    await db.bookings.create_index("user_id")
    await db.bookings.create_index("event_id")
    await db.reports.create_index("event_id")


def get_db():
    """Return the active database instance."""
    return db
