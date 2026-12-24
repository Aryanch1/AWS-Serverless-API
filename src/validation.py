"""Input validation for task payloads. Author: Aryanmouli Cherupalli"""
import re
from datetime import date

from .errors import ValidationError

STATUSES = ("todo", "in_progress", "done")
PRIORITIES = ("low", "medium", "high")
ALLOWED_FIELDS = {"title", "description", "status", "priority", "tags", "due_date"}
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _check_unknown(payload):
    unknown = sorted(set(payload) - ALLOWED_FIELDS)
    if unknown:
        raise ValidationError("Unknown field(s)", {"fields": unknown})


def _clean_title(value):
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("title is required and must be a non-empty string", {"field": "title"})
    value = value.strip()
    if len(value) > 200:
        raise ValidationError("title must be at most 200 characters", {"field": "title"})
    return value


def _clean_description(value):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValidationError("description must be a string", {"field": "description"})
    if len(value) > 2000:
        raise ValidationError("description must be at most 2000 characters", {"field": "description"})
    return value.strip()


def _clean_choice(value, choices, field):
    if value not in choices:
        raise ValidationError(
            f"{field} must be one of: {', '.join(choices)}",
            {"field": field, "allowed": list(choices)},
        )
    return value


def _clean_tags(value):
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > 10:
        raise ValidationError("tags must be a list of at most 10 strings", {"field": "tags"})
    cleaned = []
    for tag in value:
        if not isinstance(tag, str) or not tag.strip() or len(tag.strip()) > 40:
            raise ValidationError("each tag must be a non-empty string up to 40 characters", {"field": "tags"})
        cleaned.append(tag.strip().lower())
    # De-duplicate while preserving order.
    return list(dict.fromkeys(cleaned))


def _clean_due_date(value):
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not _DATE_RE.match(value):
        raise ValidationError("due_date must use YYYY-MM-DD format", {"field": "due_date"})
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ValidationError("due_date is not a real calendar date", {"field": "due_date"})
    return value


def validate_create(payload):
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object")
    _check_unknown(payload)
    if "title" not in payload:
        raise ValidationError("title is required", {"field": "title"})
    return {
        "title": _clean_title(payload["title"]),
        "description": _clean_description(payload.get("description", "")),
        "status": _clean_choice(payload.get("status", "todo"), STATUSES, "status"),
        "priority": _clean_choice(payload.get("priority", "medium"), PRIORITIES, "priority"),
        "tags": _clean_tags(payload.get("tags", [])),
        "due_date": _clean_due_date(payload.get("due_date")),
    }


def validate_update(payload):
    if not isinstance(payload, dict) or not payload:
        raise ValidationError("Request body must be a non-empty JSON object")
    _check_unknown(payload)
    cleaned = {}
    if "title" in payload:
        cleaned["title"] = _clean_title(payload["title"])
    if "description" in payload:
        cleaned["description"] = _clean_description(payload["description"])
    if "status" in payload:
        cleaned["status"] = _clean_choice(payload["status"], STATUSES, "status")
    if "priority" in payload:
        cleaned["priority"] = _clean_choice(payload["priority"], PRIORITIES, "priority")
    if "tags" in payload:
        cleaned["tags"] = _clean_tags(payload["tags"])
    if "due_date" in payload:
        cleaned["due_date"] = _clean_due_date(payload["due_date"])
    return cleaned


def validate_list_query(query):
    query = query or {}
    status = query.get("status")
    if status is not None:
        _clean_choice(status, STATUSES, "status")
    priority = query.get("priority")
    if priority is not None:
        _clean_choice(priority, PRIORITIES, "priority")
    raw_limit = query.get("limit", "20")
    try:
        limit = int(raw_limit)
    except (TypeError, ValueError):
        raise ValidationError("limit must be an integer", {"field": "limit"})
    if limit < 1 or limit > 100:
        raise ValidationError("limit must be between 1 and 100", {"field": "limit"})
    search = query.get("q", "")
    if search is not None and len(str(search)) > 100:
        raise ValidationError("q must be at most 100 characters", {"field": "q"})
    return {
        "status": status,
        "priority": priority,
        "limit": limit,
        "cursor": query.get("cursor"),
        "q": (search or "").strip().lower(),
    }
