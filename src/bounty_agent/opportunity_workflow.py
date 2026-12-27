"""Explainable matching over the provider-neutral opportunity feed."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import re

from .jobs_workflow import JobProfile
from .opportunity_models import Opportunity
from .location_matching import location_matches


@dataclass(frozen=True)
class OpportunityMatch:
    opportunity: Opportunity
    score: int
    matched_skills: tuple[str, ...]
    evidence: tuple[str, ...]
    review_notes: tuple[str, ...]


def match_opportunities(
    opportunities: list[Opportunity],
    profile: JobProfile,
    *,
    limit: int,
    as_of: datetime | None = None,
) -> list[OpportunityMatch]:
    if isinstance(limit, bool) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    now = as_of or datetime.now(timezone.utc)
    matches = [_match(item, profile, now) for item in opportunities]
    matches.sort(key=lambda item: (-item.score, -item.opportunity.trust_score, item.opportunity.title.casefold()))
    return matches[:limit]


def _match(item: Opportunity, profile: JobProfile, as_of: datetime) -> OpportunityMatch:
    text = "\n".join((item.title, item.category or "", item.organization, item.description_text, *item.skills))[:20_000]
    matched = tuple(skill for skill in profile.skills if _contains(text, skill))
    score = min(45, len(matched) * 12)
    evidence = [f"Listing mentions preferred skill: {skill}" for skill in matched]
    if profile.sectors and item.category and any(_contains(item.category, sector) for sector in profile.sectors):
        score += 15
        evidence.append(f"Category matches preferred sector: {item.category}")
    if profile.locations and item.location and any(location_matches(location, item.location) for location in profile.locations):
        score += 15
        evidence.append(f"Location matches preference: {item.location}")
    if profile.job_types and item.job_type and any(job_type.casefold() == item.job_type.casefold() for job_type in profile.job_types):
        score += 10
        evidence.append(f"Work type matches preference: {item.job_type}")
    score += min(15, item.trust_score // 10)
    if item.beginner_friendly:
        score += 5
        evidence.append("Source marks this opportunity as beginner-friendly")
    published = _parse_timestamp(item.published_at)
    if published:
        age_days = max(0, (as_of - published).days)
        if age_days <= 7:
            score += 10
            evidence.append("Published within the last 7 days")
        elif age_days <= 30:
            score += 5
            evidence.append("Published within the last 30 days")
    notes = (
        "This score is a shortlist aid, not a hiring or income prediction.",
        "Verify the listing, eligibility, compensation, and employer on the original source.",
        f"Source: {item.source}; apply through the original listing: {item.url}",
    )
    return OpportunityMatch(item, min(score, 100), matched, tuple(evidence), notes)


def _contains(text: str, term: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(term.strip())}(?!\w)", text, re.IGNORECASE) is not None


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
