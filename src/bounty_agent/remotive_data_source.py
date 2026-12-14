"""Read-only, attributed access to Remotive's public remote-jobs API."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from html import unescape
import json
import re
from urllib.error import URLError
from urllib.request import Request, urlopen
from typing import Any
from urllib.parse import urlsplit

from .cache import ttl_cache


REMOTIVE_API_URL = "https://remotive.com/api/remote-jobs"
REMOTIVE_SOURCE_URL = "https://remotive.com"
REQUEST_TIMEOUT_SECONDS = 20
REMOTIVE_CACHE_TTL_SECONDS = 6 * 60 * 60
MAX_RESULTS = 100
_TAG_PATTERN = re.compile(r"<[^>]*>")
_SPACE_BEFORE_PUNCTUATION = re.compile(r"\s+([.,!?;:])")


@dataclass(frozen=True)
class RemoteJob:
    job_id: str
    title: str
    company: str
    url: str
    category: str | None
    job_type: str | None
    candidate_location: str | None
    salary: str | None
    publication_date: str | None
    fetched_at: str
    description_text: str
    source: str = "Remotive"


class RemotiveFetchError(RuntimeError):
    """Raised when Remotive cannot be fetched or its response is invalid."""


def fetch_remotive_jobs(limit: int = 25) -> list[RemoteJob]:
    """Return recent cached Remotive listings, capped for downstream clients."""
    if isinstance(limit, bool) or not 1 <= limit <= MAX_RESULTS:
        raise ValueError(f"limit must be between 1 and {MAX_RESULTS}")
    return _load_remotive_jobs()[:limit]


@ttl_cache(ttl_seconds=REMOTIVE_CACHE_TTL_SECONDS, max_entries=1)
def _load_remotive_jobs() -> list[RemoteJob]:
    request = Request(
        REMOTIVE_API_URL,
        headers={
            "Accept": "application/json",
            "User-Agent": "open-work-scout/0.1.0 (Remotive API; source attribution enabled)",
        },
    )
    try:
        # The endpoint is a fixed HTTPS URL; no caller-supplied URL is accepted.
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:  # nosec B310
            payload = json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RemotiveFetchError(f"Could not fetch valid Remotive job data: {error}") from error

    if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
        raise RemotiveFetchError("Remotive returned an unexpected response; expected a jobs list")

    fetched_at = datetime.now(timezone.utc).isoformat()
    jobs = []
    for index, item in enumerate(payload["jobs"]):
        if not isinstance(item, dict):
            raise RemotiveFetchError(f"Remotive job at index {index} is not an object")
        try:
            jobs.append(_normalize_job(item, fetched_at))
        except (TypeError, ValueError) as error:
            raise RemotiveFetchError(f"Invalid Remotive job at index {index}: {error}") from error
    return sorted(jobs, key=_publication_sort_key, reverse=True)


def _normalize_job(data: dict[str, Any], fetched_at: str) -> RemoteJob:
    job_id = data.get("id")
    title = data.get("title")
    company = data.get("company_name")
    url = data.get("url")
    if isinstance(job_id, bool) or not isinstance(job_id, (int, str)):
        raise ValueError("id must be an integer or string")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title must be a non-empty string")
    if not isinstance(company, str) or not company.strip():
        raise ValueError("company_name must be a non-empty string")
    if not isinstance(url, str):
        raise ValueError("url must be a string")
    parsed_url = urlsplit(url)
    if (
        parsed_url.scheme != "https"
        or parsed_url.hostname not in {"remotive.com", "www.remotive.com"}
        or parsed_url.username
        or parsed_url.password
    ):
        raise ValueError("url must be an HTTPS Remotive listing URL")

    description = data.get("description", "")
    if not isinstance(description, str):
        raise ValueError("description must be a string")
    job_type = data.get("job_type")
    category = data.get("category")
    candidate_location = data.get("candidate_required_location")
    salary = data.get("salary")
    publication_date = data.get("publication_date")
    for field_name, field_value in (
        ("job_type", job_type),
        ("category", category),
        ("candidate_required_location", candidate_location),
        ("salary", salary),
        ("publication_date", publication_date),
    ):
        if field_value is not None and not isinstance(field_value, str):
            raise ValueError(f"{field_name} must be a string or null")

    return RemoteJob(
        job_id=str(job_id),
        title=title.strip(),
        company=company.strip(),
        url=url,
        category=category,
        job_type=job_type,
        candidate_location=candidate_location,
        salary=salary,
        publication_date=publication_date,
        fetched_at=fetched_at,
        description_text=_plain_text(description),
    )


def _plain_text(value: str) -> str:
    text = " ".join(unescape(_TAG_PATTERN.sub(" ", value)).split())
    return _SPACE_BEFORE_PUNCTUATION.sub(r"\1", text)[:20_000]


def _publication_sort_key(job: RemoteJob) -> tuple[bool, datetime]:
    if job.publication_date is None:
        return False, datetime.min.replace(tzinfo=timezone.utc)
    try:
        published = datetime.fromisoformat(job.publication_date.replace("Z", "+00:00"))
    except ValueError:
        return False, datetime.min.replace(tzinfo=timezone.utc)
    if published.tzinfo is None:
        published = published.replace(tzinfo=timezone.utc)
    return True, published.astimezone(timezone.utc)
