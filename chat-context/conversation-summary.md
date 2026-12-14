# Open Work Scout - Conversation Handoff

Last updated: 2026-12-14

This is a project handoff for future coding sessions. It summarizes the user's
goals, decisions, current implementation, known limitations, and safe next
steps. It contains no credentials.

## Product goal and history

The project began as a read-only bug bounty scout using public program data
from `AdarshP2/bounty-targets-data`, LangGraph workflows, and MCP JSON-RPC
tools. The user's broader goal is a useful, public, resume-worthy opportunity
scout for job seekers, freelancers, and international students who may be
struggling to find paid work.

The product is now branded **Open Work Scout**. Its purpose is to help people
find and compare public remote jobs, open-source paid issues, and authorized
bug bounty programs using deterministic, explainable evidence. It must not
promise income, hiring, payment, visa eligibility, or authorization.

The user originally discussed an autonomous agent that could apply, fix code
using GitHub, and manage payments. Those capabilities have deliberately not
been built: account access, applications, claims, target testing, report
submission, GitHub writes, contracts, payments, and payout details remain
human-controlled. The app does not currently integrate an LLM or collect
model-provider keys.

## Implemented capabilities

- Public bounty program snapshots for Bugcrowd, HackerOne, Intigriti, and
  YesWeHack, normalized while preserving scope and reward evidence.
- LangGraph workflows for bounty-program triage, bounty-labelled GitHub issue
  ranking, and deterministic remote-job matching.
- Read-only MCP tools over stdio JSON-RPC and local/hosted Streamable HTTP.
- Public Opire reward feed support; reward availability and payment are
  unverified.
- Public Remotive remote-jobs API support with attribution, direct source
  links, normalized listings, and explainable skill/sector/location/work-type/
  recency matches.
- CLI commands for snapshots, bounty opportunities, GitHub issues, Opire
  rewards, and remote jobs.
- A responsive same-origin website and read-only JSON API in
  `src/bounty_agent/web_app.py`, with static files in
  `src/bounty_agent/web/`.
- AWS Lambda adapter in `src/bounty_agent/lambda_handler.py` using Mangum.
- AWS SAM deployment template in `template.yaml`, build target in `Makefile`,
  and ignored deployment inputs in `.samignore`.
- Private S3 cache for only public Remotive feed data, encrypted at rest and
  restricted to the Lambda's one cache object. Its 12-hour TTL is intended to
  keep normal shared-service refreshes below Remotive's four-requests-per-day
  guidance across Lambda cold starts.
- Local Docker setup for the MCP server with a non-root image and loopback-
  only port binding.
- Bounded in-process public data caches for local CLI/MCP source adapters.

Useful entry points:

- [Project README](../README.md)
- [Architecture](../docs/architecture.md)
- [Data source notes](../docs/data-source.md)
- [Storage and security](../docs/storage-and-security.md)
- [AWS SAM template](../template.yaml)
- [Website API](../src/bounty_agent/web_app.py)
- [MCP server](../src/bounty_agent/mcp_server.py)
- [Job matching workflow](../src/bounty_agent/jobs_workflow.py)
- [Remotive adapter](../src/bounty_agent/remotive_data_source.py)
- [Shared Remotive cache](../src/bounty_agent/remotive_feed_cache.py)

## Privacy and security boundaries

- The website is anonymous, read-only, and intended only for public discovery.
- Search preferences are sent over HTTPS for a request, used in memory, and
  not stored in a user database or written to application logs. The website
  discloses this to users.
- There are no browser fields or API parameters for LLM keys, GitHub tokens,
  database connection strings, or payment credentials. Unknown request fields
  are rejected.
- Do not add credentials to browser code, API requests, logs, source control,
  or this handoff. Never print or inspect the user's `.env`; it is ignored and
  may contain secrets. Compose uses `--env-file /dev/null` in this environment
  to avoid loading it.
- The site uses same-origin requests, a restrictive Content Security Policy,
  no-store responses, security headers, HTTPS-only external links, bounded
  request bodies, input validation, and no CORS allowlist.
