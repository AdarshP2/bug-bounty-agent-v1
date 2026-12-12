"""LangGraph workflow for reviewing GitHub bounty issue listings."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import re
from typing import Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from .github_data_source import fetch_bounty_issues
from .models import GitHubIssue


DEFAULT_PREFERRED_SKILLS = (
    "LangChain",
    "LangGraph",
    "Python",
    "FastAPI",
    "backend",
    "AI agent",
    "LLM",
    "generative AI",
    "machine learning",
    "MCP",
)


@dataclass(frozen=True)
class GitHubIssueOpportunity:
    issue: GitHubIssue
    priority_score: int
    freshness_days: int | None
    matched_skills: tuple[str, ...]
    evidence: tuple[str, ...]
    review_notes: tuple[str, ...]


class GitHubDiscoveryState(TypedDict, total=False):
    limit: int
    repository: str | None
    as_of: str
    preferred_skills: tuple[str, ...]
    issues: list[GitHubIssue]
    opportunities: list[GitHubIssueOpportunity]


IssueLoader = Callable[[int, str | None], list[GitHubIssue]]


def _parse_timestamp(value: str | None) -> datetime | None:
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def _matched_skills(issue: GitHubIssue, preferred_skills: tuple[str, ...]) -> tuple[str, ...]:
    searchable_text = f"{issue.title}\n{issue.body or ''}"[:20_000]
    matches = []
    seen = set()
    for skill in preferred_skills:
        normalized = skill.strip()
        folded = normalized.casefold()
        if not normalized or folded in seen:
            continue
        seen.add(folded)
        pattern = rf"(?<!\w){re.escape(normalized)}(?!\w)"
        if re.search(pattern, searchable_text, flags=re.IGNORECASE):
            matches.append(normalized)
    return tuple(matches)


def _build_graph(issue_loader: IssueLoader):
    def load_issues(state: GitHubDiscoveryState) -> dict[str, list[GitHubIssue]]:
        return {
            "issues": issue_loader(
                state.get("limit", 25),
                state.get("repository"),
            )
        }

    def assess_issues(
        state: GitHubDiscoveryState,
    ) -> dict[str, list[GitHubIssueOpportunity]]:
        as_of = _parse_timestamp(state.get("as_of"))
        if as_of is None:
            raise ValueError("as_of must be a timezone-aware ISO-8601 timestamp")

        opportunities = []
        for issue in state.get("issues", []):
            bounty_labels = tuple(
                label for label in issue.labels if label.casefold() == "bounty"
            )
            if not bounty_labels:
                continue

            updated_at = _parse_timestamp(issue.updated_at)
            freshness_days = (
                max(0, (as_of - updated_at).days) if updated_at is not None else None
            )
            freshness_points = (
                30
                if freshness_days is not None and freshness_days <= 7
                else 20
                if freshness_days is not None and freshness_days <= 30
                else 10
                if freshness_days is not None and freshness_days <= 90
                else 0
            )
            matched_skills = _matched_skills(
                issue,
                state.get("preferred_skills", DEFAULT_PREFERRED_SKILLS),
            )
            skill_points = min(20, len(matched_skills) * 5)
            review_notes = [
                "verify the bounty is funded, available, and not already claimed",
                "review repository terms and acceptance criteria before starting",
                "payment is not verified; confirm payout method and eligibility with the maintainer",
                "priority score reflects label, update freshness, and skill matches; it is not a payout estimate",
            ]
            if freshness_days is None:
                review_notes.append("issue update timestamp is missing or invalid")

            opportunities.append(
                GitHubIssueOpportunity(
                    issue=issue,
                    priority_score=50 + freshness_points + skill_points,
                    freshness_days=freshness_days,
                    matched_skills=matched_skills,
                    evidence=(
                        f"GitHub issue has label: {bounty_labels[0]}",
                        *(
                            f"Listing text mentions preferred skill: {skill}"
                            for skill in matched_skills
                        ),
                    ),
                    review_notes=tuple(review_notes),
                )
            )

        opportunities.sort(
            key=lambda item: (
                -item.priority_score,
                item.issue.repository.casefold(),
                item.issue.number,
            )
        )
        return {"opportunities": opportunities}

    graph = StateGraph(GitHubDiscoveryState)
    graph.add_node("load_issues", load_issues)
    graph.add_node("assess_issues", assess_issues)
    graph.add_edge(START, "load_issues")
    graph.add_edge("load_issues", "assess_issues")
    graph.add_edge("assess_issues", END)
    return graph.compile()


def discover_github_bounties(
    limit: int = 25,
    repository: str | None = None,
    *,
    issue_loader: IssueLoader = fetch_bounty_issues,
    preferred_skills: tuple[str, ...] | None = None,
    as_of: datetime | None = None,
) -> list[GitHubIssueOpportunity]:
    """Rank public bounty-labelled issues without claiming or modifying them."""
    assessment_time = as_of or datetime.now(timezone.utc)
    if assessment_time.tzinfo is None:
        raise ValueError("as_of must be timezone-aware")
    state = _build_graph(issue_loader).invoke(
        {
            "limit": limit,
            "repository": repository,
            "as_of": assessment_time.astimezone(timezone.utc).isoformat(),
            "preferred_skills": (
                preferred_skills
                if preferred_skills is not None
                else DEFAULT_PREFERRED_SKILLS
            ),
        }
    )
    return state.get("opportunities", [])
