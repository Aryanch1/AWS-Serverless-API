"""Validation and auth tests. Author: Aryanmouli Cherupalli"""
import os
import unittest

from tests.helpers import call, create_task, fresh


class ValidationTests(unittest.TestCase):
    def setUp(self):
        fresh()

    def test_title_required(self):
        status, body, _ = call("POST", "/tasks", {"description": "x"})
        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["details"]["field"], "title")

    def test_title_blank_rejected(self):
        status, _, _ = call("POST", "/tasks", {"title": "   "})
        self.assertEqual(status, 400)

    def test_title_too_long(self):
        status, _, _ = call("POST", "/tasks", {"title": "x" * 201})
        self.assertEqual(status, 400)

    def test_bad_status_rejected(self):
        status, body, _ = call("POST", "/tasks", {"title": "t", "status": "doing"})
        self.assertEqual(status, 400)
        self.assertIn("todo", body["error"]["details"]["allowed"])

    def test_bad_priority_rejected(self):
        status, _, _ = call("POST", "/tasks", {"title": "t", "priority": "urgent"})
        self.assertEqual(status, 400)

    def test_unknown_field_rejected(self):
        status, body, _ = call("POST", "/tasks", {"title": "t", "owner": "me"})
        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["details"]["fields"], ["owner"])

    def test_bad_due_date_format(self):
        status, _, _ = call("POST", "/tasks", {"title": "t", "due_date": "31-12-2026"})
        self.assertEqual(status, 400)

    def test_impossible_due_date(self):
        status, _, _ = call("POST", "/tasks", {"title": "t", "due_date": "2026-02-30"})
        self.assertEqual(status, 400)

    def test_tags_must_be_list(self):
        status, _, _ = call("POST", "/tasks", {"title": "t", "tags": "aws"})
        self.assertEqual(status, 400)

    def test_empty_update_rejected(self):
        task = create_task()
        status, _, _ = call("PATCH", f"/tasks/{task['id']}", {})
        self.assertEqual(status, 400)

    def test_limit_out_of_range(self):
        status, _, _ = call("GET", "/tasks", query={"limit": "0"})
        self.assertEqual(status, 400)
        status, _, _ = call("GET", "/tasks", query={"limit": "101"})
        self.assertEqual(status, 400)
        status, _, _ = call("GET", "/tasks", query={"limit": "abc"})
        self.assertEqual(status, 400)

    def test_bad_filter_rejected(self):
        status, _, _ = call("GET", "/tasks", query={"status": "nope"})
        self.assertEqual(status, 400)


class AuthTests(unittest.TestCase):
    def setUp(self):
        fresh()

    def tearDown(self):
        os.environ.pop("API_KEY", None)

    def test_no_key_configured_allows_local(self):
        status, _, _ = call("GET", "/tasks")
        self.assertEqual(status, 200)

    def test_api_key_required_when_configured(self):
        os.environ["API_KEY"] = "test-key-123"
        status, body, _ = call("GET", "/tasks")
        self.assertEqual(status, 401)
        self.assertEqual(body["error"]["code"], "unauthorized")

    def test_wrong_api_key_rejected(self):
        os.environ["API_KEY"] = "test-key-123"
        status, _, _ = call("GET", "/tasks", headers={"X-Api-Key": "wrong"})
        self.assertEqual(status, 401)

    def test_correct_api_key_accepted_case_insensitive_header(self):
        os.environ["API_KEY"] = "test-key-123"
        status, _, _ = call("GET", "/tasks", headers={"x-api-key": "test-key-123"})
        self.assertEqual(status, 200)

    def test_jwt_claims_bypass_api_key_and_set_user(self):
        os.environ["API_KEY"] = "test-key-123"
        event_extra = {"requestContext": {"authorizer": {"jwt": {"claims": {"sub": "user-42"}}}}}
        status, body, _ = call("POST", "/tasks", {"title": "JWT task"}, event_extra=event_extra)
        self.assertEqual(status, 201)
        # Same user can read it back; a different subject cannot.
        status, _, _ = call("GET", f"/tasks/{body['data']['id']}", event_extra=event_extra)
        self.assertEqual(status, 200)
        other = {"requestContext": {"authorizer": {"claims": {"sub": "someone-else"}}}}
        status, _, _ = call("GET", f"/tasks/{body['data']['id']}", event_extra=other)
        self.assertEqual(status, 404)

    def test_health_is_public_even_with_api_key(self):
        os.environ["API_KEY"] = "test-key-123"
        status, _, _ = call("GET", "/health")
        self.assertEqual(status, 200)


if __name__ == "__main__":
    unittest.main()
