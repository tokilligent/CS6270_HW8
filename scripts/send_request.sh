#!/usr/bin/env bash
# Send one Widget Request (a JSON file) to widget-request-handler.
#   scripts/send_request.sh requests/create.json          # invoke the Lambda directly
#   scripts/send_request.sh requests/create.json <url>    # POST to widget-request-api
#      e.g. <url> = https://{api-id}.execute-api.us-east-1.amazonaws.com/prod/widget-requests
set -euo pipefail
FILE=${1:?usage: send_request.sh <request.json> [api-url]}
URL=${2:-}

if [[ -n "$URL" ]]; then
    curl -sS -w '\nHTTP %{http_code}\n' -X POST -H 'Content-Type: application/json' \
         --data-binary "@$FILE" "$URL"
else
    EVENT=$(mktemp) OUT=$(mktemp)
    trap 'rm -f "$EVENT" "$OUT"' EXIT
    python3 -c 'import json,sys; print(json.dumps({"httpMethod":"POST","path":"/widget-requests","isBase64Encoded":False,"body":open(sys.argv[1]).read()}))' "$FILE" > "$EVENT"
    aws lambda invoke --function-name widget-request-handler --cli-binary-format raw-in-base64-out \
        --payload "file://$EVENT" "$OUT" >/dev/null
    python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); print("HTTP", r["statusCode"], r["body"])' "$OUT"
fi
