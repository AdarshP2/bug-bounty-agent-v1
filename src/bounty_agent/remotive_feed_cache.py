"""Shared, private S3 cache for Remotive's rate-limited public feed."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import json
import os
from typing import Any

from .remotive_data_source import RemoteJob, fetch_remotive_jobs


FEED_CACHE_KEY = "public-feed/remotive-jobs-v1.json"
FEED_CACHE_TTL = timedelta(hours=12)


class PublicFeedCacheError(RuntimeError):
    """Raised when a configured shared feed cache cannot be used safely."""


def _s3_client() -> tuple[Any, type[Exception], type[Exception]]:
    try:
        import boto3
        from botocore.config import Config
        from botocore.exceptions import BotoCoreError, ClientError
    except ImportError as error:
        raise PublicFeedCacheError("The configured shared feed cache is unavailable") from error
    return (
        boto3.client(
            "s3",
            config=Config(
                connect_timeout=2,
                read_timeout=3,
                retries={"max_attempts": 2, "mode": "standard"},
            ),
        ),
        ClientError,
        BotoCoreError,
    )


def _decode_jobs(raw_data: bytes) -> list[RemoteJob]:
    try:
        payload = json.loads(raw_data)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PublicFeedCacheError("The shared public feed cache contains invalid JSON") from error
    if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
        raise PublicFeedCacheError("The shared public feed cache has an invalid structure")
    try:
        return [RemoteJob(**item) for item in payload]
    except TypeError as error:
        raise PublicFeedCacheError("The shared public feed cache has invalid job records") from error


def fetch_cached_remotive_jobs(limit: int | None = None) -> list[RemoteJob]:
    """Use a private S3 cache in Lambda; retain the local feed behavior elsewhere."""
    def fetch_source() -> list[RemoteJob]:
        return fetch_remotive_jobs() if limit is None else fetch_remotive_jobs(limit)

    bucket = os.environ.get("PUBLIC_FEED_CACHE_BUCKET")
    if not bucket:
        return fetch_source()

    client, client_error, sdk_error = _s3_client()
    cached_response = None
    try:
        cached_response = client.get_object(Bucket=bucket, Key=FEED_CACHE_KEY)
    except client_error as error:
        error_code = error.response.get("Error", {}).get("Code")
        if error_code not in {"NoSuchKey", "NotFound", "404"}:
            raise PublicFeedCacheError("Could not read the shared public feed cache") from error
    except sdk_error as error:
        raise PublicFeedCacheError("Could not read the shared public feed cache") from error

    if cached_response is not None:
        last_modified = cached_response.get("LastModified")
        body = cached_response["Body"]
        try:
            raw_data = body.read()
        finally:
            body.close()
        if not isinstance(last_modified, datetime):
            raise PublicFeedCacheError("The shared public feed cache has no valid timestamp")
        if last_modified.tzinfo is None:
            last_modified = last_modified.replace(tzinfo=timezone.utc)
        age = datetime.now(timezone.utc) - last_modified.astimezone(timezone.utc)
        if age < FEED_CACHE_TTL:
            return _decode_jobs(raw_data)

    jobs = fetch_source()
    payload = json.dumps([asdict(job) for job in jobs], separators=(",", ":"))
    try:
        client.put_object(
            Bucket=bucket,
            Key=FEED_CACHE_KEY,
            Body=payload.encode("utf-8"),
            ContentType="application/json",
            ServerSideEncryption="AES256",
        )
    except client_error as error:
        raise PublicFeedCacheError("Could not update the shared public feed cache") from error
    except sdk_error as error:
        raise PublicFeedCacheError("Could not update the shared public feed cache") from error
    return jobs
