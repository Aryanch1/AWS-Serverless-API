"""Auth stub: API key and/or JWT authorizer claims.

Author: Aryanmouli Cherupalli

Behaviour:
- If API_KEY is set in the environment, requests must present it in the
  X-Api-Key header (constant-time comparison), unless they carry verified
  JWT claims injected by an API Gateway authorizer.
- If API_KEY is not set (local development / tests), requests are allowed
  and the caller is identified by JWT claims, X-User-Id, or "demo-user".
- In production, front the API with a Cognito / JWT authorizer (see
  template.yaml) so claims are verified by API Gateway before Lambda runs.
"""
import hmac
import os

from .errors import UnauthorizedError


def extract_claims(event):
    context = (event or {}).get("requestContext") or {}
    authorizer = context.get("authorizer") or {}
    # HTTP API (v2) JWT authorizer shape.
    claims = ((authorizer.get("jwt") or {}).get("claims")) or {}
    if claims:
        return claims
    # REST API (v1) Cognito / Lambda authorizer shape.
    claims = authorizer.get("claims") or {}
    if claims:
        return claims
    return {}


def authenticate(event, headers):
    """Return the caller user_id, or raise UnauthorizedError."""
    claims = extract_claims(event)
    subject = claims.get("sub") or claims.get("username")
    if subject:
        return str(subject)

    expected_key = os.environ.get("API_KEY", "")
    if expected_key:
        provided = headers.get("x-api-key", "")
        if not provided or not hmac.compare_digest(provided, expected_key):
            raise UnauthorizedError("A valid X-Api-Key header or JWT is required")

    user_id = headers.get("x-user-id", "").strip()
    if len(user_id) > 128:
        raise UnauthorizedError("X-User-Id is too long")
    return user_id or "demo-user"
