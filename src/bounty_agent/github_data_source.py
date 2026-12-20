"""Read-only search for open GitHub issues labelled as bounties."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from .cache import ttl_cache
from .models import GitHubIssue


SEARCH_URL = "https://api.github.com/search/issues"
REQUEST_TIMEOUT_SECONDS = 20
MAX_RESULTS = 100
ISSUE_CACHE_TTL_SECONDS = 180
_REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class GitHubSearchError(RuntimeError):
    """Raised when GitHub issue search fails or returns invalid data."""


@ttl_cache(ttl_seconds=ISSUE_CACHE_TTL_SECONDS)
def fetch_bounty_issues(
    limit: int = 25,
    repository: str | None = None,
) -> list[GitHubIssue]:
    """Fetch recent open issues carrying a bounty label from the public API."""
    if isinstance(limit, bool) or not 1 <= limit <= MAX_RESULTS:
        raise ValueError(f"limit must be between 1 and {MAX_RESULTS}")
    if repository is not None and not _REPOSITORY_PATTERN.fullmatch(repository):
        raise ValueError("repository must be in owner/name format")

    query = "is:issue is:open label:bounty"
    if repository:
        query += f" repo:{repository}"
    url = f"{SEARCH_URL}?{urlencode({'q': query, 'sort': 'created', 'order': 'desc', 'per_page': limit})}"
    request = Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "bug-bounty-agent/0.1.0",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        # The endpoint is fixed to api.github.com; caller input only becomes query parameters.
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:  # nosec B310
            payload = json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise GitHubSearchError(f"Could not fetch valid GitHub issue search results: {error}") from error

    if (
        not isinstance(payload, dict)
        or not isinstance(payload.get("items"), list)
        or isinstance(payload.get("total_count"), bool)
        or not isinstance(payload.get("total_count"), int)
    ):
        raise GitHubSearchError("Unexpected JSON structure in GitHub issue search response")

    issues = []
    fetched_at = datetime.now(timezone.utc).isoformat()
    for item in payload["items"]:
        if not isinstance(item, dict):
            raise GitHubSearchError("GitHub issue search returned a non-object item")
        if "pull_request" in item:
            continue
        issues.append(_normalize_issue(item, fetched_at))
    return issues


def _normalize_issue(data: dict[str, Any], fetched_at: str) -> GitHubIssue:
    issue_id = data.get("id")
    number = data.get("number")
    title = data.get("title")
    body = data.get("body")
    issue_url = data.get("html_url")
    repository_url = data.get("repository_url")
    labels = data.get("labels")

    if (
        isinstance(issue_id, bool)
        or not isinstance(issue_id, int)
        or isinstance(number, bool)
        or not isinstance(number, int)
        or not isinstance(title, str)
        or (body is not None and not isinstance(body, str))
        or not isinstance(issue_url, str)
        or not isinstance(repository_url, str)
        or not isinstance(labels, list)
    ):
        raise GitHubSearchError("GitHub issue search returned an invalid issue record")

    repository_path = urlsplit(repository_url)
    parts = repository_path.path.strip("/").split("/")
    if (
        repository_path.scheme != "https"
        or repository_path.hostname != "api.github.com"
        or len(parts) != 3
        or parts[0] != "repos"
    ):
        raise GitHubSearchError("GitHub issue has an invalid repository URL")

    label_names = []
    for label in labels:
        if not isinstance(label, dict) or not isinstance(label.get("name"), str):
            raise GitHubSearchError("GitHub issue has an invalid label record")
        label_names.append(label["name"])

    return GitHubIssue(
        issue_id=issue_id,
        repository=f"{parts[1]}/{parts[2]}",
        number=number,
        title=title,
        url=issue_url,
        labels=tuple(label_names),
        created_at=data.get("created_at") if isinstance(data.get("created_at"), str) else None,
        updated_at=data.get("updated_at") if isinstance(data.get("updated_at"), str) else None,
        fetched_at=fetched_at,
        body=body,
    )
