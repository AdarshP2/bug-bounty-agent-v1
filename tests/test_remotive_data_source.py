import json
import unittest
from io import BytesIO
from unittest.mock import patch

from bounty_agent.remotive_data_source import (
    RemotiveFetchError,
    _load_remotive_jobs,
    fetch_remotive_jobs,
)


def job(**overrides):
    data = {
        "id": 123,
        "title": "Python Backend Engineer",
        "company_name": "Example Co",
        "url": "https://remotive.com/remote-jobs/software-dev/backend-engineer-123",
        "category": "Software Development",
        "job_type": "contract",
        "candidate_required_location": "Worldwide",
        "salary": "$80,000 - $100,000",
        "publication_date": "2026-12-13T10:00:00",
        "description": "<p>Build APIs with <strong>Python</strong>.</p>",
    }
    data.update(overrides)
    return data


class RemotiveDataSourceTests(unittest.TestCase):
    def setUp(self):
        _load_remotive_jobs.cache_clear()

    @patch("bounty_agent.remotive_data_source.urlopen")
    def test_normalizes_and_caches_attributed_listing(self, urlopen):
        urlopen.return_value = BytesIO(
            json.dumps({"jobs": [job()]}).encode("utf-8")
        )

        first = fetch_remotive_jobs()
        second = fetch_remotive_jobs()

        self.assertEqual(len(first), 1)
        self.assertEqual(first[0].job_id, "123")
        self.assertEqual(first[0].company, "Example Co")
        self.assertEqual(first[0].description_text, "Build APIs with Python.")
        self.assertEqual(first[0].source, "Remotive")
        self.assertTrue(first[0].fetched_at)
        self.assertEqual(first, second)
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://remotive.com/api/remote-jobs")
        urlopen.assert_called_once()

    @patch("bounty_agent.remotive_data_source.urlopen")
    def test_sorts_newest_first_and_rejects_non_remotive_listing_urls(self, urlopen):
        urlopen.return_value = BytesIO(
            json.dumps(
                {
                    "jobs": [
                        job(id=1, publication_date="2026-12-10T00:00:00"),
                        job(id=2, publication_date="2026-12-12T00:00:00"),
                    ]
                }
            ).encode("utf-8")
        )
        self.assertEqual([item.job_id for item in fetch_remotive_jobs()], ["2", "1"])

        _load_remotive_jobs.cache_clear()
        urlopen.return_value = BytesIO(
            json.dumps({"jobs": [job(url="https://attacker.example/job")]}).encode()
        )
        with self.assertRaisesRegex(RemotiveFetchError, "Remotive listing URL"):
            fetch_remotive_jobs()

    @patch("bounty_agent.remotive_data_source.urlopen")
    def test_rejects_invalid_shapes_and_malformed_records(self, urlopen):
        urlopen.return_value = BytesIO(json.dumps({"data": []}).encode())
        with self.assertRaisesRegex(RemotiveFetchError, "jobs list"):
            fetch_remotive_jobs()

        _load_remotive_jobs.cache_clear()
        urlopen.return_value = BytesIO(json.dumps({"jobs": [job(title="")]}).encode())
        with self.assertRaisesRegex(RemotiveFetchError, "title"):
            fetch_remotive_jobs()

    def test_rejects_invalid_limits(self):
        with self.assertRaisesRegex(ValueError, "limit"):
            fetch_remotive_jobs(limit=True)
        with self.assertRaisesRegex(ValueError, "limit"):
            fetch_remotive_jobs(limit=101)


if __name__ == "__main__":
    unittest.main()
