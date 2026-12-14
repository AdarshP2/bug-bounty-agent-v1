"""Command-line entry point for read-only paid-work and job discovery."""

from __future__ import annotations

import argparse
from collections import Counter

from .data_source import fetch_programs
from .github_workflow import discover_github_bounties
from .jobs_workflow import JobProfile, discover_remote_jobs
from .models import PLATFORMS, Program
from .opire_data_source import fetch_opire_rewards
from .workflow import discover_opportunities


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="work-scout")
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
    opire_bounties = commands.add_parser(
        "opire-bounties",
        help="List public Opire rewards for manual review",
    )
    opire_bounties.add_argument("--limit", type=int, default=25, help="Maximum results (1-100)")
    opire_bounties.add_argument("--language", help="Filter by reported programming language")
    remote_jobs = commands.add_parser(
        "remote-jobs",
        help="Find public remote jobs matched against your preferences",
    )
    remote_jobs.add_argument("--skill", action="append", default=[], help="Preferred skill; repeatable")
    remote_jobs.add_argument("--sector", action="append", default=[], help="Preferred sector; repeatable")
    remote_jobs.add_argument("--location", action="append", default=[], help="Location to match; repeatable")
    remote_jobs.add_argument(
        "--job-type",
        action="append",
        default=[],
        help="Preferred type, e.g. freelance, contract, full_time; repeatable",
    )
    remote_jobs.add_argument("--limit", type=int, default=25, help="Maximum results (1-100)")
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

    if args.command == "opire-bounties":
        rewards = fetch_opire_rewards(limit=args.limit, language=args.language)
        if not rewards:
            print("No Opire rewards matched the requested filters.")
            return
        for reward in rewards:
            reported = reward.reported_reward
            amount = (
                "reported amount unknown"
                if reported is None
                else f"reported {reported.value:g} {reported.currency or 'currency unknown'}"
            )
            print(f"[{amount}] {reward.title}")
            print(f"  {reward.url}")
            print(
                f"  Created: {reward.created_at}; fetched: {reward.fetched_at}; "
                f"claimers: {reward.claimer_count if reward.claimer_count is not None else 'unknown'}; "
                f"trying: {reward.trying_count if reward.trying_count is not None else 'unknown'}"
            )
            print("  Review: verify the current listing is open and claimable.")
            print("  Review: confirm funding, eligibility, acceptance, and payout terms.")
        return

    if args.command == "remote-jobs":
        profile = JobProfile(
            skills=tuple(args.skill),
            sectors=tuple(args.sector),
            locations=tuple(args.location),
            job_types=tuple(args.job_type),
        )
        matches = discover_remote_jobs(profile, limit=args.limit)
        if not matches:
            print("No remote job listings were returned by the source.")
            return
        for match in matches:
            job = match.job
            print(f"[fit {match.score}/100] {job.title} — {job.company}")
            print(f"  {job.url}")
            print(f"  Source: {job.source} | {job.category or 'category unknown'}")
            print(
                f"  Type: {job.job_type or 'unknown'} | "
                f"Location: {job.candidate_location or 'not specified'} | "
                f"Salary: {job.salary or 'not specified'}"
            )
            print(f"  Published: {job.publication_date or 'unknown'}; fetched: {job.fetched_at}")
            for item in match.evidence:
                print(f"  Match: {item}")
            for note in match.review_notes:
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
