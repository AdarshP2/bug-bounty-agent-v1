import unittest
from unittest.mock import patch

from bounty_agent.mcp_server import _RequestRateLimiter
from bounty_agent.mcp_server import (
    get_program_scopes,
    list_bounty_opportunities,
    list_github_bounty_issues,
)
from bounty_agent.models import GitHubIssue, normalize_program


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


if __name__ == "__main__":
    unittest.main()
