import unittest
from unittest.mock import patch

from bounty_agent.cache import ttl_cache


class TTLCacheTests(unittest.TestCase):
    @patch("bounty_agent.cache.monotonic")
    def test_expires_values_and_returns_isolated_copies(self, monotonic):
        clock = [0.0]
        monotonic.side_effect = lambda: clock[0]
        calls = []

        @ttl_cache(ttl_seconds=10)
        def load(value):
            calls.append(value)
            return {"items": [value]}

        first = load("source")
        first["items"].append("caller mutation")
        self.assertEqual(load("source"), {"items": ["source"]})
        self.assertEqual(calls, ["source"])

        clock[0] = 10.0
        self.assertEqual(load("source"), {"items": ["source"]})
        self.assertEqual(calls, ["source", "source"])

    def test_does_not_cache_failures_or_unhashable_arguments(self):
        calls = []
        failures_remaining = [1]

        @ttl_cache(ttl_seconds=10)
        def load(value):
            calls.append(value)
            if value == "fail" and failures_remaining[0]:
                failures_remaining[0] -= 1
                raise RuntimeError("upstream unavailable")
            return value

        with self.assertRaisesRegex(RuntimeError, "upstream unavailable"):
            load("fail")
        self.assertEqual(load("fail"), "fail")
        self.assertEqual(load(["unhashable"]), ["unhashable"])
        self.assertEqual(load(["unhashable"]), ["unhashable"])
        self.assertEqual(calls, ["fail", "fail", ["unhashable"], ["unhashable"]])

    def test_cache_keys_do_not_alias_booleans_and_integers(self):
        @ttl_cache(ttl_seconds=10)
        def validate(value):
            if isinstance(value, bool):
                raise ValueError("boolean is not an integer input")
            return value

        self.assertEqual(validate(1), 1)
        with self.assertRaisesRegex(ValueError, "boolean"):
            validate(True)

    def test_rejects_nonpositive_limits(self):
        with self.assertRaisesRegex(ValueError, "ttl_seconds"):
            ttl_cache(ttl_seconds=0)
        with self.assertRaisesRegex(ValueError, "max_entries"):
            ttl_cache(ttl_seconds=1, max_entries=0)


if __name__ == "__main__":
    unittest.main()
