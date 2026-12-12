"""Command-line entry point for read-only bounty opportunity discovery."""

from __future__ import annotations

import argparse
from collections import Counter

from .data_source import fetch_programs
from .github_workflow import discover_github_bounties
from .models import PLATFORMS, Program
from .workflow import discover_opportunities


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="bounty-agent")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("summary", help="Fetch snapshots and summarize programs and scopes")
    programs = commands.add_parser("programs", help="List programs in the latest snapshots")
    programs.add_argument("--platform", choices=PLATFORMS, help="Limit results to one platform")
    opportunities = commands.add_parser(
        "opportunities",
        help="Find programs with explicit bounty evidence for manual review",
    )
    opportunities.add_argument("--platform", choices=PLATFORMS, help="Limit results to one platform")
    github_issues = commands.add_parser(
        "github-issues",
        help="Find open GitHub issues with a bounty label",
    )
    github_issues.add_argument("--repository", help="Limit to owner/name")
    github_issues.add_argument("--limit", type=int, default=25, help="Maximum results (1-100)")
    github_issues.add_argument(
        "--skill",
        action="append",
        dest="preferred_skills",
        help="Preferred skill keyword to match (repeatable)",
    )
    return parser


def _format_reward(program: Program) -> str:
    reward = program.max_reward
    if reward is None:
        return "max reward unknown"
    amount = f"{reward.value:g}"
    return f"max {amount} {reward.currency}" if reward.currency else f"max {amount} (currency unknown)"


def main() -> None:
    args = _parser().parse_args()
    if args.command == "github-issues":
        opportunities = discover_github_bounties(
            limit=args.limit,
            repository=args.repository,
            preferred_skills=(
                tuple(args.preferred_skills) if args.preferred_skills else None
            ),
        )
        if not opportunities:
            print("No open GitHub issues with a bounty label were found.")
            return
        for opportunity in opportunities:
            issue = opportunity.issue
            print(
                f"[score {opportunity.priority_score}] "
                f"[{issue.repository}#{issue.number}] {issue.title}"
            )
            print(f"  {issue.url}")
            print(
                f"  Updated: {issue.updated_at or 'unknown'}; "
                f"fetched: {issue.fetched_at}"
            )
            print(f"  Evidence: {'; '.join(opportunity.evidence)}")
            for note in opportunity.review_notes:
                print(f"  Review: {note}")
        return

    if args.command == "opportunities":
        opportunities = discover_opportunities(
            (args.platform,) if args.platform else PLATFORMS
        )
        if not opportunities:
            print("No programs with explicit bounty evidence were found.")
            return
        for opportunity in opportunities:
            program = opportunity.program
            print(f"[{program.platform}] {program.name} — {_format_reward(program)}")
            print(f"  {program.url or '(program URL unavailable)'}")
            for note in opportunity.review_notes:
                print(f"  Review: {note}")
        return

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
