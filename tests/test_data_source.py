import json
import unittest
from unittest.mock import patch

from bounty_agent.data_source import SnapshotFetchError, fetch_snapshot


class Response:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self):
        return self.body


class FetchSnapshotTests(unittest.TestCase):
    def setUp(self):
        fetch_snapshot.cache_clear()

    @patch("bounty_agent.data_source.urlopen")
    def test_fetches_expected_json_list(self, urlopen):
        urlopen.return_value = Response(json.dumps([{"name": "Example"}]).encode())
        self.assertEqual(fetch_snapshot("hackerone"), [{"name": "Example"}])
        request = urlopen.call_args.args[0]
        self.assertTrue(request.full_url.endswith("/data/hackerone_data.json"))

    @patch("bounty_agent.data_source.urlopen")
    def test_reuses_cached_snapshot_without_sharing_mutable_values(self, urlopen):
        urlopen.return_value = Response(json.dumps([{"name": "Example"}]).encode())

        first = fetch_snapshot("hackerone")
        first[0]["name"] = "Caller mutation"
        second = fetch_snapshot("hackerone")

        self.assertEqual(second, [{"name": "Example"}])
        urlopen.assert_called_once()

    @patch("bounty_agent.data_source.urlopen")
    def test_rejects_unexpected_top_level_shape(self, urlopen):
        urlopen.return_value = Response(b'{"programs": []}')
        with self.assertRaisesRegex(SnapshotFetchError, "Unexpected JSON structure"):
            fetch_snapshot("bugcrowd")

    def test_rejects_unknown_platform(self):
        with self.assertRaisesRegex(ValueError, "Unsupported platform"):
            fetch_snapshot("unknown")


if __name__ == "__main__":
    unittest.main()
