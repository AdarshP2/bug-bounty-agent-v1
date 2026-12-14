import unittest
from datetime import datetime, timezone

from bounty_agent.jobs_workflow import JobProfile, discover_remote_jobs
from bounty_agent.remotive_data_source import RemoteJob


def remote_job(job_id, **overrides):
    values = {
        "job_id": str(job_id),
        "title": "Python API Engineer",
        "company": "Example Co",
        "url": f"https://remotive.com/remote-jobs/software-dev/role-{job_id}",
        "category": "Software Development",
        "job_type": "contract",
        "candidate_location": "Worldwide",
        "salary": "$80,000",
        "publication_date": "2026-12-12T00:00:00",
        "fetched_at": "2026-12-13T00:00:00+00:00",
        "description_text": "Build APIs with Python and FastAPI.",
    }
    values.update(overrides)
    return RemoteJob(**values)


class RemoteJobWorkflowTests(unittest.TestCase):
    def test_ranks_with_explainable_skill_sector_location_and_type_matches(self):
        matching = remote_job(1)
        weaker = remote_job(
            2,
            company="Other Co",
            candidate_location="US only",
            job_type="full_time",
            description_text="Work on product design.",
        )
        loader_limits = []

        def load_jobs(limit):
            loader_limits.append(limit)
            return [weaker, matching]

        matches = discover_remote_jobs(
            JobProfile(
                skills=("Python", "FastAPI"),
                sectors=("software",),
                locations=("worldwide",),
                job_types=("contract",),
            ),
            limit=5,
            job_loader=load_jobs,
            as_of=datetime(2026, 12, 13, tzinfo=timezone.utc),
        )

        self.assertEqual(loader_limits, [100])
        self.assertEqual([match.job.job_id for match in matches], ["1", "2"])
        self.assertEqual(matches[0].score, 80)
        self.assertEqual(matches[0].matched_skills, ("Python", "FastAPI"))
        self.assertTrue(any("Visa sponsorship" in note for note in matches[0].review_notes))
        self.assertTrue(any("Remotive" in note for note in matches[0].review_notes))

    def test_rejects_bad_limit_and_naive_time(self):
        with self.assertRaisesRegex(ValueError, "limit"):
            discover_remote_jobs(limit=0)
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            discover_remote_jobs(as_of=datetime(2026, 12, 13))

    def test_deduplicates_and_trims_user_profile_terms(self):
        matches = discover_remote_jobs(
            JobProfile(skills=("Python", " python ", " ", "FastAPI")),
            job_loader=lambda _: [remote_job(1)],
            as_of=datetime(2026, 12, 13, tzinfo=timezone.utc),
        )
        self.assertEqual(matches[0].matched_skills, ("Python", "FastAPI"))
        self.assertEqual(matches[0].score, 30)

    def test_future_publication_timestamp_does_not_get_freshness_points(self):
        matches = discover_remote_jobs(
            job_loader=lambda _: [
                remote_job(
                    1,
                    publication_date="2026-12-14T00:00:00",
                    description_text="Unrelated role.",
                    category=None,
                )
            ],
            as_of=datetime(2026, 12, 13, tzinfo=timezone.utc),
        )
        self.assertEqual(matches[0].score, 0)
        self.assertEqual(matches[0].evidence, ())


if __name__ == "__main__":
    unittest.main()
