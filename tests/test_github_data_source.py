import json
import unittest
from unittest.mock import patch

from bounty_agent.github_data_source import GitHubSearchError, fetch_bounty_issues


class Response:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self):
        return self.body


def issue(**overrides):
    data = {
        "id": 12,
        "number": 34,
        "title": "Bounty issue",
        "html_url": "https://github.com/owner/project/issues/34",
        "repository_url": "https://api.github.com/repos/owner/project",
        "labels": [{"name": "bounty"}],
        "body": "Implement this in Python with LangGraph",
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-02T00:00:00Z",
    }
    data.update(overrides)
    return data


class FetchBountyIssuesTests(unittest.TestCase):
    def setUp(self):
        fetch_bounty_issues.cache_clear()

    @patch("bounty_agent.github_data_source.urlopen")
    def test_fetches_bounty_label_and_can_filter_to_repository(self, urlopen):
        urlopen.return_value = Response(
            json.dumps({"total_count": 1, "items": [issue()]}).encode()
        )

        results = fetch_bounty_issues(limit=10, repository="owner/project")
        cached_results = fetch_bounty_issues(limit=10, repository="owner/project")

        request = urlopen.call_args.args[0]
        self.assertIn("label%3Abounty", request.full_url)
        self.assertIn("repo%3Aowner%2Fproject", request.full_url)
        self.assertEqual(results[0].repository, "owner/project")
        self.assertEqual(results[0].labels, ("bounty",))
        self.assertIn("LangGraph", results[0].body)
        self.assertTrue(results[0].fetched_at)
        self.assertEqual(cached_results[0].fetched_at, results[0].fetched_at)
        urlopen.assert_called_once()

    @patch("bounty_agent.github_data_source.urlopen")
    def test_excludes_pull_requests_from_search_results(self, urlopen):
        urlopen.return_value = Response(
            json.dumps(
                {
                    "total_count": 2,
                    "items": [issue(), issue(pull_request={"url": "https://api.github.com"})],
                }
            ).encode()
        )

        results = fetch_bounty_issues()

        self.assertEqual([result.number for result in results], [34])

    def test_rejects_invalid_limit_and_repository(self):
        with self.assertRaisesRegex(ValueError, "limit"):
            fetch_bounty_issues(limit=101)
        with self.assertRaisesRegex(ValueError, "limit"):
            fetch_bounty_issues(limit=True)
        with self.assertRaisesRegex(ValueError, "owner/name"):
            fetch_bounty_issues(repository="not a repo")

    @patch("bounty_agent.github_data_source.urlopen")
    def test_rejects_unexpected_response_shape(self, urlopen):
        urlopen.return_value = Response(b'{"items": []}')
        with self.assertRaisesRegex(GitHubSearchError, "Unexpected JSON structure"):
            fetch_bounty_issues()


if __name__ == "__main__":
    unittest.main()
