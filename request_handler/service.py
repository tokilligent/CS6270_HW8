"""Business logic: validate a Widget Request and place it on the request queue.

Knows nothing about HTTP or API Gateway; see api.py for that.
"""
import logging
from dataclasses import dataclass

from consumer.models import InvalidRequestError, parse_request
from request_handler.queue import RequestQueue

logger = logging.getLogger(__name__)

# SQS's maximum message size.
MAX_BODY_BYTES = 256 * 1024


class RequestTooLargeError(ValueError):
    """Raised when a request is larger than an SQS message can hold."""


@dataclass(frozen=True)
class SubmitResult:
    request_id: str
    message_id: str


class WidgetRequestService:
    def __init__(self, queue: RequestQueue):
        self._queue = queue

    def submit(self, body: str) -> SubmitResult:
        """Validate a Widget Request's JSON and send it, unchanged, to the queue.

        Raises RequestTooLargeError or InvalidRequestError; nothing is sent then.
        Errors from the queue propagate.
        """
        size = len(body.encode("utf-8"))
        if size > MAX_BODY_BYTES:
            raise RequestTooLargeError(
                f"Request is {size} bytes; the maximum is {MAX_BODY_BYTES} bytes")

        request = parse_request(body)
        message_id = self._queue.send(body)
        logger.info("Queued %s request %s for widget %s as message %s",
                    request.type.value, request.request_id, request.widget_id, message_id)
        return SubmitResult(request.request_id, message_id)


__all__ = ["WidgetRequestService", "SubmitResult", "RequestTooLargeError",
           "InvalidRequestError", "MAX_BODY_BYTES"]
