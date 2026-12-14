import json
import unittest
from io import BytesIO
from unittest.mock import patch

from bounty_agent.opire_data_source import (
    OpireFetchError,
    _load_opire_rewards,
    fetch_opire_rewards,
)


class OpireDataSourceTests(unittest.TestCase):
    def setUp(self):
        _load_opire_rewards.cache_clear()
        self.payload = [
            {
                "id": "reward-1",
                "title": "Python reward",
                "url": "https://github.com/owner/repo/issues/1",
                "createdAt": 1796500000000,
                "pendingPrice": {"value": 12550, "unit": "USD_CENT"},
                "programmingLanguages": ["Python"],
                "project": {"name": "repo"},
                "claimerUsers": [{"username": "not-returned"}],
                "tryingUsers": [{"username": "also-not-returned"}],
            },
            {
                "id": "reward-2",
                "title": "Rust reward",
                "url": "https://github.com/owner/other/issues/2",
                "createdAt": 1796600000000,
                "pendingPrice": {"value": 500, "unit": "EUR_CENT"},
                "programmingLanguages": ["Rust"],
                "tryingUsers": [],
            },
        ]

    @patch("bounty_agent.opire_data_source.urlopen")
    def test_normalizes_reported_rewards_and_only_exposes_user_counts(self, urlopen):
        urlopen.return_value = BytesIO(json.dumps(self.payload).encode("utf-8"))

        rewards = fetch_opire_rewards(limit=10)

        self.assertEqual([reward.reward_id for reward in rewards], ["reward-1", "reward-2"])
        self.assertEqual(rewards[0].reported_reward.value, 125.5)
        self.assertEqual(rewards[0].reported_reward.currency, "USD")
        self.assertEqual(rewards[0].claimer_count, 1)
        self.assertEqual(rewards[0].trying_count, 1)
        self.assertEqual(rewards[0].project, "repo")
        self.assertNotIn("not-returned", str(rewards))
        self.assertEqual(rewards[1].reported_reward.currency, "EUR_CENT")
        self.assertIsNone(rewards[1].claimer_count)

    @patch("bounty_agent.opire_data_source.urlopen")
    def test_filters_by_language_and_sorts_known_usd_rewards_first(self, urlopen):
        reversed_payload = list(reversed(self.payload))
        urlopen.return_value = BytesIO(json.dumps(reversed_payload).encode("utf-8"))

        rewards = fetch_opire_rewards(limit=10)
        rust_rewards = fetch_opire_rewards(limit=10, language="rust")

        self.assertEqual([reward.reward_id for reward in rewards], ["reward-1", "reward-2"])
        self.assertEqual([reward.reward_id for reward in rust_rewards], ["reward-2"])
        urlopen.assert_called_once()

    @patch("bounty_agent.opire_data_source.urlopen")
    def test_rejects_unexpected_shapes_and_unsafe_urls(self, urlopen):
        urlopen.return_value = BytesIO(json.dumps({"items": []}).encode("utf-8"))
        with self.assertRaisesRegex(OpireFetchError, "expected a JSON list"):
            fetch_opire_rewards()

        self.payload[0]["url"] = "javascript:alert(1)"
        urlopen.return_value = BytesIO(json.dumps(self.payload).encode("utf-8"))
        with self.assertRaisesRegex(OpireFetchError, "HTTPS URL"):
            fetch_opire_rewards()

    def test_rejects_invalid_limits_and_empty_language(self):
        with self.assertRaisesRegex(ValueError, "limit"):
            fetch_opire_rewards(limit=True)
        with self.assertRaisesRegex(ValueError, "language"):
            fetch_opire_rewards(language=" ")


if __name__ == "__main__":
    unittest.main()
