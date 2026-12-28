"""Stateless same-origin website and read-only discovery API."""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.applications import Starlette

from .data_source import SnapshotFetchError, fetch_snapshot
from .github_data_source import GitHubSearchError
from .github_workflow import discover_github_bounties
from .himalayas_data_source import HimalayasFetchError, fetch_himalayas_jobs
from .jobs_workflow import JobProfile, discover_remote_jobs
from .models import PLATFORMS, Program, normalize_program
from .opire_data_source import OpireFetchError, fetch_opire_rewards
from .opportunity_feed_cache import OpportunityFeedError, fetch_cached_opportunities
from .opportunity_workflow import match_opportunities
from .location_matching import location_matches
from .remotive_data_source import RemotiveFetchError
from .remotive_feed_cache import PublicFeedCacheError, fetch_cached_remotive_jobs
from .source_catalog import list_sources
from .workflow import discover_opportunities


MAX_BODY_BYTES = 16 * 1024
MAX_RESULTS = 25
MAX_TERMS = 20
MAX_TERM_LENGTH = 80
MAX_REPOSITORY_LENGTH = 120
_REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_WEB_DIR = Path(__file__).with_name("web")


def _error(message: str, status_code: int) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status_code)


async def _parse_payload(request: Request, allowed_fields: set[str]) -> dict[str, Any]:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        raise HTTPException(status_code=415, detail="Send a JSON request.")
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > MAX_BODY_BYTES:
                raise HTTPException(status_code=413, detail="Request body is too large.")
        except ValueError as error:
            raise HTTPException(status_code=400, detail="Invalid request length.") from error

    body = await request.body()
    if len(body) > MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="Request body is too large.")
    try:
        payload = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=400, detail="Request body must be valid JSON.") from error
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Request body must be a JSON object.")
    if payload.keys() - allowed_fields:
        raise HTTPException(status_code=400, detail="Request contains unsupported fields.")
    return payload


def _terms(payload: dict[str, Any], field: str) -> tuple[str, ...]:
    value = payload.get(field, [])
    if not isinstance(value, list) or len(value) > MAX_TERMS:
        raise HTTPException(
            status_code=400,
            detail=f"{field} must be a list of at most {MAX_TERMS} strings.",
        )
    terms = []
    for item in value:
        if not isinstance(item, str) or len(item) > MAX_TERM_LENGTH:
            raise HTTPException(
                status_code=400,
                detail=f"Each {field} entry must be a string of at most {MAX_TERM_LENGTH} characters.",
            )
        normalized = item.strip()
        if normalized:
            terms.append(normalized)
    return tuple(terms)


def _limit(payload: dict[str, Any]) -> int:
    value = payload.get("limit", 10)
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_RESULTS:
        raise HTTPException(
            status_code=400,
            detail=f"limit must be an integer between 1 and {MAX_RESULTS}.",
        )
    return value


def _program_summary(program: Program) -> dict[str, Any]:
    reward = program.max_reward
    return {
        "platform": program.platform,
        "program_id": program.program_id,
        "name": program.name,
        "url": program.url,
        "status": program.status,
        "is_public": program.is_public,
        "offers_bounties": program.offers_bounties,
        "max_reward": (
            {"value": reward.value, "currency": reward.currency} if reward else None
        ),
    }


def _load_programs(platforms: tuple[str, ...]) -> list[Program]:
    with ThreadPoolExecutor(max_workers=len(platforms)) as executor:
        snapshots = executor.map(fetch_snapshot, platforms)
        return [
            normalize_program(platform, record)
            for platform, records in zip(platforms, snapshots)
            for record in records
        ]


async def homepage(_: Request) -> FileResponse:
    return FileResponse(_WEB_DIR / "index.html", media_type="text/html")


async def privacy(_: Request) -> FileResponse:
    return FileResponse(_WEB_DIR / "privacy.html", media_type="text/html")


