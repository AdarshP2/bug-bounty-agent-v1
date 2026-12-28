"""Read-only adapter for the public Himalayas remote-jobs API."""

from __future__ import annotations

from datetime import datetime, timezone
from html import unescape
import json
import os
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .cache import ttl_cache
from .remotive_data_source import RemoteJob


SEARCH_URL = "https://himalayas.app/jobs/api/search"
_TAG_PATTERN = re.compile(r"<[^>]*>")


class HimalayasFetchError(RuntimeError):
    """Raised when the public Himalayas response is unavailable or malformed."""


@ttl_cache(ttl_seconds=60 * 60, max_entries=3)
def fetch_himalayas_jobs(
    limit: int = 100,
    *,
    country: str | None = None,
    query: str | None = None,
) -> list[RemoteJob]:
    if isinstance(limit, bool) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    params: dict[str, str | int] = {"limit": 20, "page": 1}
    if country:
        params["country"] = country
    if query:
        params["q"] = query
    headers = {"Accept": "application/json", "User-Agent": "open-work-scout/1.0"}
    api_key = os.environ.get("HIMALAYAS_API_KEY")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = Request(f"{SEARCH_URL}?{urlencode(params)}", headers=headers)
    try:
        with urlopen(request, timeout=20) as response:  # nosec B310 - fixed HTTPS API URL
            payload = json.loads(response.read())
    except Exception as error:
        raise HimalayasFetchError("Could not fetch the Himalayas jobs feed") from error
    if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
        raise HimalayasFetchError("Himalayas returned an unexpected jobs response")
    fetched_at = datetime.now(timezone.utc).isoformat()
    jobs = []
    for record in payload["jobs"][:limit]:
        if isinstance(record, dict):
            try:
                jobs.append(_normalize_job(record, fetched_at, country=country))
            except ValueError:
                continue
    return jobs


def _normalize_job(data: dict, fetched_at: str, *, country: str | None) -> RemoteJob:
    job_id = data.get("guid")
    title = data.get("title")
    company = data.get("companyName")
    url = data.get("applicationLink") or data.get("guid")
    if not all(isinstance(value, str) and value.strip() for value in (job_id, title, company, url)):
        raise ValueError("Himalayas record is missing required fields")
    if not url.startswith("https://"):
        raise ValueError("Himalayas application URL must use HTTPS")
    restrictions = data.get("locationRestrictions")
    if not isinstance(restrictions, list):
        restrictions = []
    names = [item.strip() for item in restrictions if isinstance(item, str) and item.strip()]
    if country:
        location = f"{country} / remote"
    elif not names:
        location = "Worldwide / remote"
    else:
        location = "Remote: " + ", ".join(names[:8])
    published = _epoch_to_iso(data.get("pubDate"))
    salary = _salary(data)
    employment_type = data.get("employmentType")
    categories = data.get("parentCategories") or data.get("categories") or []
    category = categories[0] if isinstance(categories, list) and categories and isinstance(categories[0], str) else None
    description = data.get("description") or data.get("excerpt") or ""
    if not isinstance(description, str):
        description = ""
    return RemoteJob(
        job_id=f"himalayas:{job_id}",
        title=title.strip(),
        company=company.strip(),
        url=url,
        source="Himalayas",
        category=category,
        job_type=employment_type.strip() if isinstance(employment_type, str) else None,
        candidate_location=location,
        salary=salary,
        publication_date=published,
        fetched_at=fetched_at,
        description_text=_plain_text(description),
    )


def _epoch_to_iso(value: object) -> str | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    return value if isinstance(value, str) else None


def _salary(data: dict) -> str | None:
    minimum, maximum = data.get("minSalary"), data.get("maxSalary")
    currency, period = data.get("currency"), data.get("salaryPeriod")
    if not isinstance(minimum, (int, float)) or isinstance(minimum, bool):
        return None
    value = f"{minimum:g}" if minimum == maximum else f"{minimum:g}-{maximum:g}"
    return " ".join(part for part in (value, currency, f"/{period}" if isinstance(period, str) else None) if part)


def _plain_text(value: str) -> str:
    return " ".join(unescape(_TAG_PATTERN.sub(" ", value)).split())[:20_000]
