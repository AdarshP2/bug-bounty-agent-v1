# Architecture and context handoff

## Goal

Build a personal assistant for finding and managing legitimate paid work,
starting with public bug bounty programs and later adding GitHub and freelance
opportunities. The agent should help the user work under their own identity
with explicit authorization; it must not impersonate the user or silently
submit claims, reports, pull requests, or financial information.

## Existing source project

The sibling `bounty-targets` project is a Ruby crawler and publisher, not the
agent. Its `BountyTargets::CLI` runs platform scanners, writes JSON snapshots
and derived domain lists, then commits and pushes changes to the configured
data repository. The active source adapters are Bugcrowd, HackerOne, Intigriti,
and YesWeHack. Federacy and Hackenproof code exists but is disabled in the
scanner. Its `.env` and SSH publishing credentials are deliberately not part
of this repository.

This project consumes the public output of
[`AdarshP2/bounty-targets-data`](https://github.com/AdarshP2/bounty-targets-data)
at runtime; it does not operate or replace that crawler.

## Initial implementation

`data_source.py` fetches one JSON list per active platform from the upstream
repository's `main/data/` directory. `models.py` converts each entry into a
common `Program` and `Scope` model while preserving the original values that
are useful for later eligibility and reward checks. The CLI currently performs
read-only summaries and listings.

No snapshot is persisted, and there is no authenticated GitHub or platform
client. The data source is dynamic, public discovery metadata: it can be stale,
incomplete, or platform-specific.

## Planned boundaries

1. Add snapshot metadata and optional local caching with clear freshness.
2. Add target matching and rules-aware opportunity filters.
3. Add separate GitHub issue and freelance-marketplace discovery adapters.
4. Add a reviewable work queue and isolated local execution.
5. Add report/PR drafting with explicit user approval for external actions.
6. Track application, triage, reward, and payment status without storing
   unnecessary credentials or personal data.

Before any target testing, verify current program enrollment, explicit
authorization, asset and technique scope, rate limits, disclosure rules, and
the program's safe-harbor terms. Never treat a wildcard domain list as
sufficient authorization. Preserve and check out-of-scope records.

External actions requiring human approval should include at least public
disclosure, issue or bounty claims, report submission, opening a public PR,
account/profile changes, contract acceptance, and payout or tax details.

## Security posture

- Do not commit credentials, cookies, SSH keys, tokens, or `.env` files.
- Keep initial ingestion read-only and unauthenticated.
- Restrict later execution to explicitly authorized repositories and targets.
- Use narrow permissions, action logs, per-task isolation, and a human
  approval boundary before publishing or submitting.
- Avoid destructive, denial-of-service, or privacy-invasive testing.
