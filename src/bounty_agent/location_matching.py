"""Conservative matching for country, region, and remote-work preferences."""

from __future__ import annotations

import re


_ALIASES = {
    "remote": "remote",
    "worldwide": "remote",
    "global": "remote",
    "anywhere": "remote",
    "us": "united states",
    "usa": "united states",
    "u.s.": "united states",
    "uk": "united kingdom",
    "u.k.": "united kingdom",
    "uae": "united arab emirates",
    "in": "india",
}


def _normalise(value: str) -> str:
    value = re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()
    return _ALIASES.get(value, value)


def location_matches(preferred: str, listing: str | None) -> bool:
    """Match a preference without treating ``IN`` or ``US`` as substrings.

    Source location text remains authoritative. This helper only improves
    matching of common aliases and remote/global labels; it is not an
    immigration or work-authorisation decision.
    """
    if not isinstance(preferred, str) or not preferred.strip() or not listing:
        return False
    wanted = _normalise(preferred)
    actual = _normalise(listing)
    if wanted == actual or re.search(rf"(?<![a-z]){re.escape(wanted)}(?![a-z])", actual):
        return True
    if wanted == "remote" and any(token in actual.split() for token in ("remote", "worldwide", "global", "anywhere")):
        return True
    actual_tokens = {_normalise(token) for token in re.split(r"[,;/|()]", listing)}
    return wanted in actual_tokens
