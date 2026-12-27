"""Deterministic LangGraph matching for public job listings."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import re
from typing import Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from .remotive_data_source import RemoteJob, fetch_remotive_jobs
from .location_matching import location_matches


DEFAULT_JOB_FEED_LIMIT = 100
DEFAULT_MATCH_LIMIT = 25
MAX_MATCH_LIMIT = 100


@dataclass(frozen=True)
class JobProfile:
    skills: tuple[str, ...] = ()
    sectors: tuple[str, ...] = ()
    locations: tuple[str, ...] = ()
    job_types: tuple[str, ...] = ()


@dataclass(frozen=True)
class JobMatch:
    job: RemoteJob
    score: int
    matched_skills: tuple[str, ...]
    evidence: tuple[str, ...]
    review_notes: tuple[str, ...]


class JobDiscoveryState(TypedDict, total=False):
    profile: JobProfile
    as_of: str
    limit: int
    jobs: list[RemoteJob]
    matches: list[JobMatch]


JobLoader = Callable[[int], list[RemoteJob]]


def _terms(values: tuple[str, ...]) -> tuple[str, ...]:
    result = []
    seen = set()
    for value in values:
        normalized = value.strip()
        folded = normalized.casefold()
        if normalized and folded not in seen:
            seen.add(folded)
            result.append(normalized)
    return tuple(result)


def _contains_term(text: str, term: str) -> bool:
    pattern = rf"(?<!\w){re.escape(term)}(?!\w)"
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def _parse_timestamp(value: str | None) -> datetime | None:
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _assess_job(job: RemoteJob, profile: JobProfile, as_of: datetime) -> JobMatch:
    search_text = f"{job.title}\n{job.category or ''}\n{job.description_text}"[:20_000]
    matched_skills = tuple(
        skill for skill in _terms(profile.skills) if _contains_term(search_text, skill)
    )
    skill_points = min(40, len(matched_skills) * 10)
    evidence = [f"Listing mentions preferred skill: {skill}" for skill in matched_skills]
    score = skill_points

    if profile.sectors and job.category:
        if any(_contains_term(job.category, sector) for sector in _terms(profile.sectors)):
            score += 20
            evidence.append(f"Listing category matches a preferred sector: {job.category}")

    if profile.locations and job.candidate_location:
        if any(location_matches(location, job.candidate_location) for location in _terms(profile.locations)):
            score += 20
            evidence.append(
                f"Candidate location includes a preferred location: {job.candidate_location}"
            )

    if profile.job_types and job.job_type:
        if any(
            job_type.casefold() == job.job_type.casefold()
            for job_type in _terms(profile.job_types)
        ):
            score += 10
            evidence.append(f"Listing job type matches preference: {job.job_type}")

    published_at = _parse_timestamp(job.publication_date)
    if published_at is not None:
        age = as_of - published_at
        if age.total_seconds() >= 0:
            if age.days <= 7:
                score += 10
                evidence.append("Listing published within the last 7 days")
            elif age.days <= 30:
                score += 5
                evidence.append("Listing published within the last 30 days")

    review_notes = [
        "Fit score is a deterministic shortlist aid, not a hiring probability.",
        "Verify the role is still open, the employer is legitimate, and application details on the source page.",
        "Visa sponsorship, work authorization, and student-work eligibility are not verified by this feed.",
        "Salary and job type may be missing or employer-reported; verify before applying.",
        f"Source: {job.source}; apply through the original listing: {job.url}",
    ]
    if profile.locations and not job.candidate_location:
        review_notes.append("Candidate location restrictions are not provided in this listing.")

    return JobMatch(
        job=job,
        score=score,
        matched_skills=matched_skills,
        evidence=tuple(evidence),
        review_notes=tuple(review_notes),
    )


def _build_graph(job_loader: JobLoader):
    def load_jobs(state: JobDiscoveryState) -> dict[str, list[RemoteJob]]:
        requested_limit = state.get("limit", DEFAULT_MATCH_LIMIT)
        return {
            "jobs": job_loader(max(DEFAULT_JOB_FEED_LIMIT, requested_limit))
        }

    def assess_jobs(state: JobDiscoveryState) -> dict[str, list[JobMatch]]:
        as_of = _parse_timestamp(state.get("as_of"))
        if as_of is None:
            raise ValueError("as_of must be a timezone-aware ISO-8601 timestamp")
        profile = state.get("profile", JobProfile())
        matches = [
            _assess_job(job, profile, as_of)
            for job in state.get("jobs", [])
        ]
        matches.sort(
            key=lambda match: (
                -match.score,
                match.job.company.casefold(),
                match.job.title.casefold(),
                match.job.job_id,
            )
        )
        return {"matches": matches[: state.get("limit", DEFAULT_MATCH_LIMIT)]}

    graph = StateGraph(JobDiscoveryState)
    graph.add_node("load_jobs", load_jobs)
    graph.add_node("assess_jobs", assess_jobs)
    graph.add_edge(START, "load_jobs")
    graph.add_edge("load_jobs", "assess_jobs")
    graph.add_edge("assess_jobs", END)
    return graph.compile()


def discover_remote_jobs(
    profile: JobProfile | None = None,
    *,
    limit: int = DEFAULT_MATCH_LIMIT,
    job_loader: JobLoader = fetch_remotive_jobs,
    as_of: datetime | None = None,
) -> list[JobMatch]:
    """Fetch and rank public remote roles with explainable profile matches."""
    if isinstance(limit, bool) or not 1 <= limit <= MAX_MATCH_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_MATCH_LIMIT}")
    assessment_time = as_of or datetime.now(timezone.utc)
    if assessment_time.tzinfo is None:
        raise ValueError("as_of must be timezone-aware")
    state = _build_graph(job_loader).invoke(
        {
            "profile": profile or JobProfile(),
            "as_of": assessment_time.astimezone(timezone.utc).isoformat(),
            "limit": limit,
        }
    )
    return state.get("matches", [])
