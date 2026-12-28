import unittest
from unittest.mock import patch

from starlette.testclient import TestClient

from bounty_agent.jobs_workflow import JobMatch
from bounty_agent.models import GitHubIssue, Program, Reward
from bounty_agent.opire_data_source import OpireReward
from bounty_agent.remotive_data_source import RemoteJob
from bounty_agent.web_app import app


class WebAppTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_homepage_and_assets_have_security_headers(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("Open Work Scout", response.text)
        self.assertIn("source-freshness", response.text)
        self.assertEqual(response.headers["x-content-type-options"], "nosniff")
        self.assertEqual(response.headers["x-frame-options"], "DENY")
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(
            response.headers["strict-transport-security"],
            "max-age=31536000; includeSubDomains",
        )
        self.assertEqual(response.headers["cross-origin-resource-policy"], "same-origin")
        self.assertIn("script-src 'self'", response.headers["content-security-policy"])
        self.assertEqual(self.client.get("/privacy").status_code, 200)
        self.assertIn("Your search stays yours", self.client.get("/privacy").text)
        sources = self.client.get("/api/sources")
        self.assertEqual(sources.status_code, 200)
        self.assertIn("Remotive", {item["name"] for item in sources.json()["sources"]})
        self.assertEqual(
            self.client.get("/assets/site.js").status_code,
            200,
        )

    @patch("bounty_agent.web_app.discover_remote_jobs")
    def test_job_search_uses_ephemeral_profile_and_omits_description(self, discover):
        discover.return_value = [
            JobMatch(
                job=RemoteJob(
                    job_id="10",
                    title="Python Engineer",
                    company="Example Co",
                    url="https://remotive.com/remote-jobs/software-dev/10",
                    category="Software Development",
                    job_type="contract",
                    candidate_location="Worldwide",
                    salary=None,
                    publication_date="2026-12-12T00:00:00",
                    fetched_at="2026-12-13T00:00:00Z",
                    description_text="Private profile match input",
                ),
                score=70,
                matched_skills=("Python",),
                evidence=("Listing mentions Python.",),
                review_notes=("Verify the role.",),
            )
        ]

        response = self.client.post(
            "/api/jobs",
            json={"skills": ["Python"], "limit": 1},
        )

        self.assertEqual(response.status_code, 200)
        result = response.json()["results"][0]
        self.assertEqual(result["fit_score"], 70)
        self.assertNotIn("description_text", result)
        self.assertNotIn("Private profile match input", response.text)
        self.assertNotIn("access-control-allow-origin", response.headers)
        discover.assert_called_once()
        profile = discover.call_args.args[0]
        self.assertEqual(profile.skills, ("Python",))
        self.assertEqual(discover.call_args.kwargs["job_loader"].__name__, "load_jobs")

    def test_rejects_credentials_and_invalid_search_payloads(self):
        extra_field = self.client.post(
            "/api/jobs",
            json={"skills": ["Python"], "llm_api_key": "do-not-store"},
        )
        too_many_terms = self.client.post(
            "/api/jobs",
            json={"skills": ["Python"] * 21},
        )
        invalid_repo = self.client.post(
            "/api/github-issues",
            json={"repository": "https://attacker.example"},
        )
        wrong_method = self.client.get("/api/jobs")

        self.assertEqual(extra_field.status_code, 400)
        self.assertEqual(too_many_terms.status_code, 400)
        self.assertEqual(invalid_repo.status_code, 400)
        self.assertEqual(wrong_method.status_code, 405)
        self.assertEqual(self.client.get("/api/health").json(), {"status": "ok"})

    def test_rejects_oversized_and_non_json_request_bodies(self):
        oversized = self.client.post(
            "/api/jobs",
            content=b" " * (16 * 1024 + 1),
            headers={"content-type": "application/json"},
        )
        not_json = self.client.post(
            "/api/jobs",
            content="skills=Python",
            headers={"content-type": "application/x-www-form-urlencoded"},
        )

        self.assertEqual(oversized.status_code, 413)
        self.assertEqual(not_json.status_code, 415)

    @patch("bounty_agent.web_app.discover_opportunities")
    def test_upstream_errors_are_generic_and_do_not_leak_details(self, discover):
        from bounty_agent.data_source import SnapshotFetchError

        discover.side_effect = SnapshotFetchError("upstream secret")
        response = self.client.post(
            "/api/bounties",
            json={"platforms": ["bugcrowd"], "limit": 1},
        )

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["source"], "bounty_programs")
        self.assertNotIn("upstream secret", response.text)

    @patch("bounty_agent.web_app.discover_opportunities")
    def test_bounty_results_are_limited_and_do_not_return_raw_source_records(self, discover):
        program = Program(
            platform="bugcrowd",
            program_id="example",
            name="Example program",
            url="https://bugcrowd.com/example",
            status="open",
            is_public=True,
            offers_bounties=True,
            min_reward=None,
            max_reward=Reward(value=500),
            safe_harbor=None,
            scopes=(),
            source_data={"untrusted": "not returned"},
        )
        from bounty_agent.workflow import Opportunity

        discover.return_value = [
            Opportunity(
                program=program,
                evidence=("platform marks this program as offering bounties",),
                review_notes=("Verify current scope.",),
            )
        ]

        response = self.client.post(
            "/api/bounties",
            json={"platforms": ["bugcrowd"], "limit": 1},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"][0]["name"], "Example program")
        self.assertNotIn("source_data", response.text)
        discover.assert_called_once()

    @patch("bounty_agent.web_app.discover_github_bounties")
    def test_github_response_does_not_expose_issue_body(self, discover):
        from bounty_agent.github_workflow import GitHubIssueOpportunity

        discover.return_value = [
            GitHubIssueOpportunity(
                issue=GitHubIssue(
                    issue_id=1,
                    repository="owner/repo",
                    number=3,
                    title="Python bounty",
                    url="https://github.com/owner/repo/issues/3",
                    labels=("bounty",),
                    created_at=None,
                    updated_at=None,
                    fetched_at="2026-12-13T00:00:00Z",
                    body="Do not expose this issue body.",
                ),
                priority_score=50,
                freshness_days=None,
                matched_skills=("Python",),
                evidence=("Bounty label",),
                review_notes=("Verify the reward.",),
            )
        ]

        response = self.client.post("/api/github-issues", json={"limit": 1})

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("body", response.json()["results"][0])
        self.assertNotIn("Do not expose this issue body", response.text)

    @patch("bounty_agent.web_app.fetch_opire_rewards")
    def test_opire_results_include_source_notes_without_personal_claimant_data(self, fetch_rewards):
        fetch_rewards.return_value = [
            OpireReward(
                reward_id="reward-1",
                title="Python reward",
                url="https://github.com/owner/repo/issues/1",
                project="repo",
                created_at="2026-12-12T00:00:00Z",
                fetched_at="2026-12-13T00:00:00Z",
                reported_reward=Reward(value=100, currency="USD"),
                languages=("Python",),
                claimer_count=2,
                trying_count=3,
            )
        ]

        response = self.client.post(
            "/api/opire-rewards",
            json={"language": "Python", "limit": 1},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"][0]["reported_reward"]["value"], 100)
        self.assertNotIn("claimers", response.text)


if __name__ == "__main__":
    unittest.main()
