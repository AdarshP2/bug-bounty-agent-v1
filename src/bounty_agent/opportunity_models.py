"""Provider-neutral opportunity records used by the product feed."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Opportunity:
    """A safe, compact representation of a public opportunity.

    Raw provider payloads are intentionally not part of this object.  Ingestion
    may retain raw data in a private cache, but the public API exposes only the
    fields needed for discovery and attribution.
    """

    opportunity_id: str
    title: str
    organization: str
    url: str
    source: str
    category: str | None
    job_type: str | None
    location: str | None
    compensation: str | None
    published_at: str | None
    fetched_at: str
    skills: tuple[str, ...] = ()
    attribution: str | None = None
    trust_score: int = 50
    beginner_friendly: bool | None = None
    description_text: str = ""


def normalize_ats_job(data: dict[str, Any], *, fetched_at: str, source: str = "ATS Scrapers") -> Opportunity:
    """Normalize one ATS Scrapers/schema.org-style row.

    The adapter accepts common aliases because ATS providers do not share one
    schema. It never accepts caller-supplied non-HTTPS application URLs.
    """
    if not isinstance(data, dict):
        raise ValueError("ATS job must be an object")

    identifier = data.get("global_id") or data.get("id") or data.get("job_id") or data.get("uid") or data.get("apply_url") or data.get("url")
    title = data.get("title") or data.get("name")
    organization = data.get("company") or data.get("company_name") or data.get("organization")
    url = data.get("apply_url") or data.get("application_url") or data.get("url")
    if not identifier or not isinstance(identifier, (str, int)) or isinstance(identifier, bool):
        raise ValueError("ATS job has no usable identifier")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("ATS job title must be a non-empty string")
    if not isinstance(organization, str) or not organization.strip():
        raise ValueError("ATS job organization must be a non-empty string")
    if not isinstance(url, str) or not _safe_https_url(url):
        raise ValueError("ATS job URL must be an HTTPS URL without credentials")

    description = data.get("description") or data.get("description_text") or ""
    if not isinstance(description, str):
        description = ""
    skills = _strings(data.get("skills") or data.get("skill_requirements") or data.get("tags") or data.get("keywords"))
    category = _first_string(data.get("job_category"), data.get("category"), data.get("department"), data.get("team"))
    job_type = _first_string(data.get("employment_type"), data.get("job_type"), data.get("type"))
    location = _first_string(data.get("location"), data.get("candidate_location"), data.get("workplace_type"))
    compensation = _compensation(data)
    published_at = _first_string(data.get("posted_at"), data.get("published_at"), data.get("published_date"), data.get("date_posted"))
    beginner_friendly = data.get("beginner_friendly") if isinstance(data.get("beginner_friendly"), bool) else None
    return Opportunity(
        opportunity_id=f"{source.casefold().replace(' ', '-')}:{identifier}",
        title=title.strip(),
        organization=organization.strip(),
        url=url,
        source=source,
        category=category,
        job_type=job_type,
        location=location,
        compensation=compensation,
        published_at=published_at,
        fetched_at=fetched_at,
        skills=skills,
        attribution=_first_string(data.get("attribution"), data.get("source"), source),
        trust_score=_trust_score(url, data),
        beginner_friendly=beginner_friendly,
        description_text=" ".join(description.split())[:20_000],
    )


def _safe_https_url(value: str) -> bool:
    parsed = urlsplit(value.strip())
    return parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username and not parsed.password


def _first_string(*values: Any) -> str | None:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _strings(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        value = [part.strip() for part in value.split(",")]
    if not isinstance(value, (list, tuple)):
        return ()
    result: list[str] = []
    seen: set[str] = set()
    for item in value:
        if isinstance(item, dict):
            item = item.get("label") or item.get("name")
        if isinstance(item, str) and item.strip() and item.casefold() not in seen:
            result.append(item.strip())
            seen.add(item.casefold())
    return tuple(result[:50])


def _compensation(data: dict[str, Any]) -> str | None:
    direct = _first_string(data.get("salary_summary"), data.get("salary"), data.get("compensation"), data.get("pay"))
    if direct:
        return direct
    minimum = data.get("salary_min") or data.get("min_salary")
    maximum = data.get("salary_max") or data.get("max_salary")
    currency = _first_string(data.get("currency"), data.get("salary_currency"))
    if isinstance(minimum, (int, float)) and not isinstance(minimum, bool):
        if isinstance(maximum, (int, float)) and not isinstance(maximum, bool):
            return f"{minimum:g}-{maximum:g}{(' ' + currency) if currency else ''}"
        return f"{minimum:g}+{(' ' + currency) if currency else ''}".strip()
    return None


def _trust_score(url: str, data: dict[str, Any]) -> int:
    score = 60
    if urlsplit(url).hostname and "jobs." in (urlsplit(url).hostname or ""):
        score += 10
    if data.get("company") or data.get("company_name"):
        score += 10
    if data.get("published_at") or data.get("date_posted"):
        score += 10
    return min(score, 100)
