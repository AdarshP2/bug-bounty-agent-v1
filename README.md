# Bug Bounty Agent

A personal project for discovering and managing authorized bug bounty work. The
first milestone is a read-only ingestion layer for the public
[`bounty-targets-data`](https://github.com/AdarshP2/bounty-targets-data) snapshots.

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
- Rank GitHub issue candidates with a fixed, explainable score and expose issue
  update and fetch timestamps alongside evidence.
- Serve read-only opportunity and scope tools over MCP's JSON-RPC stdio
  and Streamable HTTP transports.

Not implemented: target testing, vulnerability discovery, report submission,
GitHub task execution, account actions, or payment handling. Issue labels are
unverified claims, not proof of funding or authorization. External actions
remain human-controlled. The bundled ChatGPT Dots skill permits reviewed
application drafting/filling guidance but requires approval before submission.

## Requirements

- Python 3.11 or newer
- Network access to `raw.githubusercontent.com`
- Network access to `api.github.com` for GitHub issue discovery
- Network access to `api.opire.dev` for Opire reward discovery

Install the project and its dependencies with:

```sh
python3 -m pip install -e .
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
```

The commands fetch current snapshots on each run. They do not write data to
disk or make changes to GitHub accounts or bounty platforms.

Run the MCP server over stdio (MCP uses JSON-RPC 2.0):

```sh
bounty-agent-mcp
```

It exposes `list_bounty_opportunities`, `get_program_scopes`,
`list_github_bounty_issues`, and `list_opire_bounties`. Configure an MCP client
to launch this command; do not expose the stdio server on a network transport.
Tools are read-only and return public listing data.

The same server supports local Streamable HTTP for testing:

```sh
bounty-agent-mcp --transport streamable-http
```

by default it binds to `127.0.0.1:8000/mcp`. The Render blueprint explicitly
uses the free plan, binds to a public interface, and exposes anonymous,
rate-limited, read-only discovery data.
Do not add private data or write tools without adding suitable authentication.
See [the Dots integration guide](docs/dot-integration.md) before connecting a
cloud-hosted agent.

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
  mcp_server.py    Read-only MCP tools over JSON-RPC
tests/             Offline unit tests
docs/
  architecture.md  Context handoff and system boundaries
  data-source.md   Upstream snapshot files and platform schema differences
  dot-integration.md ChatGPT Dots setup and security boundaries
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
