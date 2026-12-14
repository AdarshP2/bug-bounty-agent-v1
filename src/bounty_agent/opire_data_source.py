"""Read-only access to the public Opire rewards feed."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from typing import Any

from .cache import ttl_cache
from .models import Reward


OPIRE_REWARDS_URL = "https://api.opire.dev/rewards"
REQUEST_TIMEOUT_SECONDS = 20
OPIRE_CACHE_TTL_SECONDS = 300
MAX_RESULTS = 100


@dataclass(frozen=True)
class OpireReward:
    reward_id: str
    title: str
    url: str
    project: str | None
    created_at: str
    fetched_at: str
    reported_reward: Reward | None
    languages: tuple[str, ...]
    claimer_count: int | None
    trying_count: int | None


class OpireFetchError(RuntimeError):
    """Raised when the Opire feed cannot be fetched or normalized."""


def fetch_opire_rewards(
    limit: int = 25,
    language: str | None = None,
) -> list[OpireReward]:
    """Fetch and deterministically sort public Opire rewards for review."""
    if isinstance(limit, bool) or not 1 <= limit <= MAX_RESULTS:
        raise ValueError(f"limit must be between 1 and {MAX_RESULTS}")
    if language is not None and not language.strip():
        raise ValueError("language must not be empty")

    rewards = _load_opire_rewards()
    if language is not None:
        normalized_language = language.strip().casefold()
        rewards = [
            reward
            for reward in rewards
            if normalized_language in {item.casefold() for item in reward.languages}
        ]
    return sorted(rewards, key=_sort_key)[:limit]


@ttl_cache(ttl_seconds=OPIRE_CACHE_TTL_SECONDS, max_entries=1)
def _load_opire_rewards() -> list[OpireReward]:
    request = Request(
        OPIRE_REWARDS_URL,
        headers={
            "Accept": "application/json",
            "User-Agent": "bug-bounty-agent/0.1.0",
        },
    )
    try:
        # The endpoint is a fixed HTTPS URL; no caller-supplied URL is accepted.
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:  # nosec B310
            payload = json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise OpireFetchError(f"Could not fetch a valid Opire rewards response: {error}") from error

    fetched_at = _format_timestamp(datetime.now(timezone.utc))
    return _normalize_rewards(payload, fetched_at)


def _normalize_rewards(payload: Any, fetched_at: str) -> list[OpireReward]:
    if not isinstance(payload, list):
        raise OpireFetchError("Opire returned an unexpected response; expected a JSON list")

    rewards = []
    for index, item in enumerate(payload):
        if not isinstance(item, dict):
            raise OpireFetchError(f"Opire reward at index {index} is not an object")
        try:
            rewards.append(_normalize_reward(item, fetched_at))
        except (TypeError, ValueError) as error:
            raise OpireFetchError(f"Invalid Opire reward at index {index}: {error}") from error
    return rewards


def _normalize_reward(data: dict[str, Any], fetched_at: str) -> OpireReward:
    reward_id = data.get("id")
    title = data.get("title")
    url = data.get("url")
    if not isinstance(reward_id, str) or not reward_id:
        raise ValueError("id must be a non-empty string")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title must be a non-empty string")
    if not isinstance(url, str):
        raise ValueError("url must be a string")
    parsed_url = urlsplit(url)
    if (
        parsed_url.scheme != "https"
        or not parsed_url.hostname
        or parsed_url.username
        or parsed_url.password
    ):
        raise ValueError("url must be an absolute HTTPS URL")

    created_at = _parse_timestamp(data.get("createdAt"))
    reported_reward = _parse_reward(data.get("pendingPrice"))
    languages = data.get("programmingLanguages", [])
    if not isinstance(languages, list) or any(not isinstance(item, str) for item in languages):
        raise ValueError("programmingLanguages must be a list of strings")

    return OpireReward(
        reward_id=reward_id,
        title=title,
        url=url,
        project=_project_name(data),
        created_at=_format_timestamp(created_at),
        fetched_at=fetched_at,
        reported_reward=reported_reward,
        languages=tuple(languages),
        claimer_count=_user_count(data, "claimerUsers"),
        trying_count=_user_count(data, "tryingUsers"),
    )


def _parse_timestamp(value: Any) -> datetime:
    if isinstance(value, bool):
        raise ValueError("createdAt must be a timestamp")
    try:
        if isinstance(value, (int, float)):
            parsed = datetime.fromtimestamp(value / 1000, tz=timezone.utc)
        elif isinstance(value, str):
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                raise ValueError("createdAt string must include a timezone")
            parsed = parsed.astimezone(timezone.utc)
        else:
            raise ValueError("createdAt must be a millisecond timestamp or ISO-8601 string")
    except (OverflowError, OSError, ValueError) as error:
        raise ValueError(f"createdAt is invalid: {error}") from error
    return parsed


def _parse_reward(value: Any) -> Reward | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("pendingPrice must be an object or null")
    amount = value.get("value")
    unit = value.get("unit")
    if isinstance(amount, bool) or not isinstance(amount, (int, float)):
        raise ValueError("pendingPrice.value must be numeric")
    if not isinstance(unit, str) or not unit:
        raise ValueError("pendingPrice.unit must be a non-empty string")
    try:
        decimal_amount = Decimal(str(amount))
    except InvalidOperation as error:
        raise ValueError("pendingPrice.value must be finite") from error
    if not decimal_amount.is_finite() or decimal_amount < 0:
        raise ValueError("pendingPrice.value must be finite and non-negative")
    if unit == "USD_CENT":
        return Reward(value=float(decimal_amount / 100), currency="USD")
    return Reward(value=amount, currency=unit)


def _project_name(data: dict[str, Any]) -> str | None:
    for key in ("project", "organization"):
        value = data.get(key)
        if value is None:
            continue
        if not isinstance(value, dict):
            raise ValueError(f"{key} must be an object or null")
        name = value.get("name")
        if name is not None and not isinstance(name, str):
            raise ValueError(f"{key}.name must be a string")
        if name:
            return name
    return None


def _user_count(data: dict[str, Any], key: str) -> int | None:
    users = data.get(key)
    if users is None:
        return None
    if not isinstance(users, list):
        raise ValueError(f"{key} must be a list or null")
    return len(users)


def _format_timestamp(value: datetime) -> str:
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def _sort_key(reward: OpireReward) -> tuple[bool, Decimal, float, str, str]:
    amount = reward.reported_reward
    if amount is not None and amount.currency == "USD":
        has_usd_amount = True
        usd_amount = Decimal(str(amount.value))
    else:
        has_usd_amount = False
        usd_amount = Decimal(0)
    return (
        not has_usd_amount,
        -usd_amount,
        -datetime.fromisoformat(reward.created_at.replace("Z", "+00:00")).timestamp(),
        reward.title.casefold(),
        reward.reward_id,
    )
