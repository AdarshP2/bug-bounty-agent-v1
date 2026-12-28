import json
import unittest
from unittest.mock import patch

from bounty_agent.himalayas_data_source import fetch_himalayas_jobs


class HimalayasSourceTests(unittest.TestCase):
    @patch("bounty_agent.himalayas_data_source.urlopen")
    def test_normalizes_india_listing_and_preserves_application_link(self, urlopen):
        urlopen.return_value.__enter__.return_value.read.return_value = json.dumps({
            "jobs": [{
                "guid": "job-1",
                "title": "Python Contractor",
                "companyName": "Example India",
                "employmentType": "Contractor",
                "locationRestrictions": ["India"],
                "minSalary": 20,
                "maxSalary": 30,
                "currency": "USD",
                "salaryPeriod": "hourly",
                "pubDate": 1798399296,
                "applicationLink": "https://himalayas.app/companies/example/jobs/job-1",
                "description": "<p>Python support</p>",
            }]
        }).encode()
        result = fetch_himalayas_jobs(1, country="India")
        self.assertEqual(result[0].source, "Himalayas")
        self.assertEqual(result[0].candidate_location, "India / remote")
        self.assertEqual(result[0].salary, "20-30 USD /hourly")
        self.assertEqual(result[0].url, "https://himalayas.app/companies/example/jobs/job-1")
        self.assertEqual(result[0].description_text, "Python support")
