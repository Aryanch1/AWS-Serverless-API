"""Pagination, filtering, search and idempotency tests.

Author: Aryanmouli Cherupalli
"""
import unittest

from tests.helpers import call, create_task, fresh


class PaginationAndFilterTests(unittest.TestCase):
    def setUp(self):
        fresh()
        for i in range(5):
            create_task(f"Task {i}", status="done" if i % 2 else "todo",
                        priority="high" if i == 0 else "low")

    def test_cursor_pagination_walks_all_pages(self):
        seen, cursor = [], None
        for _ in range(10):
            query = {"limit": "2"}
            if cursor:
                query["cursor"] = cursor
            status, body, _ = call("GET", "/tasks", query=query)
            self.assertEqual(status, 200)
            seen.extend(t["title"] for t in body["data"])
            cursor = body["meta"]["next_cursor"]
            if not cursor:
                break
        self.assertEqual(seen, [f"Task {i}" for i in range(5)])

    def test_invalid_cursor_400(self):
        status, _, _ = call("GET", "/tasks", query={"cursor": "!!!not-a-cursor"})
        self.assertEqual(status, 400)

    def test_filter_by_status(self):
        _, body, _ = call("GET", "/tasks", query={"status": "done"})
        self.assertEqual(body["meta"]["count"], 2)
        self.assertTrue(all(t["status"] == "done" for t in body["data"]))

    def test_filter_by_priority(self):
        _, body, _ = call("GET", "/tasks", query={"priority": "high"})
        self.assertEqual(body["meta"]["count"], 1)

    def test_search_matches_title_case_insensitive(self):
        _, body, _ = call("GET", "/tasks", query={"q": "task 3"})
        self.assertEqual([t["title"] for t in body["data"]], ["Task 3"])

    def test_search_matches_tag(self):
        create_task("Tagged", tags=["serverless"])
        _, body, _ = call("GET", "/tasks", query={"q": "serverless"})
        self.assertEqual(body["meta"]["count"], 1)


class IdempotencyTests(unittest.TestCase):
    def setUp(self):
        fresh()

    def test_replay_returns_original_without_duplicate(self):
        headers = {"Idempotency-Key": "order-123"}
        s1, b1, _ = call("POST", "/tasks", {"title": "Pay invoice"}, headers=headers)
        s2, b2, _ = call("POST", "/tasks", {"title": "Pay invoice"}, headers=headers)
        self.assertEqual(s1, 201)
        self.assertEqual(s2, 200)
        self.assertTrue(b2["meta"]["idempotent_replay"])
        self.assertEqual(b1["data"]["id"], b2["data"]["id"])
        _, listing, _ = call("GET", "/tasks")
        self.assertEqual(listing["meta"]["count"], 1)

    def test_same_key_different_payload_conflicts(self):
        headers = {"Idempotency-Key": "order-456"}
        call("POST", "/tasks", {"title": "First"}, headers=headers)
        status, body, _ = call("POST", "/tasks", {"title": "Different"}, headers=headers)
        self.assertEqual(status, 409)
        self.assertEqual(body["error"]["code"], "conflict")

    def test_different_keys_create_separate_tasks(self):
        call("POST", "/tasks", {"title": "Same"}, headers={"Idempotency-Key": "k1"})
        call("POST", "/tasks", {"title": "Same"}, headers={"Idempotency-Key": "k2"})
        _, listing, _ = call("GET", "/tasks")
        self.assertEqual(listing["meta"]["count"], 2)

    def test_no_key_always_creates(self):
        create_task("Dup")
        create_task("Dup")
        _, listing, _ = call("GET", "/tasks")
        self.assertEqual(listing["meta"]["count"], 2)


if __name__ == "__main__":
    unittest.main()
