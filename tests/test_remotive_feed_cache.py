import json
import unittest
from datetime import datetime, timezone
from io import BytesIO
from unittest.mock import patch

from bounty_agent.remotive_data_source import RemoteJob
from bounty_agent.remotive_feed_cache import (
    FEED_CACHE_KEY,
    PublicFeedCacheError,
    fetch_cached_remotive_jobs,
)


def job():
    return RemoteJob(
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
        description_text="Python APIs",
    )


class SharedRemotiveFeedCacheTests(unittest.TestCase):
    def test_uses_local_cache_when_no_shared_cache_is_configured(self):
        with (
            patch.dict("os.environ", {}, clear=True),
            patch(
                "bounty_agent.remotive_feed_cache.fetch_remotive_jobs",
                return_value=[job()],
            ) as fetch,
        ):
            result = fetch_cached_remotive_jobs()

        self.assertEqual(result, [job()])
        fetch.assert_called_once_with()

    def test_reads_fresh_shared_cache_without_requesting_remotive(self):
        class FakeClient:
            def get_object(self, **_kwargs):
                self.request = _kwargs
                return {
                    "Body": BytesIO(json.dumps([job().__dict__]).encode()),
                    "LastModified": datetime.now(timezone.utc),
                }

        client = FakeClient()
        with (
            patch.dict("os.environ", {"PUBLIC_FEED_CACHE_BUCKET": "private-cache"}),
            patch(
                "bounty_agent.remotive_feed_cache._s3_client",
                return_value=(client, RuntimeError, RuntimeError),
            ),
            patch("bounty_agent.remotive_feed_cache.fetch_remotive_jobs") as fetch,
        ):
            result = fetch_cached_remotive_jobs()

        self.assertEqual(result, [job()])
        self.assertEqual(client.request, {"Bucket": "private-cache", "Key": FEED_CACHE_KEY})
        fetch.assert_not_called()

    def test_refreshes_missing_shared_cache_and_writes_only_public_feed(self):
        class MissingCacheError(Exception):
            def __init__(self):
                self.response = {"Error": {"Code": "NoSuchKey"}}

        class FakeClient:
            def __init__(self):
                self.write = None

            def get_object(self, **_kwargs):
                self.request = _kwargs
                raise MissingCacheError()

            def put_object(self, **kwargs):
                self.write = kwargs

        client = FakeClient()
        with (
            patch.dict("os.environ", {"PUBLIC_FEED_CACHE_BUCKET": "private-cache"}),
            patch(
                "bounty_agent.remotive_feed_cache._s3_client",
                return_value=(client, MissingCacheError, RuntimeError),
            ),
            patch(
                "bounty_agent.remotive_feed_cache.fetch_remotive_jobs",
                return_value=[job()],
            ) as fetch,
        ):
            result = fetch_cached_remotive_jobs()

        self.assertEqual(result, [job()])
        fetch.assert_called_once_with()
        self.assertEqual(client.write["Bucket"], "private-cache")
        self.assertEqual(client.write["Key"], FEED_CACHE_KEY)
        self.assertEqual(client.write["ServerSideEncryption"], "AES256")
        self.assertEqual(json.loads(client.write["Body"]), [job().__dict__])

    def test_fails_closed_when_shared_cache_is_unavailable(self):
        class CacheError(Exception):
            def __init__(self, message):
                super().__init__(message)
                self.response = {"Error": {"Code": "AccessDenied"}}

        class FakeClient:
            def get_object(self, **kwargs):
                self.request = kwargs
                raise CacheError("details that must not be returned")

        with (
            patch.dict("os.environ", {"PUBLIC_FEED_CACHE_BUCKET": "private-cache"}),
            patch(
                "bounty_agent.remotive_feed_cache._s3_client",
                return_value=(FakeClient(), CacheError, RuntimeError),
            ),
            patch("bounty_agent.remotive_feed_cache.fetch_remotive_jobs") as fetch,
        ):
            with self.assertRaisesRegex(PublicFeedCacheError, "Could not read"):
                fetch_cached_remotive_jobs()

        fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
