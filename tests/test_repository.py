"""Repository unit tests. Author: Aryanmouli Cherupalli"""
import unittest

from src.repository import DynamoDBRepository, InMemoryRepository


def make_task(task_id="1", user_id="alice", created="2026-12-24T00:00:00Z"):
    return {"id": task_id, "user_id": user_id, "title": "t", "status": "todo",
            "created_at": created, "updated_at": created, "version": 1}


class InMemoryRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.repo = InMemoryRepository()

    def test_crud_round_trip(self):
        self.repo.create_task(make_task())
        self.assertEqual(self.repo.get_task("alice", "1")["title"], "t")
        updated = self.repo.update_task("alice", "1", {"status": "done"})
        self.assertEqual(updated["status"], "done")
        self.assertTrue(self.repo.delete_task("alice", "1"))
        self.assertIsNone(self.repo.get_task("alice", "1"))
        self.assertFalse(self.repo.delete_task("alice", "1"))

    def test_list_sorted_and_scoped_to_user(self):
        self.repo.create_task(make_task("2", created="2026-12-24T01:00:00Z"))
        self.repo.create_task(make_task("1", created="2026-12-24T00:00:00Z"))
        self.repo.create_task(make_task("9", user_id="bob"))
        self.assertEqual([t["id"] for t in self.repo.list_tasks("alice")], ["1", "2"])

    def test_returned_tasks_are_copies(self):
        self.repo.create_task(make_task())
        leaked = self.repo.get_task("alice", "1")
        leaked["title"] = "mutated"
        self.assertEqual(self.repo.get_task("alice", "1")["title"], "t")

    def test_update_missing_returns_none(self):
        self.assertIsNone(self.repo.update_task("alice", "nope", {"status": "done"}))


class DynamoDBMappingTests(unittest.TestCase):
    """Key mapping is pure logic, testable without AWS or boto3."""

    def test_single_table_keys(self):
        item = DynamoDBRepository._to_item(make_task())
        self.assertEqual(item["PK"], "USER#alice")
        self.assertEqual(item["SK"], "TASK#1")
        self.assertEqual(item["GSI1PK"], "USER#alice#STATUS#todo")
        self.assertEqual(item["entity_type"], "TASK")

    def test_from_item_strips_keys(self):
        item = DynamoDBRepository._to_item(make_task())
        clean = DynamoDBRepository._from_item(item)
        for hidden in ("PK", "SK", "GSI1PK", "GSI1SK", "entity_type"):
            self.assertNotIn(hidden, clean)
        self.assertEqual(clean["title"], "t")
        self.assertIsNone(DynamoDBRepository._from_item(None))


if __name__ == "__main__":
    unittest.main()
