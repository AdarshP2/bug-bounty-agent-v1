"""Command-line entry point for read-only bounty opportunity discovery."""

from __future__ import annotations

import argparse
from collections import Counter

from .data_source import fetch_programs
from .models import PLATFORMS, Program


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="bounty-agent")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("summary", help="Fetch snapshots and summarize programs and scopes")
    programs = commands.add_parser("programs", help="List programs in the latest snapshots")
    programs.add_argument("--platform", choices=PLATFORMS, help="Limit results to one platform")
    return parser


def _format_reward(program: Program) -> str:
    reward = program.max_reward
    if reward is None:
        return "max reward unknown"
    amount = f"{reward.value:g}"
    return f"max {amount} {reward.currency}" if reward.currency else f"max {amount} (currency unknown)"


def main() -> None:
    args = _parser().parse_args()
    platforms = (args.platform,) if args.command == "programs" and args.platform else PLATFORMS
    programs = fetch_programs(platforms)

    if args.command == "summary":
        for platform in PLATFORMS:
            selected = [program for program in programs if program.platform == platform]
            scopes = Counter(scope.in_scope for program in selected for scope in program.scopes)
            print(
                f"{platform}: {len(selected)} programs, "
                f"{scopes[True]} in-scope targets, {scopes[False]} out-of-scope targets"
            )
        return

    for program in sorted(programs, key=lambda item: (item.platform, item.name.casefold())):
        print(f"[{program.platform}] {program.name} — {_format_reward(program)}")
        print(f"  {program.url or '(program URL unavailable)'}")


if __name__ == "__main__":
    main()
