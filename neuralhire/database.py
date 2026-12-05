"""
NeuralHire — MongoDB Connection via Motor (async).

Defers index creation to AFTER the client successfully responds
so the server starts cleanly even if MongoDB is temporarily unreachable.
The first real request will fail gracefully rather than crashing startup.
"""
from motor.motor_asyncio import AsyncIOMotorClient
from .config import settings

client: AsyncIOMotorClient = None
db = None


async def connect_db():
    """Called during FastAPI lifespan startup."""
    global client, db
    client = AsyncIOMotorClient(
        settings.mongodb_url,
        serverSelectionTimeoutMS=3000,   # fail fast if MongoDB is down
        connectTimeoutMS=3000,
    )
    db = client[settings.db_name]

    # Ping to verify connectivity (non-blocking failure)
    try:
        await client.admin.command("ping")
        print(f"✓ MongoDB connected → {settings.db_name}")
        await _create_indexes()
    except Exception as e:
        print(f"⚠  MongoDB not reachable at startup: {e}")
        print("   Server will start. Connect MongoDB and restart to enable DB operations.")


async def _safe_index(collection, *args, **kwargs):
    try:
        await collection.create_index(*args, **kwargs)
    except Exception as e:
        print(f"  ⚠ index skipped ({kwargs.get('name') or args}): {e}")


async def _create_indexes():
    """Create all required indexes. Called only when DB is reachable."""
    # companies
    await _safe_index(db.companies, "email", unique=True)
    await _safe_index(db.companies, "api_key", unique=True)

    # credentials
    await _safe_index(db.credentials, "company_id")
    await _safe_index(db.credentials, "email", unique=True)

    # interviewees — keep non-blocking; unique form+email enforced in app code too
    await _safe_index(db.interviewees, "api_key")
    await _safe_index(db.interviewees, "company_id")
    await _safe_index(db.interviewees, [("company_id", 1), ("created_at", -1)])
    await _safe_index(db.interviewees, [("company_id", 1), ("email", 1), ("created_at", -1)])
    await _safe_index(
        db.interviewees,
        [("form_id", 1), ("email", 1)],
        name="uniq_form_email",
        unique=True,
        partialFilterExpression={
            "form_id": {"$type": "string"},
            "email": {"$type": "string"},
        },
    )
    await _safe_index(db.interviewees, "interview_token", unique=True, sparse=True)
    await _safe_index(db.interviewees, "email")
    await _safe_index(db.interviewees, "status")
    print("  ✓ Indexes ready")


async def close_db():
    """Called during FastAPI lifespan shutdown."""
    if client:
        client.close()


def get_db():
    """Dependency / direct accessor for the database instance."""
    return db
