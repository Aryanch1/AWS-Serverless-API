"""Run the API locally with only the Python standard library.

Author: Aryanmouli Cherupalli

Usage:  python3 local_server.py [port]     (default 8000)
Then:   curl localhost:8000/health
        curl -X POST localhost:8000/tasks -H 'Content-Type: application/json' \
             -d '{"title": "Ship it", "priority": "high"}'
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from src.handlers import lambda_handler


class Handler(BaseHTTPRequestHandler):
    def _dispatch(self, method):
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode("utf-8") if length else ""
        event = {
            "httpMethod": method,
            "path": parsed.path,
            "headers": dict(self.headers.items()),
            "queryStringParameters": {
                k: v[0] for k, v in parse_qs(parsed.query).items()
            },
            "body": body or None,
            "isBase64Encoded": False,
        }
        result = lambda_handler(event)
        payload = (result.get("body") or "").encode()
        self.send_response(result["statusCode"])
        for key, value in (result.get("headers") or {}).items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if payload:
            self.wfile.write(payload)

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PUT(self):
        self._dispatch("PUT")

    def do_PATCH(self):
        self._dispatch("PATCH")

    def do_DELETE(self):
        self._dispatch("DELETE")

    def do_OPTIONS(self):
        self._dispatch("OPTIONS")

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("PORT", "8000"))
    print(f"aws-serverless-api listening on http://127.0.0.1:{port}")
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
