"""Opaque cursor pagination. Author: Aryanmouli Cherupalli"""
import base64
import json

from .errors import ValidationError


def encode_cursor(task):
    raw = json.dumps({"created_at": task["created_at"], "id": task["id"]}).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor):
    if not cursor:
        return None
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode()))
        return (str(data["created_at"]), str(data["id"]))
    except Exception:
        raise ValidationError("cursor is invalid", {"field": "cursor"})


def paginate(tasks, limit, cursor):
    """tasks must be sorted by (created_at, id). Returns (page, next_cursor)."""
    after = decode_cursor(cursor)
    remaining = [t for t in tasks if after is None or (t["created_at"], t["id"]) > after]
    page = remaining[:limit]
    next_cursor = encode_cursor(page[-1]) if len(remaining) > limit and page else None
    return page, next_cursor