async def health(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


async def sources(_: Request) -> JSONResponse:
    return JSONResponse({"sources": list_sources()})


async def jobs(request: Request) -> JSONResponse:
    payload = await _parse_payload(
        request,
        {"skills", "sectors", "locations", "job_types", "limit"},
    )
    profile = JobProfile(
        skills=_terms(payload, "skills"),
        sectors=_terms(payload, "sectors"),
        locations=_terms(payload, "locations"),
        job_types=_terms(payload, "job_types"),
    )
    limit = _limit(payload)
    include_india = any(location_matches(term, "India") for term in profile.locations)

    def load_jobs(requested_limit: int):
        jobs = fetch_cached_remotive_jobs(requested_limit)
        if include_india:
            try:
                jobs.extend(fetch_himalayas_jobs(requested_limit, country="India"))
            except HimalayasFetchError:
                pass
        return jobs

    matches = await run_in_threadpool(
        discover_remote_jobs,
        profile,
        limit=limit,
        job_loader=load_jobs,
    )
    return JSONResponse(
        {
            "results": [
                {
                    "title": item.job.title,
                    "company": item.job.company,
                    "url": item.job.url,
                    "source": item.job.source,
                    "source_url": "https://remotive.com",
                    "category": item.job.category,
                    "job_type": item.job.job_type,
                    "candidate_location": item.job.candidate_location,
                    "salary": item.job.salary,
                    "publication_date": item.job.publication_date,
                    "fetched_at": item.job.fetched_at,
                    "fit_score": item.score,
                    "matched_skills": list(item.matched_skills),
                    "evidence": list(item.evidence),
                    "review_notes": list(item.review_notes),
                }
                for item in matches
            ]
        }
    )


async def opportunities(request: Request) -> JSONResponse:
    """Unified product feed across ATS, remote jobs, and future providers."""
    payload = await _parse_payload(
        request,
        {"skills", "sectors", "locations", "job_types", "limit"},
    )
    profile = JobProfile(
        skills=_terms(payload, "skills"),
        sectors=_terms(payload, "sectors"),
        locations=_terms(payload, "locations"),
        job_types=_terms(payload, "job_types"),
    )
    limit = _limit(payload)
    include_india = any(location_matches(term, "India") for term in profile.locations)
    matches = await run_in_threadpool(
        lambda: match_opportunities(
            fetch_cached_opportunities(include_india=include_india), profile, limit=limit
        )
    )
    return JSONResponse(
        {
            "results": [
                {
                    "id": item.opportunity.opportunity_id,
                    "title": item.opportunity.title,
                    "organization": item.opportunity.organization,
                    "url": item.opportunity.url,
                    "source": item.opportunity.source,
                    "attribution": item.opportunity.attribution,
                    "category": item.opportunity.category,
                    "job_type": item.opportunity.job_type,
                    "location": item.opportunity.location,
                    "compensation": item.opportunity.compensation,
                    "published_at": item.opportunity.published_at,
                    "fetched_at": item.opportunity.fetched_at,
                    "trust_score": item.opportunity.trust_score,
                    "fit_score": item.score,
                    "matched_skills": list(item.matched_skills),
                    "evidence": list(item.evidence),
                    "review_notes": list(item.review_notes),
                }
                for item in matches
            ]
        }
    )


async def bounties(request: Request) -> JSONResponse:
    payload = await _parse_payload(request, {"platforms", "limit"})
    selected_platforms = payload.get("platforms", list(PLATFORMS))
    if (
        not isinstance(selected_platforms, list)
        or not selected_platforms
        or len(selected_platforms) > len(PLATFORMS)
        or any(platform not in PLATFORMS for platform in selected_platforms)
    ):
        raise HTTPException(status_code=400, detail="Select one or more supported platforms.")
    limit = _limit(payload)
    results = await run_in_threadpool(
        discover_opportunities,
        tuple(dict.fromkeys(selected_platforms)),
        program_loader=_load_programs,
    )
    return JSONResponse(
        {
            "results": [
                {
                    **_program_summary(item.program),
                    "bounty_evidence": list(item.evidence),
                    "review_notes": list(item.review_notes),
                }
                for item in results[:limit]
            ]
        }
    )


async def github_issues(request: Request) -> JSONResponse:
    payload = await _parse_payload(request, {"repository", "skills", "limit"})
    repository = payload.get("repository")
    if repository is not None and (
        not isinstance(repository, str)
        or len(repository) > MAX_REPOSITORY_LENGTH
        or not _REPOSITORY_PATTERN.fullmatch(repository)
    ):
        raise HTTPException(
            status_code=400,
            detail="repository must use the owner/name format.",
        )
    limit = _limit(payload)
    opportunities = await run_in_threadpool(
        discover_github_bounties,
        limit=limit,
        repository=repository,
        preferred_skills=_terms(payload, "skills") or None,
    )
    return JSONResponse(
        {
            "results": [
                {
                    "repository": item.issue.repository,
                    "number": item.issue.number,
                    "title": item.issue.title,
                    "url": item.issue.url,
                    "labels": list(item.issue.labels),
                    "created_at": item.issue.created_at,
                    "updated_at": item.issue.updated_at,
                    "fetched_at": item.issue.fetched_at,
                    "priority_score": item.priority_score,
                    "freshness_days": item.freshness_days,
                    "matched_skills": list(item.matched_skills),
                    "evidence": list(item.evidence),
                    "review_notes": list(item.review_notes),
                }
                for item in opportunities
            ]
        }
    )


async def opire_rewards(request: Request) -> JSONResponse:
    payload = await _parse_payload(request, {"language", "limit"})
    language = payload.get("language")
    if language is not None and (
        not isinstance(language, str) or len(language) > MAX_TERM_LENGTH
    ):
        raise HTTPException(status_code=400, detail="language must be a short string.")
    if isinstance(language, str):
        language = language.strip()
        if not language:
            raise HTTPException(status_code=400, detail="language must not be empty.")
    limit = _limit(payload)
    rewards = await run_in_threadpool(
        fetch_opire_rewards,
        limit=limit,
        language=language,
    )
    return JSONResponse(
        {
            "results": [
                {
                    "reward_id": item.reward_id,
                    "title": item.title,
                    "project": item.project,
                    "url": item.url,
                    "created_at": item.created_at,
                    "fetched_at": item.fetched_at,
                    "reported_reward": (
                        {
                            "value": item.reported_reward.value,
                            "currency": item.reported_reward.currency,
                        }
                        if item.reported_reward
                        else None
                    ),
                    "languages": list(item.languages),
                    "claimer_count": item.claimer_count,
                    "trying_count": item.trying_count,
                    "review_notes": [
                        "Verify that the current listing is open and claimable.",
                        "A reported reward is not proof of funding, acceptance, or payment.",
                    ],
                }
                for item in rewards
            ]
        }
    )


async def _http_error(_: Request, error: HTTPException) -> JSONResponse:
    return _error(str(error.detail), error.status_code)


async def _upstream_error(_: Request, error: Exception) -> JSONResponse:
    source_names = {
        SnapshotFetchError: "bounty_programs",
        GitHubSearchError: "github_issues",
        OpireFetchError: "opire_rewards",
        RemotiveFetchError: "remote_jobs",
    }
    return JSONResponse(
        {
            "error": "An opportunity source is temporarily unavailable. Please retry later.",
            "source": source_names.get(type(error), "opportunities"),
        },
        status_code=502,
    )


async def _cache_error(_: Request, error: PublicFeedCacheError) -> JSONResponse:
    return JSONResponse(
        {
            "error": "The shared public feed cache is temporarily unavailable.",
            "source": type(error).__name__,
        },
        status_code=503,
    )


class _SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Any) -> Response:
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; base-uri 'none'; object-src 'none'; "
            "frame-ancestors 'none'; form-action 'self'; "
            "script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
        response.headers["Cache-Control"] = "no-store"
        return response


app = Starlette(
    debug=False,
    routes=[
        Route("/", homepage, methods=["GET"]),
        Route("/privacy", privacy, methods=["GET"]),
        Route("/api/health", health, methods=["GET"]),
        Route("/api/sources", sources, methods=["GET"]),
        Route("/api/opportunities", opportunities, methods=["POST"]),
        Route("/api/jobs", jobs, methods=["POST"]),
        Route("/api/bounties", bounties, methods=["POST"]),
        Route("/api/github-issues", github_issues, methods=["POST"]),
        Route("/api/opire-rewards", opire_rewards, methods=["POST"]),
        Mount("/assets", app=StaticFiles(directory=_WEB_DIR / "assets"), name="assets"),
    ],
    middleware=[Middleware(_SecurityHeadersMiddleware)],
    exception_handlers={
        HTTPException: _http_error,
        SnapshotFetchError: _upstream_error,
        GitHubSearchError: _upstream_error,
        OpireFetchError: _upstream_error,
        RemotiveFetchError: _upstream_error,
        OpportunityFeedError: _cache_error,
        PublicFeedCacheError: _cache_error,
    },
)
