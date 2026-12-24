# AWS Serverless API

A production-shaped serverless REST API for tasks, built with **AWS Lambda,
API Gateway and DynamoDB** (single-table design), written in Python with
**zero third-party dependencies**. The exact same handlers run locally and in
tests without an AWS account: when no DynamoDB table is configured, an
in-memory repository stands in behind the same interface.

**Author:** Aryanmouli Cherupalli

## Why this project

It demonstrates the backend patterns that matter in real serverless work:
single-table DynamoDB modelling, least-privilege IAM, idempotent writes,
cursor pagination, strict input validation, consistent error shapes, CORS,
and an auth boundary (API key locally, JWT authorizer claims in AWS), all
covered by a fast offline test suite.

## Architecture

```
Client
  |
  v
API Gateway (REST API, throttling, CORS, X-Ray tracing)
  |
  v
Lambda: app.lambda_handler  (Python 3.12, 256 MB, 10 s timeout)
  |-- src/handlers.py    routing, API Gateway v1 + v2 event parsing
  |-- src/auth.py        API key check / JWT authorizer claims
  |-- src/validation.py  payload and query validation
  |-- src/pagination.py  opaque cursor pagination
  |-- src/responses.py   JSON envelope, CORS, error shape
  |-- src/repository.py  storage interface
  |       |-- DynamoDBRepository   (AWS, boto3 from the Lambda runtime)
  |       +-- InMemoryRepository   (local runs and tests, no AWS needed)
  v
DynamoDB single table (on-demand, PITR, encryption, TTL, GSI1)
```

## DynamoDB single-table design

One table holds every entity; every access pattern is a Query or a key
lookup, never a Scan.

| Entity      | PK              | SK                    | Notes                          |
|-------------|-----------------|-----------------------|--------------------------------|
| Task        | `USER#<userId>` | `TASK#<taskId>`       | GSI1 keys below                |
| Idempotency | `USER#<userId>` | `IDEMPOTENCY#<key>`   | TTL via `expires_at` (24 h)    |

GSI1 serves "a user's tasks by status":
`GSI1PK = USER#<userId>#STATUS#<status>`, `GSI1SK = <createdAt>#<taskId>`.

| Access pattern              | Operation                                          |
|-----------------------------|----------------------------------------------------|
| List a user's tasks         | Query `PK = USER#<id>`, `SK begins_with TASK#`     |
| List by status              | Query GSI1                                         |
| Get / update / delete task  | GetItem / PutItem / DeleteItem by `PK` + `SK`      |
| Idempotent create           | Conditional write + idempotency record             |

Per-user isolation is structural: another user's task id simply does not
exist under your partition key, so cross-user reads return `404`.

## Endpoints

| Method | Path          | Description                                             |
|--------|---------------|---------------------------------------------------------|
| GET    | `/health`     | Health check (public)                                   |
| POST   | `/tasks`      | Create a task. Supports `Idempotency-Key` header        |
| GET    | `/tasks`      | List tasks: `?status=&priority=&q=&limit=&cursor=`      |
| GET    | `/tasks/{id}` | Get one task                                            |
| PUT    | `/tasks/{id}` | Update a task                                           |
| PATCH  | `/tasks/{id}` | Partially update a task                                 |
| DELETE | `/tasks/{id}` | Delete a task (`204`)                                   |
| OPTIONS| any           | CORS preflight                                          |

Task fields: `title` (required, max 200 chars), `description`, `status`
(`todo` | `in_progress` | `done`), `priority` (`low` | `medium` | `high`),
`tags` (max 10), `due_date` (`YYYY-MM-DD`). Responses use a consistent
envelope: `{"data": ...}` on success, and
`{"error": {"code", "message", "details"}}` on failure, with correct status
codes (`400` validation, `401` unauthorized, `404` not found, `405` method
not allowed, `409` idempotency conflict).

### Example

```bash
curl -X POST localhost:8000/tasks \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: demo-1' \
  -d '{"title": "Ship it", "priority": "high", "tags": ["aws"]}'
```

```json
{"data": {"id": "88f85c48-...", "title": "Ship it", "status": "todo",
          "priority": "high", "tags": ["aws"], "version": 1, ...}}
```

