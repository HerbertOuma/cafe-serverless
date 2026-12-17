#!/bin/bash
# Builds the serverless cafe: DynamoDB -> IAM role -> Lambda -> HTTP API.
set -euo pipefail
export AWS_PROFILE="${AWS_PROFILE:-aws-toolkit}" AWS_REGION=us-east-2 AWS_PAGER=""
cd "$(dirname "$0")"
run() { echo; echo "\$ $*"; "$@"; }
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
ARN="arn:aws:dynamodb:$AWS_REGION:$ACCOUNT:table"

# 1. Tables and menu data
run aws dynamodb create-table --table-name cafe-menu --billing-mode PAY_PER_REQUEST \
  --attribute-definitions AttributeName=id,AttributeType=N \
  --key-schema AttributeName=id,KeyType=HASH --query TableDescription.TableStatus
run aws dynamodb create-table --table-name cafe-orders --billing-mode PAY_PER_REQUEST \
  --attribute-definitions AttributeName=pk,AttributeType=S AttributeName=sk,AttributeType=S \
  --key-schema AttributeName=pk,KeyType=HASH AttributeName=sk,KeyType=RANGE --query TableDescription.TableStatus
run aws dynamodb wait table-exists --table-name cafe-menu
run aws dynamodb wait table-exists --table-name cafe-orders
run aws dynamodb batch-write-item --request-items file://menu-items.json

# 2. Least-privilege execution role
run aws iam create-role --role-name cafe-serverless-role --query Role.Arn \
  --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}'
run aws iam attach-role-policy --role-name cafe-serverless-role \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
run aws iam put-role-policy --role-name cafe-serverless-role --policy-name cafe-tables \
  --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Action\":\"dynamodb:Scan\",\"Resource\":\"$ARN/cafe-menu\"},{\"Effect\":\"Allow\",\"Action\":[\"dynamodb:Query\",\"dynamodb:PutItem\"],\"Resource\":\"$ARN/cafe-orders\"}]}"
sleep 12   # a new role takes a few seconds to become usable

# 3. Function
rm -f function.zip && zip -q function.zip lambda_function.py
run aws lambda create-function --function-name cafe-app --runtime python3.13 \
  --handler lambda_function.lambda_handler --zip-file fileb://function.zip \
  --role "arn:aws:iam::$ACCOUNT:role/cafe-serverless-role" --timeout 10 --memory-size 256 --query FunctionArn
run aws lambda wait function-active-v2 --function-name cafe-app

# 4. HTTP API with throttling
FN="arn:aws:lambda:$AWS_REGION:$ACCOUNT:function:cafe-app"
run aws apigatewayv2 create-api --name cafe-api --protocol-type HTTP --target "$FN" --query ApiEndpoint
API=$(aws apigatewayv2 get-apis --query "Items[?Name=='cafe-api'].ApiId" --output text)
run aws apigatewayv2 update-stage --api-id "$API" --stage-name '$default' \
  --default-route-settings ThrottlingRateLimit=5,ThrottlingBurstLimit=10 --query DefaultRouteSettings
run aws lambda add-permission --function-name cafe-app --statement-id apigw --action lambda:InvokeFunction \
  --principal apigateway.amazonaws.com --source-arn "arn:aws:execute-api:$AWS_REGION:$ACCOUNT:$API/*" --query Statement
