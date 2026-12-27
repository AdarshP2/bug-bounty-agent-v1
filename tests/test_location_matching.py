import unittest

from bounty_agent.location_matching import location_matches


class LocationMatchingTests(unittest.TestCase):
    def test_matches_common_country_aliases_without_substring_false_positives(self):
        self.assertTrue(location_matches("USA", "Remote - United States"))
        self.assertTrue(location_matches("UK", "London, United Kingdom"))
        self.assertTrue(location_matches("India", "India, Remote"))
        self.assertFalse(location_matches("US", "Australia"))

    def test_matches_remote_labels(self):
        self.assertTrue(location_matches("Worldwide", "Remote - Europe"))
        self.assertTrue(location_matches("remote", "Global"))
        self.assertFalse(location_matches("India", "Remote - Europe"))
