"""Validate the official v1 catalogue before opening a database connection."""

import argparse
import asyncio
import json
from collections import Counter
from pathlib import Path
from typing import Literal
from zipfile import ZipFile

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pymongo import UpdateOne
from pymongo.errors import PyMongoError

from .config import ROOT, DatabaseSettings
from .database import connect, create_indexes

FOLDER = "twiggy_genie_v1"
SOURCE = ROOT / "1797832421911-twiggy_genie_v1" / FOLDER
CITIES = {"Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"}


class Record(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)
    name: str = Field(min_length=1)
    rating: float = Field(ge=0, le=5)


class Restaurant(Record):
    id: str = Field(pattern=r"^R[0-9]{3}$")
    city: str
    cuisine: str
    description: str
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    open_hours: str
    is_open: bool
    price_band: int = Field(ge=1, le=4)


class Dish(Record):
    id: str = Field(pattern=r"^D[0-9]{4}$")
    restaurant_id: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[
        Literal["peanut", "tree_nut", "dairy", "gluten", "egg", "soy", "shellfish"]
    ]
    price: int = Field(gt=0)
    prep_minutes: int = Field(gt=0)


def read_json(source: Path, filename: str):
    if source.is_dir():
        return json.loads((source / filename).read_bytes())
    # Read only two known entries into memory. Never extract arbitrary paths.
    with ZipFile(source) as archive:
        entry = archive.getinfo(f"{FOLDER}/{filename}")
        if entry.file_size > 10_000_000:
            raise ValueError("Unexpectedly large catalogue file")
        return json.loads(archive.read(entry))


def records(source, filename, schema, expected):
    rows = read_json(source, filename)
    if not isinstance(rows, list) or len(rows) != expected:
        raise ValueError(f"Expected {expected} records in {filename}")
    result = {}
    for row in rows:
        item = schema.model_validate(row)
        if item.id in result:
            raise ValueError(f"Duplicate ID {item.id}")
        result[item.id] = item.model_dump()
    return result


def load_catalogue(source: Path):
    restaurants = records(source, "restaurants.json", Restaurant, 120)
    dishes = records(source, "dishes.json", Dish, 3000)
    if {r["city"] for r in restaurants.values()} != CITIES:
        raise ValueError("Unexpected set of cities")
    counts = Counter(d["restaurant_id"] for d in dishes.values())
    if counts != {key: 25 for key in restaurants}:
        raise ValueError("Each restaurant must have 25 dishes with valid references")
    for r in restaurants.values():
        r["location"] = {"type": "Point", "coordinates": [r["lng"], r["lat"]]}
    return restaurants, dishes


async def seed(source: Path, check_only: bool):
    restaurants, dishes = load_catalogue(source)
    print("Source verified: 120 restaurants, 3000 dishes, 6 cities, 25 dishes each")
    print("Invalid relationships: 0 | Duplicate original IDs: 0")
    if check_only:
        return
    async with connect(DatabaseSettings()) as db:
        print("Connected to", db.name)
        groups = [(db.restaurants, restaurants), (db.dishes, dishes)]
        # Refuse to merge unrelated records into the official catalogue.
        for collection, rows in groups:
            if await collection.find_one({"id": {"$nin": list(rows)}}, {"_id": 1}):
                raise ValueError(
                    f"Unexpected IDs in {collection.name}. Import stopped."
                )
        await create_indexes(db)
        for collection, rows in groups:
            writes = [
                UpdateOne({"id": key}, {"$set": row}, upsert=True)
                for key, row in rows.items()
            ]
            result = await collection.bulk_write(writes, ordered=False)
            print(
                collection.name,
                "inserted",
                result.upserted_count,
                "updated",
                result.modified_count,
            )
            stored = await collection.find({}, {"_id": 0}).to_list()
            if len(stored) != len(rows) or any(
                row != rows.get(row["id"]) for row in stored
            ):
                raise ValueError(f"Read-back mismatch in {collection.name}")
            print(collection.name, "verified", len(stored))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    try:
        asyncio.run(seed(args.source, args.check_only))
    except ValidationError as exc:
        for error in exc.errors(include_input=False):
            print(error["loc"], error["type"])
        raise SystemExit("Validation failed")
    except PyMongoError as exc:
        # Never print connection details or failed bulk write payloads.
        raise SystemExit(
            f"MongoDB error: {type(exc).__name__}, code {getattr(exc, 'code', None)}"
        )
