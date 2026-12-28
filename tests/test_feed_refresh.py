import unittest
from unittest.mock import patch

from bounty_agent.feed_refresh import handler
from bounty_agent.remotive_data_source import RemoteJob


class FeedRefreshTests(unittest.TestCase):
    @patch("bounty_agent.feed_refresh.boto3", create=True)
    @patch("bounty_agent.feed_refresh.fetch_himalayas_jobs")
    @patch("bounty_agent.feed_refresh.fetch_remotive_jobs")
    def test_refresh_writes_legacy_and_canonical_objects(self, fetch, himalayas, boto3):
        import os

        job = RemoteJob(
            job_id="1", title="Python role", company="Example", url="https://remotive.com/remote-jobs/1",
            category="Engineering", job_type="contract", candidate_location="Worldwide", salary=None,
            publication_date=None, fetched_at="2026-12-20T00:00:00Z", description_text="Public description",
        )
        fetch.return_value = [job]
        himalayas.return_value = []
        client = boto3.client.return_value
        with patch.dict(os.environ, {"PUBLIC_FEED_CACHE_BUCKET": "example-bucket"}):
            result = handler({}, None)
        self.assertEqual(result, {"remotive_jobs": 1, "himalayas_jobs": 0, "opportunities": 1})
        self.assertEqual(client.put_object.call_count, 2)
        keys = {call.kwargs["Key"] for call in client.put_object.call_args_list}
        self.assertEqual(keys, {"public-feed/remotive-jobs-v1.json", "public-feed/opportunities-v1.json"})


if __name__ == "__main__":
    unittest.main()
