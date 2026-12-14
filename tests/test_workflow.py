import unittest

from bounty_agent.models import Reward, normalize_program
from bounty_agent.workflow import discover_opportunities


class DiscoveryWorkflowTests(unittest.TestCase):
    def test_returns_only_programs_with_explicit_bounty_evidence(self):
        bounty_program = normalize_program(
            "hackerone",
            {
                "id": 13,
                "name": "Bounty program",
                "submission_state": "open",
                "offers_bounties": True,
                "targets": {"in_scope": [], "out_of_scope": []},
            },
        )
        non_bounty_program = normalize_program(
            "hackerone",
            {
                "id": 14,
                "name": "No payout evidence",
                "targets": {"in_scope": [], "out_of_scope": []},
            },
        )
        received_platforms = []

        def load_programs(platforms):
            received_platforms.extend(platforms)
            return [bounty_program, non_bounty_program]

        results = discover_opportunities(
            ("hackerone",), program_loader=load_programs
        )

        self.assertEqual(received_platforms, ["hackerone"])
        self.assertEqual([item.program.program_id for item in results], ["13"])
        self.assertTrue(any("verify current program rules" in note for note in results[0].review_notes))

    def test_reward_amount_is_evidence_even_when_bounty_flag_is_missing(self):
        program = normalize_program(
            "intigriti",
            {
                "id": "p-1",
                "name": "Reward record",
                "max_bounty": {"value": 500, "currency": "EUR"},
                "targets": {"in_scope": [], "out_of_scope": []},
            },
        )

        results = discover_opportunities(
            ("intigriti",), program_loader=lambda _: [program]
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].program.max_reward, Reward(500, "EUR"))
        self.assertIn("snapshot includes a maximum reward", results[0].evidence)


if __name__ == "__main__":
    unittest.main()
