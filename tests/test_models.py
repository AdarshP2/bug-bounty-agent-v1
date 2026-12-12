import unittest

from bounty_agent.models import Reward, normalize_program


class NormalizeProgramTests(unittest.TestCase):
    def test_hackerone_scope_retains_submission_and_bounty_eligibility(self):
        program = normalize_program(
            "hackerone",
            {
                "id": 13,
                "handle": "example",
                "name": "Example",
                "submission_state": "open",
                "offers_bounties": True,
                "targets": {
                    "in_scope": [
                        {
                            "asset_identifier": "*.example.com",
                            "asset_type": "WILDCARD",
                            "eligible_for_submission": True,
                            "eligible_for_bounty": False,
                            "max_severity": "high",
                            "integrity_requirement": "high",
                        }
                    ],
                    "out_of_scope": [],
                },
            },
        )

        self.assertEqual(program.program_id, "13")
        self.assertTrue(program.offers_bounties)
        self.assertTrue(program.scopes[0].in_scope)
        self.assertTrue(program.scopes[0].eligible_for_submission)
        self.assertFalse(program.scopes[0].eligible_for_bounty)
        self.assertEqual(program.scopes[0].source_data["integrity_requirement"], "high")

    def test_intigriti_reward_keeps_currency_and_out_of_scope(self):
        program = normalize_program(
            "intigriti",
            {
                "id": "p-1",
                "name": "Example",
                "confidentiality_level": "public",
                "min_bounty": {"value": 50, "currency": "EUR"},
                "max_bounty": {"value": 1000, "currency": "EUR"},
                "targets": {
                    "in_scope": [
                        {"endpoint": "app.example.com", "type": "url", "impact": "Tier 1"}
                    ],
                    "out_of_scope": [
                        {"endpoint": "admin.example.com", "type": "url", "impact": "Out of scope"}
                    ],
                },
            },
        )

        self.assertEqual(program.min_reward, Reward(50, "EUR"))
        self.assertEqual(program.max_reward, Reward(1000, "EUR"))
        self.assertTrue(program.is_public)
        self.assertEqual([scope.in_scope for scope in program.scopes], [True, False])

    def test_invalid_scope_target_is_reported(self):
        with self.assertRaisesRegex(ValueError, "no target"):
            normalize_program(
                "yeswehack",
                {"id": "p-1", "targets": {"in_scope": [{}], "out_of_scope": []}},
            )

    def test_unknown_platform_is_reported(self):
        with self.assertRaisesRegex(ValueError, "Unsupported platform"):
            normalize_program("unknown", {"targets": {}})


if __name__ == "__main__":
    unittest.main()
