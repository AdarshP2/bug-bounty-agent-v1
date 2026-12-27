# Open Work Scout

A local-first, explainable assistant for finding public remote jobs, open-source
paid work, and authorized bug bounty programs. It helps job seekers—including
international students—turn their own skills, sectors, locations, and preferred
work types into a reviewable shortlist. It does not promise a job, visa
eligibility, or payment.

## Status

Implemented:

- Fetch the latest JSON snapshot from the upstream `main` branch at runtime.
- Normalize program and scope records from Bugcrowd, HackerOne, Intigriti, and
  YesWeHack without discarding platform-specific reward, eligibility, or scope
  details.
- Summarize the fetched datasets or list their programs.
- Run a deterministic LangGraph discovery workflow for programs with explicit
  bounty evidence, with manual-review warnings and no automated target actions.
- Search the public GitHub Issues API for open issues with a `bounty` label,
  optionally restricted to one repository.
- Discover public Opire rewards with their reported amount, language, and
  aggregate claimant/attempt counts; verify availability and terms manually.
- Fetch and match public remote job listings from Remotive across its
  categories, including contract, freelance, part-time, and full-time roles.
- Rank job listings using deterministic, explainable skill, sector, location,
  work-type, and recency matches; visa/work authorization eligibility remains
  unverified.
- Rank a provider-neutral opportunity feed that can include ATS Scrapers data,
  public-sector roles, remote jobs, and specialized work sources.
- Rank GitHub issue candidates with a fixed, explainable score and expose issue
  update and fetch timestamps alongside evidence.
- Serve read-only opportunity and scope tools over MCP's JSON-RPC stdio
  and Streamable HTTP transports.
- Serve a responsive, same-origin website and stateless JSON API for remote
  jobs, public bounty programs, GitHub bounty issues, and Opire rewards.
- Provide an AWS Lambda and API Gateway deployment template with a private,
  encrypted S3 cache for public Remotive listings.
- Provide a public privacy page, source/freshness disclosure in the UI, and
  browser security headers suitable for the anonymous read-only service.
- Expose a vetted source catalog at `GET /api/sources` and normalize common
  country/remote location aliases without making eligibility claims.

Not implemented: login, persistent user profiles or chat history, job
applications or tracking, LLM integrations, target testing, vulnerability
discovery, report submission, GitHub task execution, account actions, or payment
handling. The website is anonymous and read-only; it is not suitable for
private profiles or credentials. Listings and fit scores are decision support,
not guarantees. External actions remain human-controlled.

## Requirements

- Python 3.11 or newer
- Network access to `raw.githubusercontent.com`
- Network access to `api.github.com` for GitHub issue discovery
- Network access to `api.opire.dev` for Opire reward discovery
- Network access to `remotive.com` for remote job discovery

Install the project and its dependencies with:

```sh
python3 -m pip install -e .
```

For AWS Lambda packaging, include the optional serverless dependencies:

```sh
python3 -m pip install -e ".[aws]"
```

## Run

From this directory:

```sh
PYTHONPATH=src python3 -m bounty_agent summary
PYTHONPATH=src python3 -m bounty_agent programs
PYTHONPATH=src python3 -m bounty_agent programs --platform hackerone
PYTHONPATH=src python3 -m bounty_agent opportunities
PYTHONPATH=src python3 -m bounty_agent github-issues
PYTHONPATH=src python3 -m bounty_agent github-issues --repository owner/project --limit 10
PYTHONPATH=src python3 -m bounty_agent opire-bounties --language Python --limit 10
PYTHONPATH=src python3 -m bounty_agent remote-jobs --skill Python --skill SQL --sector "Software Development" --location "Worldwide" --job-type freelance
```

The commands use bounded in-memory source caches and fetch upstream data after
the cache expires. They do not write user data to disk or make changes to
GitHub accounts or bounty platforms.

Use `work-scout` instead of `bounty-agent` after installation; the latter
remains as a compatibility alias.

The remote-jobs command needs no LLM key or database. It queries a fixed,
public source (not an arbitrary user-supplied URL), matches preferences locally,
and shows Remotive attribution and the original application link. Remotive
requires source attribution/linking, delays data by 24 hours, and advises no
more than four API fetches daily. The six-hour process cache limits repeated
requests; this tool does not collect email addresses or gate job listings
behind signup.

### Website

Run the website locally after installing the project:

