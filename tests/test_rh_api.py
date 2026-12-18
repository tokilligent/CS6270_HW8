"""Unit tests for request_handler.api.

extract_body partitions: plain body, base64 body, invalid base64, non-UTF-8 base64, None body,
missing body key, empty / whitespace body, isBase64Encoded with None body.
handle_event paths: success -> 202; InvalidRequestError -> 400; RequestTooLargeError -> 413;
any other exception -> 500 (details not leaked).
"""
import base64
import json

import pytest

from consumer.models import InvalidRequestError
from request_handler.api import extract_body, handle_event, json_response
from request_handler.service import RequestTooLargeError, SubmitResult


def test_extract_plain_body():
    assert extract_body({"body": '{"a":1}', "isBase64Encoded": False}) == '{"a":1}'


def test_extract_base64_body():
    encoded = base64.b64encode('{"a":"é"}'.encode()).decode()
    assert extract_body({"body": encoded, "isBase64Encoded": True}) == '{"a":"é"}'


@pytest.mark.parametrize("body", ["not base64!", base64.b64encode(b"\xff\xfe").decode()])
def test_extract_undecodable_base64_rejected(body):
    with pytest.raises(InvalidRequestError):
        extract_body({"body": body, "isBase64Encoded": True})


@pytest.mark.parametrize("event", [
    {"body": None}, {}, {"body": ""}, {"body": "  \n"}, {"body": None, "isBase64Encoded": True},
])
def test_extract_empty_body_rejected(event):
    with pytest.raises(InvalidRequestError):
        extract_body(event)


def test_json_response():
    resp = json_response(202, {"x": "y"})
    assert resp == {"statusCode": 202, "headers": {"Content-Type": "application/json"},
                    "body": '{"x": "y"}'}


class FakeService:
    def __init__(self, error=None):
        self.error = error
        self.bodies = []

    def submit(self, body):
        self.bodies.append(body)
        if self.error:
            raise self.error
        return SubmitResult("r-1", "m-1")


def test_handle_event_success():
    service = FakeService()
    resp = handle_event({"body": '{"x":1}'}, service)
    assert resp["statusCode"] == 202
    assert json.loads(resp["body"]) == {"requestId": "r-1", "messageId": "m-1"}
    assert service.bodies == ['{"x":1}']


@pytest.mark.parametrize("error, status", [
    (InvalidRequestError("bad owner"), 400),
    (RequestTooLargeError("too big"), 413),
])
def test_handle_event_client_errors(error, status):
    resp = handle_event({"body": "{}"}, FakeService(error))
    assert resp["statusCode"] == status
    assert json.loads(resp["body"]) == {"error": str(error)}


def test_handle_event_empty_body_is_400_without_calling_service():
    service = FakeService()
    assert handle_event({"body": None}, service)["statusCode"] == 400
    assert service.bodies == []


def test_handle_event_unexpected_error_is_500():
    resp = handle_event({"body": "{}"}, FakeService(RuntimeError("secret detail")))
    assert resp["statusCode"] == 500
    assert json.loads(resp["body"]) == {"error": "Internal error"}
