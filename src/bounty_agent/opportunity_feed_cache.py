"""Read the shared canonical opportunity feed, with a Remotive fallback."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import json
import os
from typing import Any

from .opportunity_models import Opportunity, normalize_ats_job
from .remotive_data_source import fetch_remotive_jobs
from .himalayas_data_source import HimalayasFetchError, fetch_himalayas_jobs


OPPORTUNITY_FEED_CACHE_KEY = "public-feed/opportunities-v1.json"


class OpportunityFeedError(RuntimeError):
    """Raised when the canonical opportunity feed is malformed or unavailable."""


def fetch_cached_opportunities(
    limit: int | None = None,
    *,
    include_india: bool = False,
) -> list[Opportunity]:
    """Return the canonical feed from S3 or a safe local Remotive fallback."""
    bucket = os.environ.get("PUBLIC_FEED_CACHE_BUCKET")
    if bucket:
        try:
            import boto3
            from botocore.exceptions import BotoCoreError, ClientError
            response = boto3.client("s3").get_object(Bucket=bucket, Key=OPPORTUNITY_FEED_CACHE_KEY)
            body = response["Body"]
            try:
                result = _decode(body.read())
            finally:
                body.close()
            if include_india:
                result = _with_india_jobs(result)
            return result[:limit] if limit else result
        except (ClientError, BotoCoreError, KeyError, ImportError) as error:
            if os.environ.get("OPPORTUNITY_FEED_REQUIRED", "false").casefold() == "true":
                raise OpportunityFeedError("The canonical opportunity feed is unavailable") from error
    return _from_remotive(limit, include_india=include_india)


def normalize_feed_rows(rows: list[dict[str, Any]], *, fetched_at: str | None = None) -> list[Opportunity]:
    timestamp = fetched_at or datetime.now(timezone.utc).isoformat()
    normalized = []
    for row in rows:
        try:
            normalized.append(normalize_ats_job(row, fetched_at=timestamp))
        except ValueError:
            continue
    return _deduplicate(normalized)


def encode_feed(opportunities: list[Opportunity]) -> bytes:
    return json.dumps([asdict(item) for item in opportunities], separators=(",", ":")).encode("utf-8")


def _decode(raw: bytes) -> list[Opportunity]:
    try:
        payload = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise OpportunityFeedError("The canonical opportunity feed contains invalid JSON") from error
    if not isinstance(payload, list):
        raise OpportunityFeedError("The canonical opportunity feed must be a list")
    result = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        try:
            result.append(Opportunity(**{**item, "skills": tuple(item.get("skills", ())) }))
        except TypeError:
            continue
    return _deduplicate(result)


def _from_remotive(limit: int | None, *, include_india: bool = False) -> list[Opportunity]:
    fetched_at = datetime.now(timezone.utc).isoformat()
    jobs = fetch_remotive_jobs(limit or 100)
    if include_india:
        try:
            jobs += fetch_himalayas_jobs(limit or 100, country="India")
        except HimalayasFetchError:
            pass
    return _deduplicate([
        Opportunity(
            opportunity_id=f"remotive:{job.job_id}", title=job.title, organization=job.company,
            url=job.url, source=job.source, category=job.category, job_type=job.job_type,
            location=job.candidate_location, compensation=job.salary, published_at=job.publication_date,
            fetched_at=job.fetched_at or fetched_at, attribution="Remotive", description_text=job.description_text,
            trust_score=70,
        )
        for job in jobs
    ])[:limit] if limit else _deduplicate([
        Opportunity(
            opportunity_id=f"{job.source.casefold()}:{job.job_id}", title=job.title, organization=job.company,
            url=job.url, source=job.source, category=job.category, job_type=job.job_type,
            location=job.candidate_location, compensation=job.salary, published_at=job.publication_date,
            fetched_at=job.fetched_at or fetched_at, attribution=job.source, description_text=job.description_text,
            trust_score=70,
        )
        for job in jobs
    ])


def _with_india_jobs(items: list[Opportunity]) -> list[Opportunity]:
    try:
        jobs = fetch_himalayas_jobs(100, country="India")
    except HimalayasFetchError:
        return items
    india = [
        Opportunity(
            opportunity_id=f"himalayas:{job.job_id}", title=job.title, organization=job.company,
            url=job.url, source=job.source, category=job.category, job_type=job.job_type,
            location=job.candidate_location, compensation=job.salary, published_at=job.publication_date,
            fetched_at=job.fetched_at, attribution="Himalayas", description_text=job.description_text,
            trust_score=70,
        )
        for job in jobs
    ]
    return _deduplicate(items + india)


def _deduplicate(items: list[Opportunity]) -> list[Opportunity]:
    seen: set[str] = set()
    result = []
    for item in items:
        key = item.url.casefold()
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result
