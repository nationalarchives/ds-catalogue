from http import HTTPStatus
from unittest.mock import patch

import responses
from django.conf import settings
from django.core.cache import cache
from django.test import TestCase


def department(id, reference_number, clean_title):
    return {
        "@template": {
            "details": {
                "id": id,
                "referenceNumber": reference_number,
                "cleanTitle": clean_title,
                "summaryTitle": clean_title,
                "level": {"code": 1},
                "group": "tna",
            }
        }
    }


class ExploreViewTests(TestCase):
    """Tests url routing, response codes, context data for the explore view."""

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    @responses.activate
    @patch("app.main.views.fetch_global_notifications", return_value=None)
    def test_explore_view(
        self,
        mock_fetch_global_notifications,
    ):

        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            json={
                "data": [
                    # unordered on purpose to test sorting
                    department("C1", "AB", "Records of the Atomic Energy Authority"),
                    department("C2", "CO", "Records of the Colonial Office"),
                    department("C3", "A", "Records of the Alienation Office"),
                    department("C4", "ADM", "Records of Admiralty"),
                ],
                "errors": [],
                "stats": {
                    "total": 4,
                    "results": 4,
                    "providers": 1,
                    "latency": 31,
                },
                "buckets": [
                    {
                        "name": "group",
                        "entries": [
                            {"value": "tna", "count": 4},
                        ],
                    }
                ],
            },
            status=HTTPStatus.OK,
        )

        # get response
        response = self.client.get("/catalogue/explore/")

        self.assertEqual(response.status_code, HTTPStatus.OK)
        context_data = response.context_data

        # test that the API was called the expected number of times
        self.assertEqual(len(responses.calls), 1)

        # test that the API was called with the expected URL
        url = responses.calls[0].request.url
        self.assertEqual(
            "https://rosetta.test/data/search?filter=level%3ALettercode&filter=group%3Atna&q=%2A&size=1000&from=0",
            url,
        )

        # test that the context contains the expected data
        departments_grouped_by_letter = context_data.get(
            "departments_grouped_by_letter"
        )
        self.assertEqual(
            departments_grouped_by_letter["A"],
            [
                {
                    "code": "A",
                    "name": "Records of the Alienation Office",
                    "url": "/catalogue/explore/C3/",
                },
                {
                    "code": "AB",
                    "name": "Records of the Atomic Energy Authority",
                    "url": "/catalogue/explore/C1/",
                },
                {
                    "code": "ADM",
                    "name": "Records of Admiralty",
                    "url": "/catalogue/explore/C4/",
                },
            ],
        )
        self.assertEqual(
            departments_grouped_by_letter["C"],
            [
                {
                    "code": "CO",
                    "name": "Records of the Colonial Office",
                    "url": "/catalogue/explore/C2/",
                },
            ],
        )
        self.assertEqual(list(departments_grouped_by_letter), ["A", "C"])

        # test that the department list and picker are rendered
        self.assertContains(
            response,
            '<span class="tna-chip tna-chip--green department-list__code">ADM</span>',
        )
        self.assertContains(
            response,
            '<a href="/catalogue/explore/C4/" class="department-list__link">Records of Admiralty</a>',
        )
        self.assertContains(response, 'id="departments-a"')
        self.assertContains(response, 'id="departments-c"')
        self.assertNotContains(response, 'id="departments-b"')
        self.assertContains(response, 'id="tab-a"')
        self.assertNotContains(response, 'id="tab-b"')
        self.assertContains(response, '<span class="subject-picker__disabled">B</span>')

    @responses.activate
    @patch("app.main.views.fetch_global_notifications", return_value=None)
    def test_explore_view_departments_api_error(
        self,
        mock_fetch_global_notifications,
    ):

        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            status=HTTPStatus.INTERNAL_SERVER_ERROR,
        )

        response = self.client.get("/catalogue/explore/")

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(response.context_data.get("departments_grouped_by_letter"), {})
        self.assertNotContains(response, "subject-picker__button")
        self.assertContains(
            response,
            "Departments could not be loaded. Please try again later.",
        )
