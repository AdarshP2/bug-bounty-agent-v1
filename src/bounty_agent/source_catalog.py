"""Vetted source inventory exposed to the product and documentation.

The website-reader MCP is a page reader, not a license to crawl arbitrary job
boards. This registry keeps source policy explicit and prevents accidental
addition of login-protected or anti-automation sites to the feed.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class SourceSpec:
    source_id: str
    name: str
    kind: str
    access: str
    status: str
    locations: str
    notes: str
    url: str


_SOURCES = (
    SourceSpec(
        "remotive",
        "Remotive",
        "remote jobs API",
        "public API",
        "active",
        "worldwide",
        "Attribution and direct source links required; feed may be delayed.",
        "https://remotive.com/",
    ),
    SourceSpec(
        "himalayas",
        "Himalayas",
        "remote jobs API",
        "free public API",
        "active",
        "country-filtered remote listings",
        "Use the applicationLink unchanged and show Himalayas attribution; India filtering is supported server-side.",
        "https://himalayas.app/api",
    ),
    SourceSpec(
        "ats-scrapers",
        "ATS Scrapers / Stapply dataset",
        "normalized ATS dataset",
        "licensed public snapshot or API",
        "planned",
        "country and remote fields",
        "Covers many ATS and public employment sources; ingest a validated slice, not live user-request scraping.",
        "https://github.com/kalil0321/ats-scrapers",
    ),
    SourceSpec(
        "github-issues",
        "GitHub Issues",
        "open-source work",
        "public API",
        "active",
        "global",
        "Bounty labels are user-generated evidence and require maintainer/payment verification.",
        "https://github.com/",
    ),
    SourceSpec(
        "opire",
        "Opire",
        "open-source rewards",
        "public API",
        "active",
        "global",
        "Reported reward amounts and availability must be verified on the original listing.",
        "https://opire.dev/",
    ),
    SourceSpec(
        "bounty-platforms",
        "Bugcrowd, HackerOne, Intigriti, YesWeHack",
        "authorized bounty programs",
        "public snapshots",
        "active",
        "global",
        "Program rules, authorization, scope, eligibility, and payout terms always require manual review.",
        "https://github.com/AdarshP2/bounty-targets-data",
    ),
    SourceSpec(
        "ats-platforms",
        "Greenhouse, Lever, Ashby, Workday, SmartRecruiters, SuccessFactors",
        "employer career listings",
        "official/public career feeds",
        "planned",
        "employer country and remote fields",
        "Prefer employer career pages and ATS exports; preserve the employer application URL.",
        "https://github.com/kalil0321/ats-scrapers",
    ),
    SourceSpec(
        "public-employment",
        "USAJOBS, EURES, Job Bank Canada, MyCareersFuture",
        "public employment service",
        "public source or approved API",
        "planned",
        "country and regional fields",
        "Useful for accurate country-specific opportunities; each source policy must be checked before ingestion.",
        "https://github.com/kalil0321/ats-scrapers",
    ),
)


def list_sources() -> list[dict[str, str]]:
    """Return a serializable, read-only source catalog for the UI/API."""
    return [asdict(source) for source in _SOURCES]
