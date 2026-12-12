import unittest
from datetime import datetime, timezone

from bounty_agent.github_workflow import discover_github_bounties
from bounty_agent.models import GitHubIssue


class GitHubDiscoveryWorkflowTests(unittest.TestCase):
    def test_only_accepts_bounty_label_and_includes_manual_review_notes(self):
        bounty = GitHubIssue(
            issue_id=1,
            repository="owner/repo",
            number=2,
            title="Fix it",
            url="https://github.com/owner/repo/issues/2",
            labels=("Bounty",),
            created_at=None,
            updated_at="2026-12-10T00:00:00Z",
            fetched_at="2026-12-12T00:00:00+00:00",
        )
        unlabeled = GitHubIssue(
            issue_id=2,
            repository="owner/repo",
            number=3,
            title="Maybe paid",
            url="https://github.com/owner/repo/issues/3",
            labels=("good first issue",),
            created_at=None,
            updated_at=None,
            fetched_at="2026-12-12T00:00:00+00:00",
        )
        loaded_with = []

        def load_issues(limit, repository):
            loaded_with.append((limit, repository))
            return [bounty, unlabeled]

        results = discover_github_bounties(
            limit=5,
            repository="owner/repo",
            issue_loader=load_issues,
            as_of=datetime(2026, 12, 12, tzinfo=timezone.utc),
        )

        self.assertEqual(loaded_with, [(5, "owner/repo")])
        self.assertEqual([item.issue.issue_id for item in results], [1])
        self.assertEqual(results[0].freshness_days, 2)
        self.assertEqual(results[0].priority_score, 80)
        self.assertEqual(results[0].evidence, ("GitHub issue has label: Bounty",))
        self.assertTrue(any("payment is not verified" in note for note in results[0].review_notes))

    def test_ranking_is_stable_and_uses_freshness_buckets(self):
        issues = [
            GitHubIssue(
                issue_id=1,
                repository="z/repo",
                number=1,
                title="Older",
                url="https://github.com/z/repo/issues/1",
                labels=("bounty",),
                created_at=None,
                updated_at="2026-09-01T00:00:00Z",
                fetched_at="2026-12-12T00:00:00+00:00",
            ),
            GitHubIssue(
                issue_id=2,
                repository="b/repo",
                number=2,
                title="Fresh",
                url="https://github.com/b/repo/issues/2",
                labels=("bounty",),
                created_at=None,
                updated_at="2026-12-11T00:00:00Z",
                fetched_at="2026-12-12T00:00:00+00:00",
            ),
        ]
        fixed_time = datetime(2026, 12, 12, tzinfo=timezone.utc)

        results = discover_github_bounties(
            issue_loader=lambda *_: issues,
            as_of=fixed_time,
        )

        self.assertEqual([item.issue.issue_id for item in results], [2, 1])
        self.assertEqual([item.priority_score for item in results], [80, 50])

    def test_rejects_naive_assessment_timestamp(self):
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            discover_github_bounties(as_of=datetime(2026, 12, 12))

    def test_skill_matches_are_explainable_and_bounded(self):
        issue = GitHubIssue(
            issue_id=3,
            repository="owner/repo",
            number=4,
            title="Python agent",
            url="https://github.com/owner/repo/issues/4",
            labels=("bounty",),
            created_at=None,
            updated_at="2026-12-12T00:00:00Z",
            fetched_at="2026-12-12T00:00:00+00:00",
            body="We use LangGraph and FastAPI. Use management tools.",
        )

        result = discover_github_bounties(
            issue_loader=lambda *_: [issue],
            preferred_skills=("Python", "LangGraph", "FastAPI", "agent", "Python"),
            as_of=datetime(2026, 12, 12, tzinfo=timezone.utc),
        )[0]

        self.assertEqual(result.matched_skills, ("Python", "LangGraph", "FastAPI", "agent"))
        self.assertEqual(result.priority_score, 100)
        self.assertTrue(any("preferred skill: LangGraph" in item for item in result.evidence))


if __name__ == "__main__":
    unittest.main()
