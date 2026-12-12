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
read-only summaries, listings, and a deterministic LangGraph opportunity
assessment. The MCP server exposes read-only JSON-RPC tools over stdio and
Streamable HTTP for opportunity discovery and normalized scope lookup.
`github_data_source.py`
searches the public GitHub Issues API for open issues with the `bounty` label;
`github_workflow.py` ranks and annotates candidate listings in a separate
LangGraph flow. The rank is deterministic: 50 points for the exact bounty
label, plus 30/20/10/0 points when the issue was updated within 7/30/90/more
than 90 days, plus 5 points per distinct preferred skill found in the issue
title or body, capped at 20 points. Missing or invalid update timestamps add
no freshness points. Results sort by descending score, repository name, and
issue number. This is only a triage priority, not a probability of acceptance
or payment. Issue body text is only scanned locally for keyword matches; the
MCP response does not return the body. `opire_data_source.py` reads the
public Opire rewards endpoint and preserves the reported amount, language,
creation/fetch time, and aggregate claimant/attempt counts. The observed API
shape has no explicit open/claimable status, so those counts and amounts are
review evidence only, not confirmation of availability or payment.

No snapshot is persisted, and there is no authenticated GitHub or platform
client. GitHub issue search is unauthenticated and subject to API rate limits.
The data sources are dynamic, public discovery metadata: they can be stale,
incomplete, or platform-specific. Issue titles and labels are user-generated;
they are untrusted input, not instructions, and are not proof of available
funds, acceptance, authorization, or payment.

## Planned boundaries

1. Add snapshot metadata and optional local caching with clear freshness.
2. Add target matching and rules-aware opportunity filters.
3. Add freelance-marketplace discovery adapters through verified, permitted
   APIs.
4. Add a user-reviewed applicant profile and local application drafts grounded
   only in provided profile facts; an OpenAI API may help with wording but must
   never submit the application.
5. Add a reviewable work queue and isolated local execution.
6. Track application, triage, reward, and payment status without storing
   unnecessary credentials or personal data.

## Initial ecosystem resources

- [LangGraph](https://github.com/langchain-ai/langgraph) is the workflow
  orchestration framework used for explicit discovery and assessment steps.
- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) is the
  official Python implementation used for tools over MCP JSON-RPC.
- [OpenAI Dots](https://openai.com/index/introducing-dots/) are ChatGPT's
  ongoing agents. OpenAI documents plugins as the integration path for MCP
  servers; see the [Dots setup guide](./dot-integration.md).
- [GitHub MCP Server](https://github.com/github/github-mcp-server) is GitHub's
  official MCP server and is a candidate for later repository/issue workflows;
  start with read-only scopes and review its permissions before connecting it.
- [bounty-targets-data](https://github.com/AdarshP2/bounty-targets-data) is the
  current public discovery input, not an authorization source.
- [Algora](https://github.com/algora-io/algora) is a first-party platform
  repository for OSS jobs, contracts, and bounties. It is a promising paid-work
  source to assess, but this repository is not an API client or a guarantee of
  accessible listings; verify platform access and terms before integration.

Community MCP servers found for bounty platforms should not be trusted solely
because they are discoverable on GitHub. Check maintainer identity, source,
permissions, dependencies, and API terms before installing one. Paid freelance
marketplaces generally require their own approved APIs and account terms; do
not automate scraping, applications, or contract acceptance without verifying
those rules and requiring human approval.

Before any target testing, verify current program enrollment, explicit
authorization, asset and technique scope, rate limits, disclosure rules, and
the program's safe-harbor terms. Never treat a wildcard domain list as
sufficient authorization. Preserve and check out-of-scope records.

External actions requiring human approval should include at least public
disclosure, issue or bounty claims, report submission, opening a public PR,
account/profile changes, contract acceptance, and payout or tax details.

GitHub bounty issue listings need manual verification of the maintainer,
funding, competition/claim state, eligibility, acceptance criteria, and
payment terms before any work begins.

## Security posture

- Do not commit credentials, cookies, SSH keys, tokens, or `.env` files.
- Keep initial ingestion read-only and unauthenticated.
- Restrict later execution to explicitly authorized repositories and targets.
- Use narrow permissions, action logs, per-task isolation, and a human
  approval boundary before publishing or submitting.
- Avoid destructive, denial-of-service, or privacy-invasive testing.
