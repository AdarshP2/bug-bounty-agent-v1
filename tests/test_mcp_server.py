import unittest
from unittest.mock import patch

from bounty_agent.mcp_server import _RequestRateLimiter
from bounty_agent.mcp_server import (
    get_program_scopes,
    list_bounty_opportunities,
    list_github_bounty_issues,
    list_opire_bounties,
    search_remote_jobs,
)
from bounty_agent.jobs_workflow import JobMatch
from bounty_agent.models import GitHubIssue, Reward, normalize_program
from bounty_agent.opire_data_source import OpireReward
from bounty_agent.remotive_data_source import RemoteJob


class MCPServerTests(unittest.TestCase):
    @patch("bounty_agent.mcp_server.monotonic")
    def test_http_request_limiter_blocks_bursts_and_recovers(self, monotonic):
        monotonic.side_effect = [0, 1, 2, 61]
        limiter = _RequestRateLimiter(limit=2, window_seconds=60)

        self.assertTrue(limiter.allow())
        self.assertTrue(limiter.allow())
        self.assertFalse(limiter.allow())
        self.assertTrue(limiter.allow())

    def test_rejects_invalid_platform_and_limit(self):
        with self.assertRaisesRegex(ValueError, "Unsupported platform"):
            list_bounty_opportunities(platform="unknown")
        with self.assertRaisesRegex(ValueError, "limit"):
            list_bounty_opportunities(limit=0)

    @patch("bounty_agent.mcp_server.fetch_programs")
    def test_scope_lookup_preserves_out_of_scope_records(self, fetch_programs):
        program = normalize_program(
            "intigriti",
            {
                "id": "p-1",
                "name": "Example",
                "targets": {
                    "in_scope": [{"endpoint": "app.example.com", "type": "url"}],
                    "out_of_scope": [{"endpoint": "admin.example.com", "type": "url"}],
                },
            },
        )
        fetch_programs.return_value = [program]

        result = get_program_scopes("intigriti", "p-1")

        self.assertEqual([scope["in_scope"] for scope in result["scopes"]], [True, False])
        self.assertIn("not authorization", result["warning"])

    @patch("bounty_agent.mcp_server.discover_github_bounties")
    def test_lists_github_issue_with_unverified_payment_warning(self, discover):
        from bounty_agent.github_workflow import GitHubIssueOpportunity

        discover.return_value = [
            GitHubIssueOpportunity(
                issue=GitHubIssue(
                    issue_id=1,
                    repository="owner/repo",
                    number=7,
                    title="Fix a paid issue",
                    url="https://github.com/owner/repo/issues/7",
                    labels=("bounty",),
                    created_at=None,
                    updated_at=None,
                    fetched_at="2026-12-12T00:00:00+00:00",
                    body="Private-to-the-tool test text",
                ),
                priority_score=50,
                freshness_days=None,
                matched_skills=(),
                evidence=("GitHub issue has label: bounty",),
                review_notes=("verify payout",),
            )
        ]

        result = list_github_bounty_issues(
            repository="owner/repo",
            limit=1,
            preferred_skills=["LangGraph"],
        )

        self.assertEqual(result[0]["repository"], "owner/repo")
        self.assertEqual(result[0]["priority_score"], 50)
        self.assertEqual(result[0]["evidence"], ["GitHub issue has label: bounty"])
        self.assertNotIn("body", result[0])
        self.assertNotIn("Private-to-the-tool test text", str(result))
        self.assertEqual(result[0]["review_notes"], ["verify payout"])
        discover.assert_called_once_with(
            limit=1,
            repository="owner/repo",
            preferred_skills=("LangGraph",),
        )

    @patch("bounty_agent.mcp_server.fetch_opire_rewards")
    def test_lists_opire_rewards_without_exposing_claimant_data(self, fetch_rewards):
        fetch_rewards.return_value = [
            OpireReward(
                reward_id="reward-1",
                title="Python issue reward",
                url="https://github.com/owner/repo/issues/1",
                project="repo",
                created_at="2026-12-10T00:00:00Z",
                fetched_at="2026-12-12T00:00:00Z",
                reported_reward=Reward(value=125.5, currency="USD"),
                languages=("Python",),
                claimer_count=2,
                trying_count=3,
            )
        ]

        result = list_opire_bounties(limit=5, language="Python")

        self.assertEqual(result[0]["reported_reward"], {"value": 125.5, "currency": "USD"})
        self.assertEqual(result[0]["claimer_count"], 2)
        self.assertEqual(result[0]["trying_count"], 3)
        self.assertNotIn("claimers", result[0])
        self.assertTrue(any("not proof of escrow" in note for note in result[0]["review_notes"]))
        fetch_rewards.assert_called_once_with(limit=5, language="Python")

    @patch("bounty_agent.mcp_server.discover_remote_jobs")
    def test_searches_remote_jobs_with_source_attribution(self, discover):
        discover.return_value = [
            JobMatch(
                job=RemoteJob(
                    job_id="10",
                    title="Python Engineer",
                    company="Example Co",
                    url="https://remotive.com/remote-jobs/software-dev/role-10",
                    category="Software Development",
                    job_type="contract",
                    candidate_location="Worldwide",
                    salary=None,
                    publication_date="2026-12-12T00:00:00",
                    fetched_at="2026-12-13T00:00:00Z",
                    description_text="Python APIs",
                ),
                score=70,
                matched_skills=("Python",),
                evidence=("Listing mentions preferred skill: Python",),
                review_notes=("Verify role details.",),
            )
        ]

        result = search_remote_jobs(
            skills=["Python"],
            sectors=["software"],
            locations=["Worldwide"],
            job_types=["contract"],
            limit=3,
        )

        self.assertEqual(result[0]["source"], "Remotive")
        self.assertEqual(result[0]["source_url"], "https://remotive.com")
        self.assertNotIn("description_text", result[0])
        self.assertEqual(result[0]["fit_score"], 70)
        discover.assert_called_once()


if __name__ == "__main__":
    unittest.main()
