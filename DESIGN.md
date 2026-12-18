# HW8 Step 1 – Design of `widget-request-api` and `widget-request-handler`

## 1. Overview

```
client (mobile app, curl, test script)
   │  POST /widget-requests   body = Widget Request JSON
   ▼
API Gateway  REST API "widget-request-api"   (Lambda proxy integration)
   │  proxy event (headers, body, isBase64Encoded, ...)
   ▼
Lambda "widget-request-handler" (Python 3.12)
   │  validate → SendMessage(body)
   ▼
SQS request queue (same queue as HW7)  ──►  Consumer (unchanged from HW7)
```

The Lambda function replaces the Producer. The Consumer still reads the same queue, and each message
body is still the JSON of one Widget Request. The Consumer, the queue and the widget stores do not change.

## 2. RESTful API

| Item | Design |
|---|---|
| API | API Gateway **REST API** named `widget-request-api`, Regional endpoint |
| Resource | `/widget-requests` (a collection: each POST adds a request to it) |
| Method | `POST` only. Any other method gets API Gateway's default 403 "Missing Authentication Token" response |
| Integration | **Lambda proxy** integration with `widget-request-handler`. API Gateway sends the whole HTTP request to the Lambda function, and the function returns the status code, headers and body |
| Stage | `prod` → `https://{api-id}.execute-api.us-east-1.amazonaws.com/prod/widget-requests` |
| Request body | The JSON of one Widget Request, the same format the Producer wrote to the queue (see `widgetRequest-schema.json`) |
| Request header | `Content-Type: application/json` |
| Auth | None. This assignment does not ask for it. An API key or Cognito authorizer could be added later without changing the Lambda function |

The API passes the request through unchanged, with no mapping templates and no model validation in
API Gateway. All validation happens in one place, the Lambda function. That keeps the API simple to set up
and lets every rule be unit tested in Python.

### Request example

```http
POST /prod/widget-requests HTTP/1.1
Content-Type: application/json

{"type":"create","requestId":"8b493c24-02b8-40c2-bca8-6a0cef8737c0",
 "widgetId":"6cea7243-924a-4bc9-9779-8bc89e91acdf","owner":"Sue Smith",
 "label":"IUGSPN","description":"ETHOQJFDFK",
 "otherAttributes":[{"name":"size","value":"586"},{"name":"size-unit","value":"cm"}]}
```

### Responses

All response bodies are JSON with `Content-Type: application/json`.

| Status | When | Body |
|---|---|---|
| `202 Accepted` | Valid request placed in the queue. It is processed later, asynchronously, so 202 is used rather than 201 | `{"requestId": "...", "messageId": "<SQS message id>"}` |
| `400 Bad Request` | Body missing or empty, body not valid JSON, or body fails schema validation (missing required field, bad `type`, bad `owner`, wrong types, ...) | `{"error": "<reason>"}` |
| `413 Payload Too Large` | Body larger than the SQS message limit (256 KiB) | `{"error": "..."}` |
| `500 Internal Server Error` | The message could not be sent to SQS (AWS error) or another unexpected error occurred. The details are logged, not returned | `{"error": "Internal error"}` |

The client supplies `requestId`, just as the Producer did, so it can match the response to the request.

## 3. Lambda function `widget-request-handler`

### Runtime and configuration

| Item | Value |
|---|---|
| Runtime | Python 3.12 (same language as the Consumer, so validation code is shared) |
| Handler | `request_handler.handler.lambda_handler` |
| Environment | `REQUEST_QUEUE_URL`: URL of the HW7 request queue. `LOG_LEVEL` (optional, default `INFO`) |
| Role | `LabRole` (Learner Lab). It needs only `sqs:SendMessage` on the request queue and CloudWatch Logs |
| Memory / timeout | 128 MB / 10 s |
| Package | zip containing `request_handler/`, `consumer/__init__.py`, `consumer/models.py`, and `jsonschema` with its dependencies installed for `manylinux2014_x86_64` |

### Processing steps

1. **Extract the body** from the proxy event. Decode base64 if `isBase64Encoded` is true. A missing or
   blank body is a 400 error.
2. **Check the size.** A body over 256 KiB (UTF-8) is a 413 error.
3. **Validate** with the existing `consumer.models.parse_request(body)`. It parses the JSON and validates it
   against the schema. An `InvalidRequestError` is a 400 error, and its message is returned.
4. **Enqueue**: `sqs.send_message(QueueUrl=..., MessageBody=body)`. The original body is sent unchanged,
   so messages look exactly like the Producer's and the Consumer needs no change.
5. **Respond** with 202 and `{requestId, messageId}`. Log one line containing the request id, the type and
   the message id.

### Module structure

