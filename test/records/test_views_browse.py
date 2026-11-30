from http import HTTPStatus
from unittest.mock import patch

import responses
from django.conf import settings
from django.test import TestCase
from django.urls import resolve

from app.records.models import Record

DEPARTMENT_RESPONSE = {
    "data": [
        {
            "@template": {
                "details": {
                    "id": "C38",
                    "referenceNumber": "BT",
                    "cleanTitle": "Records of the Board of Trade",
                    "summaryTitle": "Records of the Board of Trade",
                    "physicalDescription": "402 series",
                    "level": {"code": 1, "value": "Lettercode"},
                    "groupArray": [{"value": "tna"}],
                    "source": "CAT",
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


SERIES_RESPONSE = {
    "data": [
        {
            "@template": {
                "details": {
                    "id": "C3044",
                    "referenceNumber": "BT 1",
                    "cleanTitle": "Board of Trade: General In-letters and Files",
                    "summaryTitle": "Board of Trade: General In-letters and Files",
                    "description": {
                        "raw": "<scopecontent><p>This series contains the great majority of in-letters.</p></scopecontent>",
                    },
                    "dateCovering": "1791-1863",
                    "physicalDescription": "569 boxes and volumes",
                    "level": {"code": 3, "value": "Series"},
                    "groupArray": [{"value": "aggregation"}, {"value": "tna"}],
                    "source": "CAT",
                }
            }
        }
    ]
}


def child(id, title, date_covering, level_code, reference_number=None):
    details = {
        "id": id,
        "cleanTitle": title,
        "summaryTitle": title,
        "dateCovering": date_covering,
        "level": {"code": level_code},
        "groupArray": [{"value": "tna"}],
    }
    if reference_number:
        details["referenceNumber"] = reference_number
    return {"@template": {"details": details}}


CHILDREN_RESPONSE = {
    "data": [
        # divisions and series can both be directly below a department
        child("C462", "Central administrative records", "1697-1992", 2),
        child("C3044", "Board of Trade: General In-letters and Files", "1791-1863", 3),
    ],
    "stats": {"total": 28, "results": 2},
    "buckets": [{"name": "group", "entries": [{"value": "tna", "count": 28}]}],
}


@patch(
    "app.records.mixins.get_department_count",
    return_value=2,
)
@patch("app.records.mixins.fetch_global_notifications", return_value=None)
class BrowseViewTests(TestCase):
    """Tests url routing, response codes, context data for the browse view."""

    def test_browse_url_resolves(self, *mocks):
        resolver = resolve("/catalogue/explore/C38/")

        self.assertEqual(resolver.view_name, "records:browse")
        self.assertEqual(resolver.kwargs["id"], "C38")

    @responses.activate
    def test_browse_view(self, *mocks):
        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/get",
            json=DEPARTMENT_RESPONSE,
            status=HTTPStatus.OK,
        )
        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            json=CHILDREN_RESPONSE,
            status=HTTPStatus.OK,
        )

        response = self.client.get("/catalogue/explore/C38/")

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(response.resolver_match.view_name, "records:browse")

        # test that the API was called with the expected URLs
        self.assertEqual(len(responses.calls), 2)
        self.assertEqual(
            responses.calls[1].request.url,
            "https://rosetta.test/data/search?filter=parent.%40admin.id%3AC38&q=%2A&size=10&sort=title%3Aasc&from=0",
        )

        # test that the context contains the expected data
        context_data = response.context_data
        self.assertIsInstance(context_data.get("record"), Record)
        self.assertEqual(
            [child.id for child in context_data.get("children")],
            ["C462", "C3044"],
        )
        self.assertEqual(context_data.get("department_count"), 2)
        self.assertEqual(
            [item["number"] for item in context_data.get("pagination")["items"]],
            ["1", "2", "3"],
        )

        # test that the page is rendered
        self.assertContains(
            response,
            '<span class="tna-chip tna-chip--green">Department</span>',
        )
        self.assertContains(
            response,
            '<h1 class="tna-heading-xl tna-!--margin-top-xs">Records of the Board of Trade</h1>',
        )
        self.assertContains(
            response,
            '<a href="/catalogue/" class="tna-breadcrumbs__link" itemprop="item"><span itemprop="name">Catalogue</span></a>',
            html=True,
        )
        self.assertContains(
            response,
            '<a href="/catalogue/explore/" class="tna-breadcrumbs__link" itemprop="item"><span itemprop="name">Explore the catalogue</span></a>',
            html=True,
        )
        self.assertContains(
            response,
            '<a href="/catalogue/explore/" class="browse-hierarchy__link">The National Archives</a>',
        )
        self.assertContains(response, "Explore all records from this department")
        self.assertContains(response, "2 departments")
        self.assertContains(response, "402 series")
        self.assertContains(
            response,
            '<a href="/catalogue/id/C38/" class="browse-hierarchy__description-link">View department description</a>',
        )
        self.assertContains(
            response,
            '<span class="tna-chip tna-chip--green browse-hierarchy__code">BT</span>',
        )
        self.assertContains(
            response,
            '<a href="/catalogue/explore/C462/" class="browse-hierarchy__link">Central administrative records</a>',
        )
        self.assertContains(
            response,
            '<a href="/catalogue/id/C3044/records/" class="browse-hierarchy__link">Board of Trade: General In-letters and Files</a>',
        )
        self.assertContains(response, "1697-1992")
        self.assertContains(
            response,
            '<span class="browse-hierarchy__level">Division</span>',
        )
        self.assertContains(
            response,
            '<span class="browse-hierarchy__level">Series</span>',
        )
        self.assertNotContains(response, "browse-summary")

    @responses.activate
    def test_browse_view_series_not_found(self, *mocks):
        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/get",
            json=SERIES_RESPONSE,
            status=HTTPStatus.OK,
        )
        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            json=CHILDREN_RESPONSE,
            status=HTTPStatus.OK,
        )

        response = self.client.get("/catalogue/explore/C3044/")

        self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)
        # test that the records below are not fetched
        self.assertEqual(len(responses.calls), 1)

    @responses.activate
    def test_browse_view_no_records_below(self, *mocks):
        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/get",
            json=DEPARTMENT_RESPONSE,
            status=HTTPStatus.OK,
        )
        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            json=NO_RESULTS_RESPONSE,
            status=HTTPStatus.OK,
        )

        response = self.client.get("/catalogue/explore/C38/")

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(len(responses.calls), 2)
        self.assertEqual(response.context_data.get("children"), [])
        self.assertIsNone(response.context_data.get("pagination"))

    def test_browse_view_invalid_page(self, *mocks):
        for page in ("abc", "0", "-1", "1001"):
            with self.subTest(page=page):
                response = self.client.get(f"/catalogue/explore/C38/?page={page}")
                self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)

    @responses.activate
    def test_browse_view_page_out_of_range(self, *mocks):
        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/get",
            json=DEPARTMENT_RESPONSE,
            status=HTTPStatus.OK,
        )
        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            json=CHILDREN_RESPONSE,
            status=HTTPStatus.OK,
        )

        response = self.client.get("/catalogue/explore/C38/?page=4")

        self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)

    @responses.activate
    def test_browse_view_non_tna_record(self, *mocks):
        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/get",
            json={
                "data": [
                    {
                        "@template": {
                            "details": {
                                "id": "A13530600",
                                "title": "Test Title",
                                "source": "ARCHON",
                            }
                        }
                    }
                ]
            },
            status=HTTPStatus.OK,
        )

        response = self.client.get("/catalogue/explore/A13530600/")

        self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)
