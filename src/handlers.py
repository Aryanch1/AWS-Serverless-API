"""Lambda handlers: API Gateway (REST v1 and HTTP v2) -> tasks CRUD.

Author: Aryanmouli Cherupalli

Routes:
  GET    /health
  POST   /tasks
  GET    /tasks            ?status=&priority=&q=&limit=&cursor=
  GET    /tasks/{id}
  PUT    /tasks/{id}
  PATCH  /tasks/{id}
  DELETE /tasks/{id}
  OPTIONS *                (CORS preflight)
"""
import base64
import hashlib
import json
import logging
import os
import uuid
from datetime import datetime, timezone

from .auth import authenticate
from .errors import ApiError, ConflictError, MethodNotAllowedError, NotFoundError, ValidationError
from .pagination import paginate
from .repository import DynamoDBRepository, InMemoryRepository
from .responses import error_response, response, success
from .validation import validate_create, validate_list_query, validate_update

logger = logging.getLogger(__name__)
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

_repository = None


def get_repository():
    """DynamoDB when TABLE_NAME is set (AWS), in-memory otherwise (local)."""
    global _repository
    if _repository is None:
        table_name = os.environ.get("TABLE_NAME", "")
        _repository = DynamoDBRepository(table_name) if table_name else InMemoryRepository()
    return _repository


def set_repository(repository):
    """Test hook: inject a fresh repository."""
    global _repository
    _repository = repository


def _now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_event(event):
    event = event or {}
    context = event.get("requestContext") or {}
    http = context.get("http") or {}
    method = (event.get("httpMethod") or http.get("method") or "GET").upper()
    path = event.get("path") or event.get("rawPath") or "/"
    headers = {str(k).lower(): str(v) for k, v in (event.get("headers") or {}).items()}
    query = dict(event.get("queryStringParameters") or {})
    path_params = dict(event.get("pathParameters") or {})

    raw_body = event.get("body") or ""
    if event.get("isBase64Encoded") and raw_body:
        try:
            raw_body = base64.b64decode(raw_body).decode("utf-8")
        except Exception:
            raise ValidationError("Request body is not valid base64")
    body = None
    if raw_body:
        try:
            body = json.loads(raw_body)
        except (ValueError, TypeError):
            raise ValidationError("Request body must be valid JSON")
    return method, path.rstrip("/") or "/", headers, query, path_params, body


def _public(task):
    return {k: v for k, v in task.items() if k != "user_id"}


def _create_task(repo, user_id, headers, body):
    fields = validate_create(body if body is not None else {})
    idempotency_key = headers.get("idempotency-key", "").strip()
    fingerprint = None
    if idempotency_key:
        if len(idempotency_key) > 128:
            raise ValidationError("Idempotency-Key must be at most 128 characters")
        fingerprint = hashlib.sha256(
            json.dumps(fields, sort_keys=True).encode()
        ).hexdigest()
        existing = repo.get_idempotency(user_id, idempotency_key)
        if existing:
            if existing["fingerprint"] != fingerprint:
                raise ConflictError(
                    "Idempotency-Key was already used with a different payload"
                )
            original = repo.get_task(user_id, existing["task_id"])
            if original:
                return success(200, _public(original), {"idempotent_replay": True})

    now = _now_iso()
    task = {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        **fields,
        "created_at": now,
        "updated_at": now,
        "version": 1,
    }
    repo.create_task(task)
    if idempotency_key:
        repo.put_idempotency(user_id, idempotency_key, fingerprint, task["id"])
    return success(201, _public(task))


def _list_tasks(repo, user_id, query):
    options = validate_list_query(query)
    tasks = repo.list_tasks(user_id)
    if options["status"]:
        tasks = [t for t in tasks if t["status"] == options["status"]]
    if options["priority"]:
        tasks = [t for t in tasks if t["priority"] == options["priority"]]
    if options["q"]:
        q = options["q"]
        tasks = [
            t for t in tasks
            if q in t["title"].lower()
            or q in t.get("description", "").lower()
            or q in t.get("tags", [])
        ]
    page, next_cursor = paginate(tasks, options["limit"], options["cursor"])
    return success(
        200,
        [_public(t) for t in page],
        {"count": len(page), "limit": options["limit"], "next_cursor": next_cursor},
    )


def _get_task(repo, user_id, task_id):
    task = repo.get_task(user_id, task_id)
    if task is None:
        raise NotFoundError("Task not found", {"id": task_id})
    return success(200, _public(task))


def _update_task(repo, user_id, task_id, body):
    changes = validate_update(body if body is not None else {})
    existing = repo.get_task(user_id, task_id)
    if existing is None:
        raise NotFoundError("Task not found", {"id": task_id})
    changes["updated_at"] = _now_iso()
    changes["version"] = int(existing.get("version", 1)) + 1
    updated = repo.update_task(user_id, task_id, changes)
    return success(200, _public(updated))


def _delete_task(repo, user_id, task_id):
    if not repo.delete_task(user_id, task_id):
        raise NotFoundError("Task not found", {"id": task_id})
    return response(204)


def lambda_handler(event, context=None):
    try:
        method, path, headers, query, path_params, body = parse_event(event)

        if method == "OPTIONS":
            return response(204)
        if path == "/health":
            if method != "GET":
                raise MethodNotAllowedError("Use GET for /health")
            return success(200, {"status": "ok", "service": "aws-serverless-api"})

        user_id = authenticate(event, headers)
        repo = get_repository()
        parts = [p for p in path.split("/") if p]

        if parts == ["tasks"]:
            if method == "POST":
                return _create_task(repo, user_id, headers, body)
            if method == "GET":
                return _list_tasks(repo, user_id, query)
            raise MethodNotAllowedError(f"{method} is not allowed on /tasks")

        if len(parts) == 2 and parts[0] == "tasks":
            task_id = path_params.get("id") or parts[1]
            if method == "GET":
                return _get_task(repo, user_id, task_id)
            if method in ("PUT", "PATCH"):
                return _update_task(repo, user_id, task_id, body)
            if method == "DELETE":
                return _delete_task(repo, user_id, task_id)
            raise MethodNotAllowedError(f"{method} is not allowed on /tasks/{{id}}")

        raise NotFoundError("Route not found", {"path": path})
    except ApiError as error:
        return error_response(error)
    except Exception:  # pragma: no cover - defensive guard
        logger.exception("Unhandled error")
        return error_response(ApiError("Internal server error"))
