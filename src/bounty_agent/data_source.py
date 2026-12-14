"""Read-only runtime access to bounty-targets-data snapshots."""

from __future__ import annotations

import json
from urllib.error import URLError
from urllib.request import Request, urlopen
from typing import Any

from .cache import ttl_cache
from .models import PLATFORMS, Program, normalize_program


BASE_URL = "https://raw.githubusercontent.com/AdarshP2/bounty-targets-data/main/data"
REQUEST_TIMEOUT_SECONDS = 30
SNAPSHOT_CACHE_TTL_SECONDS = 900


class SnapshotFetchError(RuntimeError):
    """Raised when an upstream snapshot cannot be fetched or decoded."""


@ttl_cache(ttl_seconds=SNAPSHOT_CACHE_TTL_SECONDS, max_entries=len(PLATFORMS))
def fetch_snapshot(platform: str) -> list[dict[str, Any]]:
    if platform not in PLATFORMS:
        raise ValueError(f"Unsupported platform: {platform}")

    url = f"{BASE_URL}/{platform}_data.json"
    request = Request(url, headers={"User-Agent": "bug-bounty-agent/0.1.0"})
    try:
        # The URL is built only from the fixed platform allowlist and HTTPS base.
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:  # nosec B310
            payload = json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise SnapshotFetchError(f"Could not fetch valid {platform} snapshot from {url}: {error}") from error

    if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
        raise SnapshotFetchError(f"Unexpected JSON structure in {platform} snapshot from {url}")
    return payload


def fetch_programs(platforms: tuple[str, ...] = PLATFORMS) -> list[Program]:
    programs = []
    for platform in platforms:
        programs.extend(normalize_program(platform, item) for item in fetch_snapshot(platform))
    return programs
