from http import HTTPStatus
from unittest.mock import patch

import responses
from django.conf import settings
from django.test import TestCase

HIERARCHY = [
    {
        "@admin": {"id": "C38"},
        "identifier": [{"reference_number": "BT"}],
        "level": {"code": 1},
        "summary": {"title": "Records of the Board of Trade"},
    },
    {
        "@admin": {"id": "C462"},
        "level": {"code": 2},
        "summary": {"title": "Central administrative records"},
    },
    {
        "@admin": {"id": "C3044"},
        "identifier": [{"reference_number": "BT 1"}],
        "level": {"code": 3},
        "summary": {"title": "Board of Trade: General In-letters and Files"},
    },
]

PIECE_RESPONSE = {
    "data": [
        {
            "@template": {
                "details": {
                    "id": "C3381872",
                    "referenceNumber": "BT 1/2",
                    "cleanTitle": "B",
                    "summaryTitle": "B",
                    "dateCovering": "1791 Oct. - 1792 Mar.",
                    "level": {"code": 6, "value": "Piece"},
                    "groupArray": [{"value": "record"}, {"value": "tna"}],
                    "source": "CAT",
                    "@hierarchy": HIERARCHY,
                    "@previous": {
                        "@admin": {"id": "C3381871"},
                        "identifier": [{"reference_number": "BT 1/1"}],
                        "level": {"code": 6},
                    },
                    "@next": {
                        "@admin": {"id": "C3381873"},
                        "identifier": [{"reference_number": "BT 1/3"}],
                        "level": {"code": 6},
                        "summary": {"title": "C"},
                    },
                }
            }
        }
    ]
}

SERIES_RESPONSE = {
    "data": [
        {
            "@template": {
                "details": {
                    "id": "C3044",
                    "referenceNumber": "BT 1",
                    "cleanTitle": "Board of Trade: General In-letters and Files",
                    "summaryTitle": "Board of Trade: General In-letters and Files",
                    "level": {"code": 3, "value": "Series"},
                    "groupArray": [{"value": "aggregation"}, {"value": "tna"}],
                    "source": "CAT",
                    "@hierarchy": HIERARCHY,
                }
            }
        }
    ]
}

NO_RESULTS_RESPONSE = {
    "data": [],
    "stats": {"total": 0, "results": 0},
    "buckets": [],
}


@patch("app.records.views.get_department_count", return_value=2)
class RecordDetailHierarchyTests(TestCase):
    """Tests the catalogue hierarchy on the record details page."""

    @responses.activate
    def test_piece_hierarchy(self, *mocks):
        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/get",
            json=PIECE_RESPONSE,
            status=HTTPStatus.OK,
        )
        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            json=NO_RESULTS_RESPONSE,
            status=HTTPStatus.OK,
        )

        response = self.client.get("/catalogue/id/C3381872/")

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertFalse(response.context_data.get("has_child_records"))

        # test that the hierarchy links to the details of each ancestor
        self.assertContains(response, "2 departments")
        self.assertContains(
            response,
            '<a href="/catalogue/id/C462/" class="browse-hierarchy__link">Central administrative records</a>',
        )
        self.assertContains(
            response,
            '<a href="/catalogue/id/C3044/" class="browse-hierarchy__link">Board of Trade: General In-letters and Files</a>',
        )
        self.assertContains(
            response,
            '<p class="browse-hierarchy__label">This record:</p>',
        )

        # test that the previous and next records are linked
        self.assertContains(
            response,
            '<a href="/catalogue/id/C3381871/" class="browse-hierarchy__adjacent-link">&lt; Previous record</a>',
        )
        self.assertContains(
            response,
            '<a href="/catalogue/id/C3381873/" class="browse-hierarchy__adjacent-link">Next record &gt;</a>',
        )

        # test that the tree replaces the catalogue hierarchy accordion
        self.assertNotContains(response, "record-hierarchy")

        # test that there are no tabs when there are no records below
        self.assertNotContains(response, "tna-secondary-navigation")

    @responses.activate
    def test_series_links_to_records_in_this_series(self, *mocks):
        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/get",
            json=SERIES_RESPONSE,
            status=HTTPStatus.OK,
        )

        response = self.client.get("/catalogue/id/C3044/")

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertTrue(response.context_data.get("has_child_records"))
        self.assertContains(response, "Full record description")
        self.assertContains(response, "Records in this series")
        self.assertContains(
            response,
            '<a href="/catalogue/id/C3044/records/">View all records in this series</a>',
        )
        self.assertNotContains(response, "browse-hierarchy__adjacent")
