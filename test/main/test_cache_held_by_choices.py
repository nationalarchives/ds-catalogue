from http import HTTPStatus

import responses
from django.conf import settings
from django.core.cache import cache
from django.test import TestCase

from app.main.cache import get_held_by_choices


class CacheHeldByChoicesTests(TestCase):
    """Tests building and caching of held by choices."""

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    @responses.activate
    def test_get_held_by_choices(self):
        """Tests the build and caching of all held by choices."""

        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            json={
                "buckets": [
                    {
                        "name": "group",
                        "entries": [
                            {"value": "nonTna", "count": 1},
                        ],
                    }
                ],
                "stats": {
                    "total": 26008838,
                    "results": 20,
                },
                "aggregations": [
                    {
                        "name": "longHeldBy",
                        "total": 1000,
                        "other": 0,
                        "entries": [
                            {
                                "value": "Labour History Archive and Study Centre (People's History Museum/University of Central Lancashire)",
                                "doc_count": 100,
                            },
                            {"value": "Foster + Partners", "doc_count": 10},
                        ],
                    }
                ],
            },
            status=HTTPStatus.OK,
        )

        self.assertIsNone(cache.get("HELD_BY_CHOICES"))
        # Trigger the cache by calling get_held_by_choices()
        all_held_by_choices = get_held_by_choices()

        # check returned choices
        self.assertEqual(len(all_held_by_choices), 2)
        self.assertIn(
            (
                "Labour History Archive and Study Centre (People's History Museum/University of Central Lancashire)",
                "Labour History Archive and Study Centre (People's History Museum/University of Central Lancashire)",
            ),
            all_held_by_choices,
        )
        self.assertIn(("Foster + Partners", "Foster + Partners"), all_held_by_choices)

        # Check that the held by choices are cached
        cached_held_by_choices = cache.get("HELD_BY_CHOICES")

        self.assertEqual(len(cached_held_by_choices), 2)
        self.assertIn(
            (
                "Labour History Archive and Study Centre (People's History Museum/University of Central Lancashire)",
                "Labour History Archive and Study Centre (People's History Museum/University of Central Lancashire)",
            ),
            cached_held_by_choices,
        )
        self.assertIn(
            ("Foster + Partners", "Foster + Partners"), cached_held_by_choices
        )

    @responses.activate
    def test_get_held_by_choices_raises_error_invalid_api_response(self):
        """Test that get_held_by_choices raises an error when the API response is invalid."""

        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            json={
                "buckets": [
                    {
                        "name": "group",
                        "entries": [
                            {"value": "nonTna", "count": 1},
                        ],
                    }
                ],
                "stats": {
                    "total": 26008838,
                    "results": 20,
                },
                "aggregations": [],
            },
            status=HTTPStatus.OK,
        )

        with self.assertRaisesMessage(Exception, "list index out of range"):
            with self.assertLogs("app.main.cache", level="ERROR") as lc:
                self.assertIsNone(cache.get("HELD_BY_CHOICES"))
                # Trigger the cache by calling get_held_by_choices()
                _ = get_held_by_choices()

        self.assertIn(
            "ERROR:app.main.cache:Failed to fetch all Held By entries: list index out of range",
            lc.output,
        )

        # verify choices are not cached due to the invalid API response
        self.assertIsNone(cache.get("HELD_BY_CHOICES"))

    @responses.activate
    def test_reject_empty_api_response_before_caching(self):
        """Test that an empty API response is rejected before caching."""

        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            json={
                "buckets": [
                    {
                        "name": "group",
                        "entries": [
                            {"value": "nonTna", "count": 1},
                        ],
                    }
                ],
                "stats": {
                    "total": 26008838,
                    "results": 20,
                },
                "aggregations": [
                    {
                        "name": "longHeldBy",
                        "total": 1000,
                        "other": 0,
                        "entries": [],
                    }
                ],
            },
            status=HTTPStatus.OK,
        )

        self.assertIsNone(cache.get("HELD_BY_CHOICES"))

        with self.assertLogs("app.main.cache", level="WARNING") as lc:
            # Trigger the cache by calling get_held_by_choices()
            all_held_by_choices = get_held_by_choices()

        self.assertCountEqual(
            [
                "WARNING:app.main.cache:No Held By entries were fetched from the API. Cannot prepare held by choices for caching."
            ],
            lc.output,
        )

        # check returned choices
        self.assertEqual(len(all_held_by_choices), 0)

        # Verify that the cache is still empty after the empty API response
        self.assertIsNone(cache.get("HELD_BY_CHOICES"))
