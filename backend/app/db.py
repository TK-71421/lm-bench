"""MongoDB connection.

One AsyncMongoClient is created when the app starts (see the lifespan in main.py) and
shared by every request. The client keeps its own connection pool, so creating one per
request would be slow and wasteful.

Routes get the database through the `get_db` dependency:

    async def handler(db: AsyncDatabase = Depends(get_db)): ...

which also lets tests swap in a different database.
"""

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from . import config

_client: AsyncMongoClient | None = None


async def connect() -> None:
    global _client
    _client = AsyncMongoClient(config.MONGO_URL, serverSelectionTimeoutMS=3000)
    # Fail at startup (not on the first request) if MongoDB isn't running.
    await _client.admin.command("ping")
    # Indexes are created here; create_index does nothing if the index already exists.
    # (models use their slug as _id, which MongoDB always indexes)
    db = _client[config.MONGO_DB]
    await db.results.create_index([("run_id", 1), ("config_index", 1)])  # a run's results, in order (R3)
    await db.results.create_index("model_id")  # dashboard filters by model (R6)
    await db.matches.create_index("voted_at", sparse=True)  # leaderboard replays votes in order (A5)


async def close() -> None:
    if _client is not None:
        await _client.close()


def get_db() -> AsyncDatabase:
    assert _client is not None, "db.connect() was not called"
    return _client[config.MONGO_DB]
