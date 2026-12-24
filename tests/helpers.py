"""Shared test helpers. Author: Aryanmouli Cherupalli"""
import json
import os

from src.handlers import lambda_handler, set_repository
from src.repository import InMemoryRepository


def fresh():
    os.environ.pop("API_KEY", None)
    os.environ.pop("TABLE_NAME", None)
    set_repository(InMemoryRepository())


def call(method, path, body=None, headers=None, query=None, event_extra=None):
    event = {
        "httpMethod": method,
        "path": path,
        "headers": headers or {},
        "queryStringParameters": query or {},
        "body": json.dumps(body) if body is not None else None,
        "isBase64Encoded": False,
    }
    if event_extra:
        event.update(event_extra)
    result = lambda_handler(event)
    parsed = json.loads(result["body"]) if result.get("body") else None
    return result["statusCode"], parsed, result


def create_task(title="Write tests", **extra):
    status, body, _ = call("POST", "/tasks", {"title": title, **extra})
    assert status == 201, body
    return body["data"]
