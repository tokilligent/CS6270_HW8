"""Unit tests for request_handler.handler.

Paths: first call builds the service from REQUEST_QUEUE_URL; later calls reuse it; the event is
delegated to api.handle_event.
"""
import json

import pytest

from request_handler import handler

URL = "https://sqs.us-east-1.amazonaws.com/123456789012/requests"


@pytest.fixture(autouse=True)
def reset_service(monkeypatch):
    monkeypatch.setattr(handler, "_svc", None)
    monkeypatch.setenv("REQUEST_QUEUE_URL", URL)
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")


def test_service_built_once_and_reused(monkeypatch):
    built = []
    monkeypatch.setattr(handler, "SqsRequestQueue",
                        lambda client, url: built.append(url) or object())

    first = handler._service()
    assert handler._service() is first
    assert built == [URL]


def test_lambda_handler_delegates(monkeypatch, sqs_stub, create_request_json):
    client, stubber = sqs_stub
    stubber.add_response("send_message", {"MessageId": "m-9"},
                         {"QueueUrl": URL, "MessageBody": create_request_json})
    monkeypatch.setattr(handler.boto3, "client", lambda service: client)

    resp = handler.lambda_handler({"body": create_request_json}, None)

    assert resp["statusCode"] == 202
    assert json.loads(resp["body"])["messageId"] == "m-9"
