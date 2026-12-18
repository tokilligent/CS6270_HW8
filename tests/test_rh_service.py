"""Unit tests for request_handler.service.WidgetRequestService (in-memory FakeQueue).

Paths: valid -> sent unchanged + result; invalid JSON / schema violation -> InvalidRequestError,
nothing sent; too large -> RequestTooLargeError, nothing sent; queue error -> propagates.
Input partitions: request type (create/update/delete), body size (at limit / over limit),
required fields missing, bad type, bad owner, wrong value types.
"""
import json

import pytest

from consumer.models import InvalidRequestError
from request_handler.queue import RequestQueue
from request_handler.service import MAX_BODY_BYTES, RequestTooLargeError, SubmitResult, WidgetRequestService
from tests.conftest import CREATE_REQUEST


class FakeQueue(RequestQueue):
    def __init__(self, error=None):
        self.sent = []
        self.error = error

    def send(self, body):
        if self.error:
            raise self.error
        self.sent.append(body)
        return f"m-{len(self.sent)}"


@pytest.fixture
def queue():
    return FakeQueue()


@pytest.fixture
def service(queue):
    return WidgetRequestService(queue)


@pytest.mark.parametrize("rtype", ["create", "update", "delete", "WidgetCreateRequest"])
def test_valid_request_sent_unchanged(service, queue, rtype):
    body = json.dumps({**CREATE_REQUEST, "type": rtype})

    result = service.submit(body)

    assert result == SubmitResult(CREATE_REQUEST["requestId"], "m-1")
    assert queue.sent == [body]


def test_minimal_request_accepted(service, queue):
    body = '{"type":"delete","requestId":"r","widgetId":"w","owner":"Sue Smith"}'
    assert service.submit(body).request_id == "r"
    assert queue.sent == [body]


@pytest.mark.parametrize("body", ["not json", "[1, 2]", "{}", '"text"'])
def test_malformed_or_non_object_rejected(service, queue, body):
    with pytest.raises(InvalidRequestError):
        service.submit(body)
    assert queue.sent == []


@pytest.mark.parametrize("field", ["type", "requestId", "widgetId", "owner"])
def test_missing_required_field_rejected(service, queue, field):
    body = json.dumps({k: v for k, v in CREATE_REQUEST.items() if k != field})
    with pytest.raises(InvalidRequestError):
        service.submit(body)
    assert queue.sent == []


@pytest.mark.parametrize("override", [
    {"type": "replace"},
    {"owner": "Sue Smith 2"},
    {"owner": ""},
    {"widgetId": 5},
    {"label": 7},
    {"otherAttributes": [{"name": "size"}]},
])
def test_schema_violation_rejected(service, queue, override):
    with pytest.raises(InvalidRequestError):
        service.submit(json.dumps({**CREATE_REQUEST, **override}))
    assert queue.sent == []


def _body_of_size(n):
    base = json.dumps({**CREATE_REQUEST, "description": ""})
    return json.dumps({**CREATE_REQUEST, "description": "x" * (n - len(base))})


def test_body_at_size_limit_accepted(service, queue):
    body = _body_of_size(MAX_BODY_BYTES)
    assert len(body.encode()) == MAX_BODY_BYTES
    service.submit(body)
    assert queue.sent == [body]


def test_body_over_size_limit_rejected(service, queue):
    with pytest.raises(RequestTooLargeError):
        service.submit(_body_of_size(MAX_BODY_BYTES + 1))
    assert queue.sent == []


def test_queue_error_propagates(create_request_json):
    service = WidgetRequestService(FakeQueue(error=RuntimeError("boom")))
    with pytest.raises(RuntimeError):
        service.submit(create_request_json)