Replaying the same `Idempotency-Key` with the same payload returns the
original task with `200` and `meta.idempotent_replay: true` instead of
creating a duplicate; reusing the key with a different payload returns `409`.

## Auth

- If `API_KEY` is set, requests must send it as `X-Api-Key`
  (constant-time comparison), unless they carry verified JWT claims.
- In AWS, front the API with a Cognito/JWT authorizer: API Gateway verifies
  the token and the Lambda reads the `sub` claim as the user id. Both the
  REST (v1) and HTTP API (v2) claim shapes are supported.
- Locally, with no key configured, `X-User-Id` selects the demo user
  (default `demo-user`).

## Run locally (no AWS, no installs)

Requires Python 3.10+. There is nothing to `pip install`.

```bash
python3 local_server.py 8000
curl localhost:8000/health
curl -X POST localhost:8000/tasks -H 'Content-Type: application/json' \
     -d '{"title": "Ship it", "priority": "high"}'
curl 'localhost:8000/tasks?status=todo&limit=20'
```

## Run the tests

```bash
python3 -m unittest discover -s tests -v
# or: make test
```

Real output from this repository:

```
$ python3 -m unittest discover -s tests -v
test_base64_body (test_handlers.HandlerTests) ... ok
test_create_task_defaults (test_handlers.HandlerTests) ... ok
test_user_isolation (test_handlers.HandlerTests) ... ok
test_replay_returns_original_without_duplicate (test_pagination_idempotency.IdempotencyTests) ... ok
test_cursor_pagination_walks_all_pages (test_pagination_idempotency.PaginationAndFilterTests) ... ok
test_single_table_keys (test_repository.DynamoDBMappingTests) ... ok
test_jwt_claims_bypass_api_key_and_set_user (test_validation_auth.AuthTests) ... ok
test_title_required (test_validation_auth.ValidationTests) ... ok
... (55 tests total across handlers, validation, auth, pagination,
     idempotency, filtering, search and repositories)

----------------------------------------------------------------------
Ran 55 tests in 0.009s

OK
```

## Deploy to AWS with SAM

Prerequisites: AWS account, AWS CLI configured, AWS SAM CLI installed.

```bash
sam validate --lint
sam build
sam deploy --guided
# Optional API key:  sam deploy --parameter-overrides ApiKey=<your-key>
```

`template.yaml` provisions the REST API (throttling, CORS, tracing), one
Lambda function, and the DynamoDB table (on-demand billing, point-in-time
recovery, encryption at rest, TTL). The function's IAM policy is
least-privilege: item-level DynamoDB actions on this table and its index
only. After deploy, the stack outputs the API base URL.

Local SAM invocation with the sample events in `events/`:

```bash
sam local invoke TasksFunction --event events/create-task.json
```

## Configuration

| Variable            | Purpose                                              |
|---------------------|------------------------------------------------------|
| `TABLE_NAME`        | DynamoDB table; empty means in-memory (local/tests)  |
| `API_KEY`           | Optional shared key required in `X-Api-Key`          |
| `CORS_ALLOW_ORIGIN` | Allowed CORS origin (set your frontend in prod)      |
| `LOG_LEVEL`         | Lambda log level                                     |
| `PORT`              | Local server port (default 8000)                     |

See `.env.example`. Never commit a real `.env` or real keys.

## Project layout

```
app.py                 Lambda entry point (app.lambda_handler)
local_server.py        Stdlib local HTTP server over the same handlers
src/handlers.py        Routing + API Gateway event parsing
src/auth.py            API key / JWT claim authentication
src/validation.py      Payload and query validation
src/pagination.py      Cursor pagination
src/responses.py       Response envelope, CORS, errors
src/errors.py          Typed API errors
src/repository.py      In-memory + DynamoDB single-table repositories
tests/                 55 unittest tests, fully offline
template.yaml          SAM: API Gateway + Lambda + DynamoDB + IAM
events/                Sample API Gateway events for sam local invoke
Makefile               test / run / validate / build / deploy
```

## License

MIT License. Copyright (c) 2026 Aryanmouli Cherupalli. See [LICENSE](LICENSE).
