"""Idempotent helper script to provision DynamoDB tables and SNS topic.

Usage:
  - For DynamoDB Local:
      DYNAMODB_ENDPOINT_URL=http://localhost:8000 python aws/create_aws_resources.py
  - For AWS (only when explicitly approved and configured via IAM/AWS CLI):
      python aws/create_aws_resources.py --region us-east-1
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend.config import Config  # noqa: E402


def ensure_tables(dynamodb_client, users_table: str, stocks_table: str, portfolios_table: str, transactions_table: str) -> None:
    """Create the four Stocker DynamoDB tables if they do not exist."""
    existing = set(dynamodb_client.list_tables().get("TableNames", []))

    definitions = [
        {
            "TableName": users_table,
            "KeySchema": [{"AttributeName": "user_id", "KeyType": "HASH"}],
            "AttributeDefinitions": [
                {"AttributeName": "user_id", "AttributeType": "S"},
                {"AttributeName": "email", "AttributeType": "S"},
            ],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "email-index",
                    "KeySchema": [{"AttributeName": "email", "KeyType": "HASH"}],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
            "BillingMode": "PAY_PER_REQUEST",
        },
        {
            "TableName": stocks_table,
            "KeySchema": [{"AttributeName": "symbol", "KeyType": "HASH"}],
            "AttributeDefinitions": [
                {"AttributeName": "symbol", "AttributeType": "S"},
            ],
            "BillingMode": "PAY_PER_REQUEST",
        },
        {
            "TableName": portfolios_table,
            "KeySchema": [
                {"AttributeName": "user_id", "KeyType": "HASH"},
                {"AttributeName": "symbol", "KeyType": "RANGE"},
            ],
            "AttributeDefinitions": [
                {"AttributeName": "user_id", "AttributeType": "S"},
                {"AttributeName": "symbol", "AttributeType": "S"},
            ],
            "BillingMode": "PAY_PER_REQUEST",
        },
        {
            "TableName": transactions_table,
            "KeySchema": [
                {"AttributeName": "user_id", "KeyType": "HASH"},
                {"AttributeName": "transaction_id", "KeyType": "RANGE"},
            ],
            "AttributeDefinitions": [
                {"AttributeName": "user_id", "AttributeType": "S"},
                {"AttributeName": "transaction_id", "AttributeType": "S"},
            ],
            "BillingMode": "PAY_PER_REQUEST",
        },
    ]

    for table_def in definitions:
        name = table_def["TableName"]
        if name in existing:
            print(f"[OK] Table already exists: {name}")
            continue
        dynamodb_client.create_table(**table_def)
        waiter = dynamodb_client.get_waiter("table_exists")
        waiter.wait(TableName=name)
        print(f"[CREATED] Table: {name}")


def ensure_sns_topic(sns_client, topic_name: str = "stocker-notifications") -> str:
    """Create the Stocker SNS topic (idempotent) and return its ARN."""
    resp = sns_client.create_topic(Name=topic_name)
    topic_arn = resp["TopicArn"]
    print(f"[OK] SNS Topic ARN: {topic_arn}")
    return topic_arn


def main() -> None:
    parser = argparse.ArgumentParser(description="Create Stocker AWS/Local DynamoDB tables & SNS topic.")
    parser.add_argument("--region", default=Config.AWS_REGION, help="AWS region")
    parser.add_argument(
        "--endpoint-url",
        default=Config.DYNAMODB_ENDPOINT_URL,
        help="Optional DynamoDB Local endpoint URL (e.g. http://localhost:8000)",
    )
    parser.add_argument("--create-sns", action="store_true", help="Also create the SNS topic")
    args = parser.parse_args()

    kwargs = {"region_name": args.region}
    if args.endpoint_url:
        kwargs["endpoint_url"] = args.endpoint_url
        # DynamoDB Local accepts dummy credentials for local testing only
        kwargs.setdefault("aws_access_key_id", os.getenv("AWS_ACCESS_KEY_ID", "local"))
        kwargs.setdefault("aws_secret_access_key", os.getenv("AWS_SECRET_ACCESS_KEY", "local"))

    dynamodb = boto3.client("dynamodb", **kwargs)
    ensure_tables(
        dynamodb,
        Config.DYNAMODB_USERS_TABLE,
        Config.DYNAMODB_STOCKS_TABLE,
        Config.DYNAMODB_PORTFOLIOS_TABLE,
        Config.DYNAMODB_TRANSACTIONS_TABLE,
    )

    if args.create_sns:
        if args.endpoint_url:
            print("[SKIP] SNS topic creation skipped when using DynamoDB Local endpoint.")
        else:
            try:
                sns = boto3.client("sns", region_name=args.region)
                ensure_sns_topic(sns)
            except ClientError as exc:
                print(f"[ERROR] Failed creating SNS topic: {exc}")
                sys.exit(1)


if __name__ == "__main__":
    main()
