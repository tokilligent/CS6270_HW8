"""API Gateway (REST API, Lambda proxy integration) events and responses."""
import base64
import binascii
import json
import logging

from consumer.models import InvalidRequestError
from request_handler.service import RequestTooLargeError

logger = logging.getLogger(__name__)


def extract_body(event: dict) -> str:
    """Return the request body of a proxy event as text.

    Decodes base64 bodies. A missing, blank or undecodable body is an InvalidRequestError.
    """
    body = event.get("body")
    if body is not None and event.get("isBase64Encoded"):
        try:
            body = base64.b64decode(body, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError) as e:
            raise InvalidRequestError(f"Request body could not be decoded: {e}") from e
    if body is None or not body.strip():
        raise InvalidRequestError("Request body is empty; expected a Widget Request in JSON")
    return body


def json_response(status: int, body: dict) -> dict:
    """Build a proxy-integration response with a JSON body."""
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def handle_event(event: dict, service) -> dict:
    """Handle one POST /widget-requests event: submit the body and map the outcome to a response."""
    try:
        result = service.submit(extract_body(event))
    except InvalidRequestError as e:
        logger.warning("Rejected request: %s", e)
        return json_response(400, {"error": str(e)})
    except RequestTooLargeError as e:
        logger.warning("Rejected request: %s", e)
        return json_response(413, {"error": str(e)})
    except Exception:
        logger.exception("Failed to queue request")
        return json_response(500, {"error": "Internal error"})
    return json_response(202, {"requestId": result.request_id, "messageId": result.message_id})
