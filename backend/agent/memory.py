"""Only conversation data lives here. All commerce reads and writes use MCP."""

from datetime import UTC, datetime
from uuid import uuid4

from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase


class ConversationStore:
    def __init__(self, db: AsyncDatabase, verified_user_id: str):
        self.turns = db.genie_turns
        self.owner = ObjectId(verified_user_id)
        self.chat_id = uuid4().hex
        self.last_turn: str | None = None

    async def open(self, chat_id: str | None = None) -> list[dict]:
        await self.turns.create_index([("owner", 1), ("chat_id", 1), ("_id", -1)])
        await self.turns.create_index([("owner", 1), ("_id", -1)])
        query = {"owner": self.owner}
        if chat_id:
            query["chat_id"] = chat_id
        latest = await self.turns.find_one(query, sort=[("_id", -1)])
        if not latest:
            if chat_id:
                raise LookupError("Conversation not found.")
            return []
        self.chat_id = latest["chat_id"]
        return await self.history(6)

    def new(self) -> None:
        self.chat_id = uuid4().hex

    def scope(self) -> dict:
        return {"owner": self.owner, "chat_id": self.chat_id}

    async def history(self, limit: int = 50) -> list[dict]:
        rows = (
            await self.turns.find(self.scope()).sort("_id", -1).limit(limit).to_list()
        )
        return list(reversed(rows))

    async def recent(self) -> list[dict]:
        cursor = await self.turns.aggregate(
            [
                {"$match": {"owner": self.owner}},
                {"$sort": {"_id": -1}},
                {
                    "$group": {
                        "_id": "$chat_id",
                        "at": {"$first": "$at"},
                        "text": {"$first": "$user"},
                    }
                },
                {"$sort": {"at": -1}},
                {"$limit": 10},
            ]
        )
        return await cursor.to_list()

    async def save(
        self, user: str, reply: str, context: dict, tools: list[str]
    ) -> None:
        result = await self.turns.insert_one(
            {
                **self.scope(),
                "at": datetime.now(UTC),
                "user": user,
                "reply": reply,
                "context": context,
                "tools": tools,
            }
        )
        self.last_turn = str(result.inserted_id)

    async def clear(self) -> None:
        await self.turns.delete_many(self.scope())
        self.new()