- API Gateway is configured with a global 1 request/second rate and burst 4;
  Lambda reserved concurrency is 1. This reduces abuse and feed-refresh risk,
  but does not authenticate users or guarantee zero AWS charges.
- The S3 bucket contains public Remotive listings only. Do not put user
  profiles, conversations, application records, or secrets in this cache.
- Public listing text is untrusted data. A listing is not proof of funding,
  authorization, availability, employment legitimacy, eligibility, or payment.
- The MCP tools remain read-only. Never treat a wildcard scope as
  authorization; verify current program enrollment, rules, target scope, and
  safe-harbor terms before any security testing.

## Database decision

The current public website does not need a user database and has no login,
profile persistence, chat history, or application tracker.

The user suggested DynamoDB. Recommendation: for a future AWS-hosted version
that needs authenticated profiles, conversations, or application tracking,
prefer DynamoDB over adding Neon as a second cloud provider. DynamoDB is a
managed NoSQL key-value/document database, but it does not provide PostgreSQL
row-level security. The backend must derive each tenant key from a verified
identity/session and enforce ownership for every read/write. Add authentication,
consent, export/deletion, and cross-user access tests before persisting private
data. Do not provision an unused DynamoDB table for the current public app.

`migrations/0001_neon_schema.sql` is an earlier, unapplied Neon/Postgres draft.
Its schema declaration typo was corrected, but it has not been applied or
tested against a database. The current AWS direction does not use it; do not
apply it unless the user explicitly changes the database decision.

## AWS deployment status and next steps

The user authorized deployment and acknowledged that AWS charges may apply.
The preferred region is `ap-south-1` (Mumbai). The suggested local AWS CLI
profile name is `work-scout`.

No public service has been deployed. At the last check, this environment had
neither AWS CLI nor AWS SAM CLI installed, and no AWS profile/identity was
configured. Do not request or accept AWS access keys in chat. The user must
create/use an AWS account, enable MFA for root, set a Budget alert, and
configure a least-privilege IAM Identity Center profile. Then:

```sh
aws configure sso --profile work-scout
aws sso login --profile work-scout
aws sts get-caller-identity --profile work-scout
sam build --template-file template.yaml
sam deploy --guided --profile work-scout --region ap-south-1
```

The guided deployment creates a public API Gateway URL, Lambda, and private
S3 cache. Review IAM changes, API throttles, and possible charges before
confirming. After deployment, the CloudFormation output `PublicWebsiteUrl` is
the public URL. AWS costs are not guaranteed to be zero.

The Docker image build was not completed in this environment: pip inside the
Docker build repeatedly stalled while fetching the isolated build requirement
`setuptools>=68` from PyPI, including a host-network retry. This is an
environment/network blocker, not a confirmed source-code failure. The project
tests and local website did pass.

## Validation and worktree notes

Latest verified result before this handoff was **52 tests passed**. Also
verified: JavaScript syntax, Python compilation, `pip check`, `git diff
--check`, TOML parsing, SAM YAML syntax parsing, a local Uvicorn HTTP smoke
test for the homepage/assets/health endpoint, and a Mangum invocation using
an API Gateway-shaped health request. AWS SAM schema validation and a real AWS
deployment have not been run because the SAM CLI/AWS identity are unavailable.

Pylance found no source-code diagnostics after optional AWS dependencies were
installed; it reported only existing unused context-manager arguments in two
older tests. Pytest emits one dependency deprecation warning from the installed
Starlette/AnyIO test client.

The working tree contains many uncommitted changes from this feature work and
earlier work. Preserve all existing changes; do not reset or discard files.
No new commit or push was made. A prior checkpoint recorded branch
`feat/mcp-connection` and remote commit `3199307`; verify current branch and
remote state before any GitHub operation.

The repository still has no `LICENSE`. The user has not selected one; ask
before adding a license. MIT was previously suggested as a reasonable option,
not selected.
