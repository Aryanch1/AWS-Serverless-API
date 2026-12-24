"""API Gateway response helpers. Author: Aryanmouli Cherupalli"""
import json
import os


def cors_headers():
    origin = os.environ.get("CORS_ALLOW_ORIGIN", "*")
    return {
        "Content-Type": "application/json",
        "Access-Control-Allow-Origin": origin,
        "Access-Control-Allow-Headers": "Content-Type,Authorization,X-Api-Key,X-User-Id,Idempotency-Key",
        "Access-Control-Allow-Methods": "GET,POST,PUT,PATCH,DELETE,OPTIONS",
        "Cache-Control": "no-store",
    }


def response(status_code, body=None, extra_headers=None):
    headers = cors_headers()
    if extra_headers:
        headers.update(extra_headers)
    return {
        "statusCode": status_code,
        "headers": headers,
        "body": "" if body is None else json.dumps(body, separators=(",", ":"), sort_keys=True),
        "isBase64Encoded": False,
    }


def success(status_code, data, meta=None):
    body = {"data": data}
    if meta is not None:
        body["meta"] = meta
    return response(status_code, body)


def error_response(error):
    return response(
        error.status_code,
        {"error": {"code": error.code, "message": error.message, "details": error.details}},
    )