```sh
uvicorn bounty_agent.web_app:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. Search preferences are sent over the same-origin
HTTPS API when hosted, used in memory to rank public listings, and are not
stored in a database or written to application logs. The website has no fields
for LLM keys, GitHub tokens, database URLs, or payment credentials. It does not
create accounts or perform applications, claims, target testing, or payments.

### AWS Lambda deployment

`template.yaml` creates an API Gateway HTTP API, a throttled Lambda function,
and a private encrypted S3 bucket that caches normalized public opportunity
feeds.
Lambda access is restricted to that one S3 object; no database, user profile,
or credential storage is provisioned. The API is public and anonymous, so it
must remain limited to public, read-only discovery.

The deployed AWS architecture is intentionally small: API Gateway HTTP API ->
Lambda -> private S3 feed cache. DynamoDB is not provisioned because the
current application is anonymous, stateless, and read-only. See
[`docs/aws-configuration.md`](docs/aws-configuration.md) for AWS configuration,
CI/CD, security controls, and the future database decision. See
[`docs/opportunity-feed.md`](docs/opportunity-feed.md) for the universal feed
and ATS ingestion design.

Install the [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html)
and [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html).
Create or use an AWS account, enable MFA for the root user, and configure a
least-privilege identity through IAM Identity Center. Create a monthly AWS
Budget alert before deploying; budget alerts notify but do not cap spend. Do
not use root credentials for deployments or put AWS access keys in this
repository, `.env`, browser code, or chat.

Configure a local CLI profile (the profile name is local and is not committed):

```sh
aws configure sso --profile work-scout
aws sso login --profile work-scout
aws sts get-caller-identity --profile work-scout
sam build --template-file template.yaml
sam deploy --guided --profile work-scout --region ap-south-1
```

If you do not have an IAM Identity Center start URL or access to an AWS
account, an account administrator must set that up first; do not send account
secrets here. Review the `open-work-scout` stack, `CAPABILITY_IAM` request,
region, API throttles, and possible charges in SAM's guided prompts before
confirming. After deployment, the stack output `PublicWebsiteUrl` is the
public HTTPS address. API Gateway is throttled; the Lambda uses the account's
available unreserved concurrency because AWS accounts can reject a reserved
concurrency value below their minimum. AWS charges are not guaranteed to be
zero, and throttling is not per-user authentication.

Production deployment is automated from protected `main` through GitHub
Actions OIDC. Feature branches never deploy directly. See
[`docs/ci-cd.md`](docs/ci-cd.md).

Run the MCP server over stdio (MCP uses JSON-RPC 2.0):

```sh
work-scout-mcp
```

It exposes `list_bounty_opportunities`, `get_program_scopes`,
`list_github_bounty_issues`, `list_opire_bounties`, and `search_remote_jobs`.
Configure an MCP client to launch this command; do not expose the stdio server
on a network transport. Tools are read-only and return public listing data.
`bounty-agent-mcp` remains available as a compatibility alias.

The same server supports local Streamable HTTP for testing:

```sh
bounty-agent-mcp --transport streamable-http
```

by default it binds to `127.0.0.1:8000/mcp`. The Render blueprint explicitly
uses the free plan, binds to a public interface, and exposes anonymous,
rate-limited, read-only discovery data.
Do not add private data or write tools without adding suitable authentication.
Anonymous public HTTP is suitable only for controlled demos—not for private
profiles or a multi-user product. See [the Dots integration guide](docs/dot-integration.md)
before connecting a cloud-hosted agent. The earlier Neon schema is an
unapplied draft; the current website has no database. For future authenticated
AWS persistence, DynamoDB is the preferred direction; see
[storage and security](docs/storage-and-security.md).

### Docker

Run the local HTTP MCP server with Docker Compose; it binds to loopback on your
machine and does not receive a database URL or LLM key:

```sh
docker compose --env-file /dev/null up --build
```

The HTTP endpoint is `http://127.0.0.1:8000/mcp`; health check:
`http://127.0.0.1:8000/health`. Stop it with `Ctrl+C`. `--env-file /dev/null` ensures local shell credentials
or an unrelated root `.env` are not loaded into Compose.

### Bring your own model or database

This version intentionally has **no LLM or database integration**. Use an MCP
client/provider you control for model inference; the scout exposes read-only
tools and never receives that model provider key. For self-hosted future
database features, configure a connection string only in a local secret store
or deployment secret. Never put it in a browser, MCP request, public hosted
service request, committed `.env`, or chat. Do not configure arbitrary database
URLs on a shared public server.

Run the unit tests with:

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Project layout

```text
src/bounty_agent/
  cli.py           Read-only summary and program listing commands
  data_source.py   Runtime downloader for upstream JSON snapshots
  models.py        Normalized program, reward, and scope records
  workflow.py      Deterministic LangGraph discovery and review assessment
  github_data_source.py Public GitHub issue search adapter
  github_workflow.py Explainable ranking and review for issue listings
  opire_data_source.py Public Opire reward feed adapter
  remotive_data_source.py Remotive remote-jobs adapter
  jobs_workflow.py Deterministic job matching workflow
  mcp_server.py    Read-only MCP tools over JSON-RPC
  web_app.py       Stateless website and HTTP API
  lambda_handler.py AWS Lambda adapter
  remotive_feed_cache.py Private shared cache for public job listings
  web/             Packaged static website assets
tests/             Offline unit tests
Dockerfile         Non-root container image for the MCP server
compose.yaml       Loopback-only local HTTP setup
template.yaml      AWS SAM resources for the public website/API
Makefile           AWS Lambda package build target
docs/
  architecture.md  Context handoff and system boundaries
  data-source.md   Upstream snapshot files and platform schema differences
  dot-integration.md ChatGPT Dots setup and security boundaries
  storage-and-security.md Proposed Neon schema and tenant isolation
.agents/plugins/   Local marketplace entry for the Dots skill
plugins/            Bounty Agent skill package
.bounty-agent/      Git-ignored local applicant profile (not committed)
```

## Safety and authorization

The upstream snapshots are discovery data, not proof of authorization. They
may be stale and do not establish that a specific account is enrolled or that
a specific test is permitted. Preserve program rules and out-of-scope targets,
refresh the source before acting, and require human review before external
testing, public disclosure, account changes, or any financial or contractual
action. GitHub issue labels and issue text are user-generated and do not prove
that money is funded, that work is still available, or that a repository
maintainer will accept or pay for a contribution. Opire's reported reward
amounts and claimant/attempt counts are also unverified; its public feed does
not expose an explicit claimable status in the response observed here.

See [the architecture notes](docs/architecture.md) and
[the data-source notes](docs/data-source.md), plus the
[ChatGPT Dots integration guide](docs/dot-integration.md).
