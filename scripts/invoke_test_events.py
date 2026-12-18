"""Invoke widget-request-handler with the API Gateway test events in test-events/.

    python scripts/invoke_test_events.py                      # all events in test-events/
    python scripts/invoke_test_events.py test-events/create-request-event.json ...
    python scripts/invoke_test_events.py --function other-name --region us-east-1
"""
import argparse
import json
from pathlib import Path

import boto3

EVENTS_DIR = Path(__file__).resolve().parent.parent / "test-events"


def invoke(client, function: str, event_file: Path) -> dict:
    """Invoke the function synchronously with one event file and return its response."""
    resp = client.invoke(FunctionName=function, Payload=event_file.read_bytes())
    payload = json.loads(resp["Payload"].read())
    if "FunctionError" in resp:
        raise RuntimeError(f"{event_file.name}: function error: {payload}")
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("events", nargs="*", type=Path, help="event files (default: all in test-events/)")
    parser.add_argument("--function", default="widget-request-handler")
    parser.add_argument("--region", default="us-east-1")
    args = parser.parse_args()

    client = boto3.client("lambda", region_name=args.region)
    for event_file in args.events or sorted(EVENTS_DIR.glob("*.json")):
        response = invoke(client, args.function, event_file)
        print(f"{event_file.name}: HTTP {response['statusCode']} {response['body']}")


if __name__ == "__main__":
    main()
