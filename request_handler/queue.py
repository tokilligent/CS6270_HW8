"""Request queue: where accepted Widget Requests are sent."""
import logging
from abc import ABC, abstractmethod

logger = logging.getLogger(__name__)


class RequestQueue(ABC):
    @abstractmethod
    def send(self, body: str) -> str:
        """Put one Widget Request (its JSON text) on the queue and return the message id."""


class SqsRequestQueue(RequestQueue):
    """Sends Widget Requests to an SQS queue, identified by its URL."""

    def __init__(self, sqs_client, queue_url: str):
        self._sqs = sqs_client
        self._queue_url = queue_url

    def send(self, body: str) -> str:
        resp = self._sqs.send_message(QueueUrl=self._queue_url, MessageBody=body)
        return resp["MessageId"]
