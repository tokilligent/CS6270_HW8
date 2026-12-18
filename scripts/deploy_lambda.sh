#!/usr/bin/env bash
# Create or update the widget-request-handler Lambda function from build/widget-request-handler.zip.
# Usage: scripts/deploy_lambda.sh [queue-name]   (default: cs5270-requests)
set -euo pipefail
cd "$(dirname "$0")/.."

FUNCTION=widget-request-handler
QUEUE_NAME=${1:-cs5270-requests}
ZIP=fileb://build/widget-request-handler.zip

QUEUE_URL=$(aws sqs get-queue-url --queue-name "$QUEUE_NAME" --query QueueUrl --output text)
ROLE_ARN=$(aws iam get-role --role-name LabRole --query Role.Arn --output text)
ENV="Variables={REQUEST_QUEUE_URL=$QUEUE_URL,LOG_LEVEL=INFO}"

if aws lambda get-function --function-name "$FUNCTION" >/dev/null 2>&1; then
    echo "Updating $FUNCTION"
    aws lambda update-function-code --function-name "$FUNCTION" --zip-file "$ZIP" >/dev/null
    aws lambda wait function-updated-v2 --function-name "$FUNCTION"
    aws lambda update-function-configuration --function-name "$FUNCTION" \
        --environment "$ENV" --timeout 10 --memory-size 128 >/dev/null
else
    echo "Creating $FUNCTION"
    aws lambda create-function --function-name "$FUNCTION" \
        --runtime python3.12 --architectures x86_64 \
        --handler request_handler.handler.lambda_handler \
        --role "$ROLE_ARN" --zip-file "$ZIP" \
        --timeout 10 --memory-size 128 --environment "$ENV" \
        --description "Validates Widget Requests from widget-request-api and queues them" >/dev/null
fi
aws lambda wait function-active-v2 --function-name "$FUNCTION"
aws lambda wait function-updated-v2 --function-name "$FUNCTION"
aws lambda get-function-configuration --function-name "$FUNCTION" \
    --query '{Function:FunctionName,Runtime:Runtime,Handler:Handler,State:State,Queue:Environment.Variables.REQUEST_QUEUE_URL}'
