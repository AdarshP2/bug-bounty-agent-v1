import unittest
from unittest.mock import patch

from starlette.testclient import TestClient

from bounty_agent.opportunity_feed_cache import normalize_feed_rows
from bounty_agent.opportunity_models import normalize_ats_job
from bounty_agent.web_app import app


class OpportunityModelTests(unittest.TestCase):
    def test_normalizes_common_ats_aliases_and_salary(self):
        item = normalize_ats_job(
            {
                "job_id": "42",
                "title": "Customer Support Specialist",
                "company_name": "Example Co",
                "apply_url": "https://jobs.example.com/42",
                "department": "Support",
                "employment_type": "Part-time",
                "location": "Remote - India",
                "salary_min": 12,
                "salary_max": 18,
                "currency": "USD/hour",
                "skills": ["communication", "customer support"],
            },
            fetched_at="2026-12-20T00:00:00Z",
        )
        self.assertEqual(item.opportunity_id, "ats-scrapers:42")
        self.assertEqual(item.organization, "Example Co")
        self.assertEqual(item.compensation, "12-18 USD/hour")
        self.assertEqual(item.skills, ("communication", "customer support"))

    def test_rejects_non_https_application_url(self):
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            normalize_ats_job(
                {"id": "1", "title": "Bad", "company": "Example", "url": "http://example.com"},
                fetched_at="2026-12-20T00:00:00Z",
            )

    def test_feed_normalization_deduplicates_urls_and_skips_bad_rows(self):
        result = normalize_feed_rows(
            [
                {"id": "1", "title": "One", "company": "A", "url": "https://jobs.example.com/1"},
                {"id": "2", "title": "Duplicate", "company": "A", "url": "https://jobs.example.com/1"},
                {"id": "3", "company": "Missing title", "url": "https://jobs.example.com/3"},
            ],
            fetched_at="2026-12-20T00:00:00Z",
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].title, "One")


class OpportunityEndpointTests(unittest.TestCase):
    @patch("bounty_agent.web_app.fetch_cached_opportunities")
    def test_unified_endpoint_returns_public_compact_records(self, fetch):
        fetch.return_value = normalize_feed_rows(
            [{
                "id": "1", "title": "Support Specialist", "company": "Example Co",
                "url": "https://jobs.example.com/1", "skills": ["customer support"],
                "location": "Remote", "description": "private source text",
            }],
            fetched_at="2026-12-20T00:00:00Z",
        )
        response = TestClient(app).post(
            "/api/opportunities",
            json={"skills": ["customer support"], "limit": 1},
        )
        self.assertEqual(response.status_code, 200)
        result = response.json()["results"][0]
        self.assertEqual(result["organization"], "Example Co")
        self.assertEqual(result["fit_score"], 20)
        self.assertNotIn("private source text", response.text)


if __name__ == "__main__":
    unittest.main()
