"""Normalized, platform-aware records for bounty program snapshots."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


PLATFORMS = ("bugcrowd", "hackerone", "intigriti", "yeswehack")


@dataclass(frozen=True)
class Reward:
    value: int | float
    currency: str | None = None


@dataclass(frozen=True)
class Scope:
    target: str
    asset_type: str | None
    in_scope: bool
    source_data: dict[str, Any]
    eligible_for_submission: bool | None = None
    eligible_for_bounty: bool | None = None
    severity: str | None = None
    reward_tier: str | None = None
    description: str | None = None


@dataclass(frozen=True)
class Program:
    platform: str
    program_id: str
    name: str
    url: str | None
    status: str | None
    is_public: bool | None
    offers_bounties: bool | None
    min_reward: Reward | None
    max_reward: Reward | None
    safe_harbor: str | None
    scopes: tuple[Scope, ...]
    source_data: dict[str, Any]


@dataclass(frozen=True)
class GitHubIssue:
    issue_id: int
    repository: str
    number: int
    title: str
    url: str
    labels: tuple[str, ...]
    created_at: str | None
    updated_at: str | None
    fetched_at: str
    body: str | None = None


def normalize_program(platform: str, data: dict[str, Any]) -> Program:
    """Convert one upstream platform record to the common program shape."""
    if platform not in PLATFORMS:
        raise ValueError(f"Unsupported platform: {platform}")

    targets = data.get("targets")
    if not isinstance(targets, dict):
        raise ValueError(f"{platform} program has no targets object")

    scopes = tuple(
        _normalize_scope(platform, item, in_scope=True)
        for item in _scope_list(targets, "in_scope", platform)
    ) + tuple(
        _normalize_scope(platform, item, in_scope=False)
        for item in _scope_list(targets, "out_of_scope", platform)
    )

    program_id = (
        data.get("id")
        or data.get("handle")
        or data.get("url")
        or data.get("name")
    )
    if program_id is None:
        raise ValueError(f"{platform} program has no usable identifier")

    status = data.get("submission_state") or data.get("status")
    if status is None and data.get("disabled") is True:
        status = "disabled"

    return Program(
        platform=platform,
        program_id=str(program_id),
        name=str(data.get("name") or program_id),
        url=data.get("url"),
        status=status,
        is_public=_optional_bool(
            data.get("confidentiality_level") == "public"
            if "confidentiality_level" in data
            else data.get("public")
        ),
        offers_bounties=_optional_bool(data.get("offers_bounties")),
        min_reward=_reward(data.get("min_bounty")),
        max_reward=_reward(data.get("max_bounty")),
        safe_harbor=data.get("safe_harbor"),
        scopes=scopes,
        source_data=dict(data),
    )


def _scope_list(targets: dict[str, Any], key: str, platform: str) -> list[dict[str, Any]]:
    items = targets.get(key, [])
    if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
        raise ValueError(f"{platform} targets.{key} must be a list of objects")
    return items


def _normalize_scope(platform: str, item: dict[str, Any], *, in_scope: bool) -> Scope:
    if platform == "hackerone":
        target = item.get("asset_identifier")
        asset_type = item.get("asset_type")
        eligible_for_submission = _optional_bool(item.get("eligible_for_submission"))
        eligible_for_bounty = _optional_bool(item.get("eligible_for_bounty"))
        severity = item.get("max_severity")
        description = item.get("instruction")
        reward_tier = None
    elif platform == "intigriti":
        target = item.get("endpoint")
        asset_type = item.get("type")
        eligible_for_submission = None
        eligible_for_bounty = None
        severity = None
        description = item.get("description")
        reward_tier = item.get("impact")
    else:
        target = item.get("target")
        asset_type = item.get("type")
        eligible_for_submission = None
        eligible_for_bounty = None
        severity = item.get("severity")
        description = item.get("instruction")
        reward_tier = item.get("reward")

    if not isinstance(target, str) or not target:
        raise ValueError(f"{platform} scope record has no target")

    return Scope(
        target=target,
        asset_type=asset_type,
        in_scope=in_scope,
        eligible_for_submission=eligible_for_submission,
        eligible_for_bounty=eligible_for_bounty,
        severity=severity,
        reward_tier=reward_tier,
        description=description,
        source_data=dict(item),
    )


def _optional_bool(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _reward(value: Any) -> Reward | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return Reward(value=value)
    if isinstance(value, dict):
        amount = value.get("value")
        if isinstance(amount, bool) or not isinstance(amount, (int, float)):
            return None
        currency = value.get("currency")
        return Reward(value=amount, currency=currency if isinstance(currency, str) else None)
    return None
