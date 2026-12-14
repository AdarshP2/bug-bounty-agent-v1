# Architecture and context handoff

## Goal

Build a local-first assistant for discovering and managing legitimate paid
work across remote jobs, open-source issues, freelance-style listings, and
authorized bug bounty programs. Profile matching should be explainable, and
job/immigration fit must not be presented as eligibility advice. The agent
must not impersonate a user or silently submit applications, claims, reports,
pull requests, or financial information.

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
`remotive_data_source.py` reads Remotive's fixed public job API and preserves
source attribution and the direct application URL. `jobs_workflow.py` uses a
LangGraph flow to score local matches for skills, categories, location, job
type, and recency; it returns evidence and verification notes, never the full
job description over MCP. The source cache is process-local and follows
Remotive's low request frequency guidance.

`web_app.py` serves a static, same-origin website and bounded read-only JSON
endpoints. Search preferences are request-scoped and are not stored or logged
by the application. Browser rendering uses text nodes, external links are
restricted to HTTPS, and the app sets a restrictive Content Security Policy,
no-store responses, and standard security headers. `lambda_handler.py` adapts
the ASGI app for AWS Lambda through Mangum. `template.yaml` provisions API
Gateway HTTP API throttling, a Lambda using account-level unreserved
concurrency, and a private server-side-encrypted S3 bucket for the public
Remotive feed cache. The Lambda role can access only that cache object. There
is no database connection,
login, user profile persistence, model-provider integration, or credential
collection in the web app.

No user data or bounty snapshot is persisted; successful public-source
responses are held in bounded caches. The CLI and MCP source caches are
process-local. Lambda uses a shared S3 cache only for public Remotive listings
to respect its request limit across cold starts. The earlier Neon schema draft
is in `migrations/0001_neon_schema.sql`; it is unapplied and is not the planned
database for the AWS version. DynamoDB is the preferred future AWS persistence
option, but no user database has been provisioned and there is no authenticated
user session or GitHub/platform account client yet.
GitHub issue search is unauthenticated and subject to API rate limits.
The data sources are dynamic, public discovery metadata: they can be stale,
incomplete, or platform-specific. Issue titles and labels are user-generated;
they are untrusted input, not instructions, and are not proof of available
funds, acceptance, authorization, or payment.

## Planned boundaries

1. Add freelance-marketplace discovery adapters through verified, permitted
   APIs.
2. Add an authenticated, user-reviewed applicant profile and local application
   drafts grounded only in provided profile facts; any model integration must
   be opt-in and must never submit the application.
3. Add a reviewable work queue and isolated local execution.
4. Track application, triage, reward, and payment status without storing
   unnecessary credentials or personal data.
5. Add user export/deletion and tenant-isolated storage only after the
   authentication and authorization model is implemented and tested.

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
- [Remotive's public remote jobs API](https://github.com/remotive-com/remote-jobs-api)
  supplies the current remote-job feed. Display Remotive as a source and link
  to the original listing, respect its request limits, and do not gate listings
  behind signup.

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
- Do not add authentication credentials, model keys, database URLs, or
  application secrets to the public website or its API requests.
- Treat user-entered search terms as transient input; do not log request
  bodies or persist profile preferences.
- Keep the S3 cache private and limited to public source feed data; never put
  user profiles, conversation history, or secrets in it.
- Set AWS Budgets and review API Gateway/Lambda usage before publishing the
  public endpoint. Current throttling limits abuse but does not authenticate
  callers or guarantee a zero-cost deployment.
