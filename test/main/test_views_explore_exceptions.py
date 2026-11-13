from http import HTTPStatus
from unittest.mock import patch

import responses
from django.conf import settings
from django.core.cache import cache
from django.test import TestCase


class ExploreViewExceptionsTests(TestCase):
    """Tests error logging for the explore view"""

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    @responses.activate
    @patch("app.main.views.fetch_global_notifications", return_value=None)
    def test_explore_view_departments_api_returns_invalid_json(
        self,
        mock_fetch_global_notifications,
    ):
        """Test that the explore view handles errors in fetching departments gracefully
        and logs the error.
        Patch the fetch_global_notifications function to return empty values to isolate
        the test to the departments fetching logic."""

        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            status=HTTPStatus.OK,
            body="TEST",  # non-JSON response
        )

        with self.assertLogs("app.main.cache", level="ERROR") as lc:
            response = self.client.get("/catalogue/explore/")
            # The page does not raise an exception
            self.assertEqual(response.status_code, HTTPStatus.OK)
            context_data = response.context_data

        # test error logging
        self.assertIn(
            "ERROR:app.main.cache:Failed to fetch all Departments: Non-JSON response provided",
            lc.output,
        )
        # test that the context contains the expected data
        expected_disabled_letters = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        expected_departments_grouped_by_letter = {
            letter: [] for letter in expected_disabled_letters
        }
        self.assertEqual(
            context_data.get("departments_grouped_by_letter"),
            expected_departments_grouped_by_letter,
        )
        self.assertEqual(
            context_data.get("disabled_letters"), expected_disabled_letters
        )

        # test other error logging for the explore view
        with self.assertLogs("app.lib.api", level="ERROR") as lc:
            _ = self.client.get("/catalogue/explore/")
        self.assertIn(
            "ERROR:app.lib.api:JSON API provided non-JSON response", lc.output
        )
        self.assertIn("ERROR:app.lib.api:Non-JSON response: TEST", lc.output)

    @responses.activate
    @patch("app.main.views.fetch_global_notifications", return_value=None)
    def test_explore_view_departments_api_returns_no_data(
        self,
        mock_fetch_global_notifications,
    ):
        """This test simulates a response from the departments API that has no data
        and no group bucket entries, which the search API treats as no results found.
        It must error out and be handled appropriately."""

        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            json={
                "data": [],
                "errors": [],
                "stats": {
                    "total": 0,
                    "results": 0,
                    "providers": 1,
                    "latency": 31,
                },
                "buckets": [],
            },
            status=HTTPStatus.OK,
        )

        with self.assertLogs("app.main.cache", level="ERROR") as lc:
            response = self.client.get("/catalogue/explore/")
            # The page does not raise an exception
            self.assertEqual(response.status_code, HTTPStatus.OK)
            context_data = response.context_data

        # test error logging
        self.assertIn(
            "ERROR:app.main.cache:Failed to fetch all Departments: No results found",
            lc.output,
        )
        # test that the context contains the expected data
        expected_disabled_letters = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        expected_departments_grouped_by_letter = {
            letter: [] for letter in expected_disabled_letters
        }
        self.assertEqual(
            context_data.get("departments_grouped_by_letter"),
            expected_departments_grouped_by_letter,
        )
        self.assertEqual(
            context_data.get("disabled_letters"), expected_disabled_letters
        )
