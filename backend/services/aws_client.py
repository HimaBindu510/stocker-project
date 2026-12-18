"""Boto3 client/resource factory for Amazon DynamoDB and Amazon SNS."""

from __future__ import annotations

import os
from typing import Any

import boto3
from flask import current_app


def get_dynamodb_resource():
    """Return a boto3 DynamoDB service resource.

    On AWS EC2, boto3 automatically discovers temporary credentials from the
    attached IAM Instance Profile role (never hardcoded keys).
    When DYNAMODB_ENDPOINT_URL is configured (e.g. DynamoDB Local), connects to
    the local endpoint instead.
    """
    region = current_app.config["AWS_REGION"]
    endpoint_url = current_app.config.get("DYNAMODB_ENDPOINT_URL")

    kwargs: dict[str, Any] = {"region_name": region}
    if endpoint_url:
        kwargs["endpoint_url"] = endpoint_url
        kwargs["aws_access_key_id"] = os.getenv("AWS_ACCESS_KEY_ID", "local")
        kwargs["aws_secret_access_key"] = os.getenv("AWS_SECRET_ACCESS_KEY", "local")
    return boto3.resource("dynamodb", **kwargs)


def get_sns_client():
    """Return a boto3 SNS client using the configured AWS region / IAM role."""
    region = current_app.config["AWS_REGION"]
    return boto3.client("sns", region_name=region)
