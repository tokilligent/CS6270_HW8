"""Lambda entry point. Wiring only; the logic is in api.py, service.py and queue.py."""
import logging
import os

import boto3

from request_handler.api import handle_event
from request_handler.queue import SqsRequestQueue
from request_handler.service import WidgetRequestService

logging.getLogger().setLevel(os.environ.get("LOG_LEVEL", "INFO"))

_svc = None


def _service() -> WidgetRequestService:
    """Build the service once per container; warm invocations reuse it and its SQS client."""
    global _svc
    if _svc is None:
        queue = SqsRequestQueue(boto3.client("sqs"), os.environ["REQUEST_QUEUE_URL"])
        _svc = WidgetRequestService(queue)
    return _svc


def lambda_handler(event, context):
    return handle_event(event, _service())
