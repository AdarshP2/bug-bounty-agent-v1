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

Not implemented: target testing, vulnerability discovery, report submission,
GitHub task execution, account actions, or payment handling. The agent must
not test a target until program enrollment, authorization, scope, and rules
have been checked.

## Requirements

- Python 3.11 or newer
- Network access to `raw.githubusercontent.com`

There are no third-party Python dependencies in this first milestone.

## Run

From this directory:

```sh
PYTHONPATH=src python3 -m bounty_agent summary
PYTHONPATH=src python3 -m bounty_agent programs
PYTHONPATH=src python3 -m bounty_agent programs --platform hackerone
```

The commands fetch current snapshots on each run. They do not write data to
disk or make changes to GitHub accounts or bounty platforms.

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
tests/             Offline unit tests
docs/
  architecture.md  Context handoff and system boundaries
  data-source.md   Upstream snapshot files and platform schema differences
```

## Safety and authorization

The upstream snapshots are discovery data, not proof of authorization. They
may be stale and do not establish that a specific account is enrolled or that
a specific test is permitted. Preserve program rules and out-of-scope targets,
refresh the source before acting, and require human review before external
testing, public disclosure, account changes, or any financial or contractual
action.

See [the architecture notes](docs/architecture.md) and
[the data-source notes](docs/data-source.md).
