"""Scheduled, low-frequency refresh of the shared public feed cache."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import json
import os
from typing import Any

import boto3

from .opportunity_feed_cache import encode_feed
from .opportunity_models import Opportunity
from .remotive_data_source import fetch_remotive_jobs
from .himalayas_data_source import fetch_himalayas_jobs, HimalayasFetchError


def handler(_: dict[str, Any], __: Any) -> dict[str, int | str]:
    bucket = os.environ.get("PUBLIC_FEED_CACHE_BUCKET")
    if not bucket:
        raise RuntimeError("PUBLIC_FEED_CACHE_BUCKET is required")

    jobs = fetch_remotive_jobs(100)
    try:
        india_jobs = fetch_himalayas_jobs(100, country="India")
    except HimalayasFetchError:
        india_jobs = []
    client = boto3.client("s3")
    client.put_object(
        Bucket=bucket,
        Key="public-feed/remotive-jobs-v1.json",
        Body=json.dumps([asdict(job) for job in jobs], separators=(",", ":")).encode("utf-8"),
        ContentType="application/json",
        ServerSideEncryption="AES256",
    )
    opportunities = [
        Opportunity(
            opportunity_id=f"remotive:{job.job_id}",
            title=job.title,
            organization=job.company,
            url=job.url,
            source=job.source,
            category=job.category,
            job_type=job.job_type,
            location=job.candidate_location,
            compensation=job.salary,
            published_at=job.publication_date,
            fetched_at=job.fetched_at or datetime.now(timezone.utc).isoformat(),
            attribution="Remotive",
            trust_score=70,
            description_text=job.description_text,
        )
        for job in jobs + india_jobs
    ]
    client.put_object(
        Bucket=bucket,
        Key="public-feed/opportunities-v1.json",
        Body=encode_feed(opportunities),
        ContentType="application/json",
        ServerSideEncryption="AES256",
    )
    return {
        "remotive_jobs": len(jobs),
        "himalayas_jobs": len(india_jobs),
        "opportunities": len(opportunities),
    }
