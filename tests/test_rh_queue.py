"""Unit tests for request_handler.queue.SqsRequestQueue (botocore Stubber).

Paths: send succeeds -> returns MessageId; SQS error -> ClientError propagates.
"""
import pytest
from botocore.exceptions import ClientError

from request_handler.queue import SqsRequestQueue

URL = "https://sqs.us-east-1.amazonaws.com/123456789012/requests"


def test_send_returns_message_id(sqs_stub, create_request_json):
    client, stubber = sqs_stub
    stubber.add_response("send_message", {"MessageId": "m-1"},
                         {"QueueUrl": URL, "MessageBody": create_request_json})

    assert SqsRequestQueue(client, URL).send(create_request_json) == "m-1"


def test_send_propagates_client_error(sqs_stub):
    client, stubber = sqs_stub
    stubber.add_client_error("send_message", "AccessDenied")

    with pytest.raises(ClientError):
        SqsRequestQueue(client, URL).send("{}")