```
request_handler/
  __init__.py
  handler.py     lambda_handler(): the entry point and wiring only
  api.py         API Gateway proxy event/response format (HTTP concerns)
  service.py     WidgetRequestService: validate + enqueue (business logic)
  queue.py       RequestQueue interface + SqsRequestQueue (AWS concerns)
consumer/models.py   (existing) WidgetRequest, parse_request, InvalidRequestError
```

| Module | Responsibility | Key names |
|---|---|---|
| `handler.py` | Builds the service **once per container** (it is reused across warm invocations, so the boto3 client is not recreated each time) and delegates to it. It has no logic of its own | `lambda_handler(event, context)`, `_service()` |
| `api.py` | Translates between API Gateway proxy events/responses and the service | `handle_event(event, service) -> dict`, `extract_body(event) -> str`, `json_response(status, body) -> dict` |
| `service.py` | Takes a body and returns a result. Knows nothing about HTTP or boto3 | `WidgetRequestService(queue).submit(body) -> SubmitResult(request_id, message_id)`; raises `InvalidRequestError` / `RequestTooLargeError` |
| `queue.py` | Hides SQS behind a one-method interface | `RequestQueue.send(body) -> message_id`, `SqsRequestQueue(sqs_client, queue_url)` |

The event handler stays very small:

```python
_svc = None

def _service():
    global _svc
    if _svc is None:
        queue = SqsRequestQueue(boto3.client("sqs"), os.environ["REQUEST_QUEUE_URL"])
        _svc = WidgetRequestService(queue)
    return _svc

def lambda_handler(event, context):
    return handle_event(event, _service())
```

`api.handle_event(event, service)` is short: `extract_body` → `service.submit(body)` → `json_response(202, ...)`.
It maps exceptions to status codes: `InvalidRequestError` → 400, `RequestTooLargeError` → 413, and anything
else → logged and 500. `service.submit(body)` contains the size check, validation and enqueue, and does not
know about HTTP status codes.

### Design principles applied

- **Abstraction and encapsulation**: the service depends on the `RequestQueue` interface, not on boto3.
  HTTP details are confined to `api.py`, and SQS details to `queue.py`. This mirrors the Consumer's
  `RequestSource` and `WidgetStore` abstractions.
- **Reuse / single source of truth**: the request schema and parser are the Consumer's `consumer.models`.
  The API therefore accepts exactly what the Consumer can process.
- **Thin handler**: all logic is in plain classes and functions, so it can be tested without a Lambda
  runtime or AWS.
- **Dependency injection**: the queue is passed into the service, so tests use an in-memory `FakeQueue`.

## 4. Scalability

- The Lambda function is **stateless**. Its only state is the cached boto3 client. Lambda runs as many
  concurrent instances as there are requests, up to the account's concurrency limit.
- API Gateway scales automatically (default 10,000 req/s per account). SQS standard queues have nearly
  unlimited throughput.
- The queue **decouples** the API from the Consumer. A burst of requests is buffered in SQS, and more
  Consumers can be started to drain it faster.
- Each invocation makes one AWS call (`SendMessage`), so latency and cost per request stay low.

## 5. Testing plan

**Unit tests** (pytest, no AWS), in the same style as HW7, with paths and input partitions listed in each
test file's docstring:

| Test file | What it covers |
|---|---|
| `tests/test_api.py` | `extract_body`: plain body, base64 body, `None` body, empty or whitespace body, missing `body` key. `json_response`: status, headers, JSON body. `handle_event` with a fake service: success → 202, each exception type → 400/413/500 |
| `tests/test_service.py` | Uses `FakeQueue`. Paths: valid create/update/delete → result returned and body sent unchanged; invalid JSON or each schema violation → `InvalidRequestError` and nothing sent; oversize body → `RequestTooLargeError`; queue error propagates |
| `tests/test_queue.py` | `SqsRequestQueue.send` with botocore `Stubber`: correct `QueueUrl`/`MessageBody`, returns `MessageId`, propagates `ClientError` |
| `tests/test_handler.py` | `lambda_handler` with the service factory monkeypatched: the service is built once and the event is delegated |

**Integration / system tests** (AWS):

1. In the API Gateway console, use **Test** on the POST method with a sample request, then check that a
   message appears in the queue.
2. Run `scripts/post_requests.sh <invoke-url>`, which `curl`s each file in `sample-requests.zip` to the API,
   plus a few invalid bodies, and checks the status codes.
3. Run the HW7 Consumer on the queue (`python -m consumer -rq cs5270-requests -s dynamodb ...`) and check
   that the widgets appear in DynamoDB/S3. Save the CloudWatch logs of the Lambda function and the
   Consumer log as evidence.
