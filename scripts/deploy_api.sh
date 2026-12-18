#!/usr/bin/env bash
# Create (or bring up to date) the REST API "widget-request-api":
#   POST /widget-requests  --Lambda proxy-->  widget-request-handler,   deployed to stage "prod".
# Safe to re-run: existing pieces are reused.
set -euo pipefail

API_NAME=widget-request-api
FUNCTION=widget-request-handler
RESOURCE=widget-requests
STAGE=prod
REGION=$(aws configure get region || echo us-east-1)
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
FUNCTION_ARN=$(aws lambda get-function --function-name "$FUNCTION" --query Configuration.FunctionArn --output text)

# 1. The API (Regional REST API)
API_ID=$(aws apigateway get-rest-apis --query "items[?name=='$API_NAME'].id | [0]" --output text)
if [[ "$API_ID" == "None" ]]; then
    API_ID=$(aws apigateway create-rest-api --name "$API_NAME" \
        --description "Accepts Widget Requests (POST /$RESOURCE) and passes them to $FUNCTION" \
        --endpoint-configuration types=REGIONAL --query id --output text)
    echo "Created API $API_NAME ($API_ID)"
fi

# 2. The /widget-requests resource
RES_ID=$(aws apigateway get-resources --rest-api-id "$API_ID" \
    --query "items[?path=='/$RESOURCE'].id | [0]" --output text)
if [[ "$RES_ID" == "None" ]]; then
    ROOT_ID=$(aws apigateway get-resources --rest-api-id "$API_ID" --query "items[?path=='/'].id | [0]" --output text)
    RES_ID=$(aws apigateway create-resource --rest-api-id "$API_ID" --parent-id "$ROOT_ID" \
        --path-part "$RESOURCE" --query id --output text)
    echo "Created resource /$RESOURCE ($RES_ID)"
fi

# 3. POST method with Lambda proxy integration (put-integration overwrites, so it is always current)
aws apigateway put-method --rest-api-id "$API_ID" --resource-id "$RES_ID" \
    --http-method POST --authorization-type NONE >/dev/null 2>&1 || true
aws apigateway put-integration --rest-api-id "$API_ID" --resource-id "$RES_ID" \
    --http-method POST --type AWS_PROXY --integration-http-method POST \
    --uri "arn:aws:apigateway:$REGION:lambda:path/2015-03-31/functions/$FUNCTION_ARN/invocations" >/dev/null

# 4. Allow API Gateway to invoke the function, only for POST /widget-requests of this API
aws lambda add-permission --function-name "$FUNCTION" --statement-id "$API_NAME-post" \
    --action lambda:InvokeFunction --principal apigateway.amazonaws.com \
    --source-arn "arn:aws:execute-api:$REGION:$ACCOUNT:$API_ID/*/POST/$RESOURCE" >/dev/null 2>&1 || true

# 5. Deploy to the stage
aws apigateway create-deployment --rest-api-id "$API_ID" --stage-name "$STAGE" \
    --description "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >/dev/null

echo "API id:     $API_ID"
echo "Resource:   $RES_ID"
echo "Invoke URL: https://$API_ID.execute-api.$REGION.amazonaws.com/$STAGE/$RESOURCE"
