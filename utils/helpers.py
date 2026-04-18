"""
Shared helper utilities used across the application.
"""

from bson import ObjectId
from datetime import datetime, timezone


def to_str_id(doc: dict) -> dict:
    """
    Convert MongoDB ObjectId fields to strings for JSON serialization.
    Handles _id → id renaming and nested ObjectId fields.
    """
    if doc is None:
        return None
    doc = dict(doc)
    if "_id" in doc:
        doc["id"] = str(doc.pop("_id"))
    # Convert any remaining ObjectId values
    for key, val in doc.items():
        if isinstance(val, ObjectId):
            doc[key] = str(val)
    return doc


def now_utc() -> datetime:
    """Return current UTC datetime (timezone-aware)."""
    return datetime.now(timezone.utc)


def object_id(id_str: str) -> ObjectId:
    """
    Safely convert string to ObjectId.
    Raises ValueError if the string is not a valid ObjectId.
    """
    try:
        return ObjectId(id_str)
    except Exception:
        raise ValueError(f"Invalid ID format: {id_str}")
