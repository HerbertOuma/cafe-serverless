# Cafe App, Serverless Edition

Customer -> API Gateway (HTTP API) -> AWS Lambda (Python 3.13) -> DynamoDB

| File | Purpose |
|---|---|
| `lambda_function.py` | The whole app: menu, order form, recent orders |
| `deploy.sh` | Creates the tables, IAM role, function and HTTP API with the AWS CLI (us-east-2) |
| `menu-items.json` | Menu data for `cafe-menu` |
| `test_lambda.py` | Local test with in-memory tables: `python3 test_lambda.py` |

## Deploy

    aws login --profile aws-toolkit
    bash deploy.sh

Set `AWS_PROFILE` to use a different profile. The script is for a first-time build;
it stops if the resources already exist.

## Cleanup

Delete the `cafe-api` API, the `cafe-app` function and its log group,
the `cafe-menu` and `cafe-orders` tables, and the `cafe-serverless-role` role.
