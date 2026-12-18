## Setup
```
conda activate cs5270
pip install -r requirements.txt
```

## Run
```
python -m consumer --help
python -m consumer -rb usu-cs5270-toki-requests -s s3 -wb usu-cs5270-toki-web
python -m consumer -rb usu-cs5270-toki-requests -s dynamodb -dwt widgets -mit 10000
python -m consumer -rq cs5270-requests -s dynamodb -dwt widgets -mit 10000
```
Requests come from an S3 bucket (`-rb/--request-bucket`) or an SQS queue (`-rq/--request-queue`, the queue
name); give exactly one.
`-mrt/--max-runtime` and `-mit/--max-idle` (ms, 0 = unlimited) are stop conditions; Ctrl-C also stops cleanly.
The log goes to `consumer.log` (change with `-l`) and to stderr.

## Tests
```
python -m pytest --cov=consumer --cov-branch --cov-report=term-missing
```
Each test file's docstring lists the paths (path testing) and input partitions (input validation
testing) it covers. AWS clients are faked with botocore's `Stubber`; the loop uses in-memory fakes
and a fake clock.

## Design
| Module | Responsibility |
|---|---|
| `models.py` | `WidgetRequest`, `Widget`; `parse_request()` parses JSON and validates against the Appendix A schema (jsonschema); `Widget.apply_update()` applies the update rules |
| `sources.py` | `RequestSource` interface (`next_request`/`complete`); `S3RequestSource` lists one key (smallest first), gets it, deletes it; `SqsRequestSource` receives up to 10 messages, caches them, returns one per call, and deletes each by receipt handle in `complete` |
| `storage.py` | `WidgetStore` interface (`save`/`get`/`delete`); `S3WidgetStore` (JSON at `widgets/{owner}/{id}`), `DynamoWidgetStore` (one attribute per property) |
| `processor.py` | `RequestProcessor` dispatches create/update/delete to handlers; update and delete log a warning if the widget does not exist |
| `loop.py` | `Consumer` polling loop: get request → process → `source.complete()` → repeat; wait `--poll-interval` (100 ms) when there's none |
| `cli.py` | click command-line parsing, logging setup, and wiring of the concrete source/store |

The `Consumer` depends only on the `RequestSource` and `WidgetStore` abstractions; `cli.build_source` picks
S3 or SQS. The sleep
function and clock are injected, so the loop can be unit tested without waiting in real time.

Libraries used: boto3 (AWS), click (CLI), jsonschema + json (parsing/validation), logging (log file), pytest.

## SQS message handling
- `receive_message` asks for up to 10 messages with 1 s long polling; extras are cached and the queue is
  polled again only when the cache is empty.
- A message is deleted (by receipt handle) **after** its request is processed. Invalid requests are also
  deleted, since retrying cannot fix them. If processing fails with an AWS error, the message is not deleted,
  so SQS redelivers it after the visibility timeout.
- Cached messages not yet processed when the consumer stops are redelivered after the visibility timeout.

## Update rules
For each property in an update request: missing or `null` leaves it unchanged; `""` sets
`label`/`description` to null or removes an other attribute; any other value replaces (or adds) it.
A widget's `id` and `owner` never change.

## System test logs
`logs/producer-*.log` and `logs/consumer-*.log`: one run storing widgets in S3 and one storing them in DynamoDB.

# HW8 – widget-request-handler Lambda

Design: see `DESIGN.md`. Code: `request_handler/` (`handler.py` entry point, `api.py` proxy events/responses,
`service.py` validate + enqueue, `queue.py` SQS). Validation reuses `consumer.models.parse_request`.

## Build and deploy
```
conda activate cs5270
scripts/build_lambda.sh                  # -> build/widget-request-handler.zip (Python 3.12, x86_64)
scripts/deploy_lambda.sh cs5270-requests # creates or updates the function (role LabRole)
scripts/deploy_api.sh                    # creates or updates widget-request-api and deploys stage prod
```
Handler `request_handler.handler.lambda_handler`; environment variable `REQUEST_QUEUE_URL`.

`widget-request-api` is a Regional REST API with one method, `POST /widget-requests`, using Lambda proxy
integration with `widget-request-handler`. Invoke URL:
`https://eog6e51q78.execute-api.us-east-1.amazonaws.com/prod/widget-requests`
```
scripts/send_request.sh requests/create.json https://eog6e51q78.execute-api.us-east-1.amazonaws.com/prod/widget-requests
```

## Tests
```
python -m pytest tests/test_rh_*.py --cov=request_handler --cov-branch --cov-report=term-missing
```

## Lambda Console test events
`test-events/` holds the API Gateway (REST API, Lambda proxy) test events that are also saved with the
function in the Lambda Console. Each event's `body` is a Widget Request as a JSON string, as in `DESIGN.md`.

| File | Request | Expected response |
|---|---|---|
| `create-request-event.json` | create `widget-1` | 202 `{requestId, messageId}` |
| `update-request-event.json` | update `widget-1` (label, size; remove size-unit; add color) | 202 |
| `delete-request-event.json` | delete `widget-1` | 202 |
| `invalid-request-event.json` | owner `Sue Smith 99` breaks the schema | 400 `{error}` |

They can also be run from the CLI:
```
aws lambda invoke --function-name widget-request-handler --cli-binary-format raw-in-base64-out \
    --payload file://test-events/create-request-event.json out.json && cat out.json
```
