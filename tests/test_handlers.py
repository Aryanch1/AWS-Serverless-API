"""Handler tests. Author: Aryanmouli Cherupalli"""
import base64
import json
import unittest

from tests.helpers import call, create_task, fresh


class HandlerTests(unittest.TestCase):
    def setUp(self):
        fresh()

    def test_health(self):
        status, body, _ = call("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(body["data"]["status"], "ok")

    def test_health_rejects_post(self):
        status, body, _ = call("POST", "/health", {})
        self.assertEqual(status, 405)

    def test_create_task_defaults(self):
        task = create_task()
        self.assertEqual(task["status"], "todo")
        self.assertEqual(task["priority"], "medium")
        self.assertEqual(task["tags"], [])
        self.assertEqual(task["version"], 1)
        self.assertTrue(task["id"])
        self.assertNotIn("user_id", task)

    def test_create_task_full_fields(self):
        task = create_task("Deploy", description="SAM deploy", status="in_progress",
                           priority="high", tags=["AWS", "aws", "API"], due_date="2026-12-31")
        self.assertEqual(task["tags"], ["aws", "api"])
        self.assertEqual(task["due_date"], "2026-12-31")

    def test_get_task(self):
        task = create_task()
        status, body, _ = call("GET", f"/tasks/{task['id']}")
        self.assertEqual(status, 200)
        self.assertEqual(body["data"]["title"], "Write tests")

    def test_get_missing_task_404(self):
        status, body, _ = call("GET", "/tasks/nope")
        self.assertEqual(status, 404)
        self.assertEqual(body["error"]["code"], "not_found")

    def test_list_empty(self):
        status, body, _ = call("GET", "/tasks")
        self.assertEqual(status, 200)
        self.assertEqual(body["data"], [])
        self.assertIsNone(body["meta"]["next_cursor"])

    def test_list_returns_created(self):
        create_task("One")
        create_task("Two")
        status, body, _ = call("GET", "/tasks")
        self.assertEqual(body["meta"]["count"], 2)

    def test_update_task_patch(self):
        task = create_task()
        status, body, _ = call("PATCH", f"/tasks/{task['id']}", {"status": "done"})
        self.assertEqual(status, 200)
        self.assertEqual(body["data"]["status"], "done")
        self.assertEqual(body["data"]["version"], 2)

    def test_update_task_put(self):
        task = create_task()
        status, body, _ = call("PUT", f"/tasks/{task['id']}", {"title": "Renamed"})
        self.assertEqual(body["data"]["title"], "Renamed")

    def test_update_missing_404(self):
        status, _, _ = call("PATCH", "/tasks/missing", {"status": "done"})
        self.assertEqual(status, 404)

    def test_delete_task(self):
        task = create_task()
        status, body, _ = call("DELETE", f"/tasks/{task['id']}")
        self.assertEqual(status, 204)
        self.assertIsNone(body)
        status, _, _ = call("GET", f"/tasks/{task['id']}")
        self.assertEqual(status, 404)

    def test_delete_missing_404(self):
        status, _, _ = call("DELETE", "/tasks/missing")
        self.assertEqual(status, 404)

    def test_unknown_route_404(self):
        status, body, _ = call("GET", "/nope")
        self.assertEqual(status, 404)

    def test_method_not_allowed_on_collection(self):
        status, body, _ = call("DELETE", "/tasks")
        self.assertEqual(status, 405)
        self.assertEqual(body["error"]["code"], "method_not_allowed")

    def test_options_cors_preflight(self):
        status, _, result = call("OPTIONS", "/tasks")
        self.assertEqual(status, 204)
        self.assertEqual(result["headers"]["Access-Control-Allow-Origin"], "*")
        self.assertIn("POST", result["headers"]["Access-Control-Allow-Methods"])

    def test_cors_headers_on_success(self):
        _, _, result = call("GET", "/health")
        self.assertEqual(result["headers"]["Content-Type"], "application/json")

    def test_invalid_json_body_400(self):
        status, body, _ = call("POST", "/tasks", event_extra={"body": "{not json"})
        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["code"], "validation_error")

    def test_base64_body(self):
        encoded = base64.b64encode(json.dumps({"title": "Encoded"}).encode()).decode()
        status, body, _ = call("POST", "/tasks",
                               event_extra={"body": encoded, "isBase64Encoded": True})
        self.assertEqual(status, 201)
        self.assertEqual(body["data"]["title"], "Encoded")

    def test_http_api_v2_event_shape(self):
        event = {
            "rawPath": "/tasks",
            "requestContext": {"http": {"method": "POST"}},
            "headers": {},
            "queryStringParameters": {},
            "body": json.dumps({"title": "V2 task"}),
            "isBase64Encoded": False,
        }
        from src.handlers import lambda_handler
        result = lambda_handler(event)
        self.assertEqual(result["statusCode"], 201)

    def test_user_isolation(self):
        status, body, _ = call("POST", "/tasks", {"title": "Mine"},
                               headers={"X-User-Id": "alice"})
        task_id = body["data"]["id"]
        status, _, _ = call("GET", f"/tasks/{task_id}", headers={"X-User-Id": "bob"})
        self.assertEqual(status, 404)
        status, body, _ = call("GET", "/tasks", headers={"X-User-Id": "bob"})
        self.assertEqual(body["data"], [])


if __name__ == "__main__":
    unittest.main()
