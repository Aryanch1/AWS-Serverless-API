"""Repositories: in-memory (local/tests) and DynamoDB single-table (AWS).

Author: Aryanmouli Cherupalli

Single-table design (one DynamoDB table for every entity):
  Task item        PK = USER#<user_id>   SK = TASK#<task_id>
  Idempotency item PK = USER#<user_id>   SK = IDEMPOTENCY#<key>   (TTL: expires_at)
  GSI1 (by status) GSI1PK = USER#<user_id>#STATUS#<status>
                   GSI1SK = <created_at>#<task_id>

Access patterns served without scans:
  - list a user's tasks            Query PK = USER#<id>, SK begins_with TASK#
  - list a user's tasks by status  Query GSI1
  - get / update / delete one task GetItem / UpdateItem / DeleteItem by PK+SK
  - idempotent create              conditional PutItem on the idempotency item
"""
import copy
import threading
import time


class InMemoryRepository:
    """Thread-safe in-memory store so the API runs and tests offline."""

    def __init__(self):
        self._tasks = {}          # (user_id, task_id) -> dict
        self._idempotency = {}    # (user_id, key) -> {"fingerprint": str, "task_id": str}
        self._lock = threading.Lock()

    def create_task(self, task):
        with self._lock:
            self._tasks[(task["user_id"], task["id"])] = copy.deepcopy(task)
        return copy.deepcopy(task)

    def get_task(self, user_id, task_id):
        with self._lock:
            task = self._tasks.get((user_id, task_id))
        return copy.deepcopy(task) if task else None

    def list_tasks(self, user_id):
        with self._lock:
            tasks = [copy.deepcopy(t) for (uid, _), t in self._tasks.items() if uid == user_id]
        tasks.sort(key=lambda t: (t["created_at"], t["id"]))
        return tasks

    def update_task(self, user_id, task_id, changes):
        with self._lock:
            task = self._tasks.get((user_id, task_id))
            if task is None:
                return None
            task.update(changes)
            return copy.deepcopy(task)

    def delete_task(self, user_id, task_id):
        with self._lock:
            return self._tasks.pop((user_id, task_id), None) is not None

    def get_idempotency(self, user_id, key):
        with self._lock:
            record = self._idempotency.get((user_id, key))
        return copy.deepcopy(record) if record else None

    def put_idempotency(self, user_id, key, fingerprint, task_id):
        with self._lock:
            self._idempotency[(user_id, key)] = {
                "fingerprint": fingerprint,
                "task_id": task_id,
                "created_at_epoch": int(time.time()),
            }


class DynamoDBRepository:
    """Same interface backed by one DynamoDB table (boto3, AWS only)."""

    def __init__(self, table_name, dynamodb_resource=None):
        if dynamodb_resource is None:
            try:
                import boto3  # provided by the Lambda runtime
            except ImportError as exc:
                raise RuntimeError(
                    "boto3 is required for DynamoDBRepository; "
                    "use InMemoryRepository for local runs"
                ) from exc
            dynamodb_resource = boto3.resource("dynamodb")
        self._table = dynamodb_resource.Table(table_name)

    @staticmethod
    def _keys(user_id, task_id):
        return {"PK": f"USER#{user_id}", "SK": f"TASK#{task_id}"}

    @staticmethod
    def _to_item(task):
        item = dict(task)
        item.update(DynamoDBRepository._keys(task["user_id"], task["id"]))
        item["GSI1PK"] = f"USER#{task['user_id']}#STATUS#{task['status']}"
        item["GSI1SK"] = f"{task['created_at']}#{task['id']}"
        item["entity_type"] = "TASK"
        return item

    @staticmethod
    def _from_item(item):
        if not item:
            return None
        hidden = {"PK", "SK", "GSI1PK", "GSI1SK", "entity_type"}
        return {k: v for k, v in item.items() if k not in hidden}

    def create_task(self, task):
        self._table.put_item(
            Item=self._to_item(task),
            ConditionExpression="attribute_not_exists(PK) AND attribute_not_exists(SK)",
        )
        return dict(task)

    def get_task(self, user_id, task_id):
        result = self._table.get_item(Key=self._keys(user_id, task_id), ConsistentRead=True)
        return self._from_item(result.get("Item"))

    def list_tasks(self, user_id):
        from boto3.dynamodb.conditions import Key

        items, start_key = [], None
        while True:
            kwargs = {
                "KeyConditionExpression": Key("PK").eq(f"USER#{user_id}")
                & Key("SK").begins_with("TASK#")
            }
            if start_key:
                kwargs["ExclusiveStartKey"] = start_key
            page = self._table.query(**kwargs)
            items.extend(self._from_item(i) for i in page.get("Items", []))
            start_key = page.get("LastEvaluatedKey")
            if not start_key:
                break
        items.sort(key=lambda t: (t["created_at"], t["id"]))
        return items

    def update_task(self, user_id, task_id, changes):
        existing = self.get_task(user_id, task_id)
        if existing is None:
            return None
        existing.update(changes)
        self._table.put_item(Item=self._to_item(existing))
        return existing

    def delete_task(self, user_id, task_id):
        result = self._table.delete_item(
            Key=self._keys(user_id, task_id), ReturnValues="ALL_OLD"
        )
        return "Attributes" in result

    def get_idempotency(self, user_id, key):
        result = self._table.get_item(
            Key={"PK": f"USER#{user_id}", "SK": f"IDEMPOTENCY#{key}"},
            ConsistentRead=True,
        )
        item = result.get("Item")
        if not item:
            return None
        return {"fingerprint": item["fingerprint"], "task_id": item["task_id"]}

    def put_idempotency(self, user_id, key, fingerprint, task_id):
        now = int(time.time())
        self._table.put_item(
            Item={
                "PK": f"USER#{user_id}",
                "SK": f"IDEMPOTENCY#{key}",
                "entity_type": "IDEMPOTENCY",
                "fingerprint": fingerprint,
                "task_id": task_id,
                "expires_at": now + 24 * 60 * 60,  # DynamoDB TTL attribute
            }
        )
