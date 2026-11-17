from http import HTTPStatus
from unittest.mock import patch

import responses
from django.conf import settings
from django.test import TestCase
from django.urls import resolve

from app.records.browse import has_children
from app.records.models import Record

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
                    "@hierarchy": [
                        {
                            "@admin": {"id": "C38"},
                            "identifier": [{"reference_number": "BT"}],
                            "level": {"code": 1},
                            "summary": {"title": "Records of the Board of Trade"},
                        },
                        # divisions have no reference number
                        {
                            "@admin": {"id": "C462"},
                            "level": {"code": 2},
                            "summary": {"title": "Central administrative records"},
                        },
                        {
                            "@admin": {"id": "C3044"},
                            "identifier": [{"reference_number": "BT 1"}],
                            "level": {"code": 3},
                            "summary": {
                                "title": "Board of Trade: General In-letters and Files"
                            },
                        },
                    ],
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
        child("C66343", "Charters and Letters Patent", None, 4),
        child("C3381871", "A", "1791 Sept. - Nov.", 6, "BT 1/1"),
    ],
    "stats": {"total": 564, "results": 2},
    "buckets": [{"name": "group", "entries": [{"value": "tna", "count": 564}]}],
}

DEPARTMENTS_GROUPED_BY_LETTER = {
    "A": [{"code": "A", "name": "Records of the Alienation Office", "url": ""}],
    "B": [{"code": "BT", "name": "Records of the Board of Trade", "url": ""}],
}


@patch(
    "app.records.mixins.get_departments_grouped_by_letter",
    return_value=DEPARTMENTS_GROUPED_BY_LETTER,
)
@patch("app.records.mixins.fetch_global_notifications", return_value=None)
class ChildRecordsViewTests(TestCase):
    """Tests url routing, response codes, context data for the child records view."""

    def test_child_records_url_resolves(self, *mocks):
        resolver = resolve("/catalogue/id/C3044/records/")

        self.assertEqual(resolver.view_name, "records:child_records")
        self.assertEqual(resolver.kwargs["id"], "C3044")

    @responses.activate
    def test_child_records_view(self, *mocks):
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

        response = self.client.get("/catalogue/id/C3044/records/")

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(response.resolver_match.view_name, "records:child_records")

        # test that the API was called with the expected URLs
        self.assertEqual(len(responses.calls), 2)
        self.assertEqual(
            responses.calls[1].request.url,
            "https://rosetta.test/data/search?filter=parent.%40admin.id%3AC3044&q=%2A&size=10&sort=title%3Aasc&from=0",
        )

        # test that the context contains the expected data
        context_data = response.context_data
        self.assertEqual(
            [child.id for child in context_data.get("children")],
            ["C66343", "C3381871"],
        )
        self.assertTrue(context_data.get("has_child_records"))
        self.assertEqual(
            context_data.get("pagination")["items"][-1]["number"],
            "57",
        )

        # test that the tabs are rendered
        self.assertContains(response, "Full record description")
        self.assertContains(response, "Records in this series")
        self.assertNotContains(response, "What is this page?")

        # test that the page is rendered
        self.assertContains(
            response,
            '<h1 class="tna-heading-xl tna-!--margin-top-xs">Board of Trade: General In-letters and Files</h1>',
        )
        self.assertContains(
            response,
            '<a href="/catalogue/id/C3044/">View full record description</a>',
        )
        self.assertContains(response, "About the records in this series")
        self.assertContains(
            response, "This series contains the great majority of in-letters."
        )
        self.assertContains(response, "<dd>569 boxes and volumes</dd>")

        # test that the hierarchy includes divisions and the current record
        self.assertContains(response, "2 departments")
        self.assertContains(
            response,
            '<a href="/catalogue/id/C38/records/" class="browse-hierarchy__link">Records of the Board of Trade</a>',
        )
        self.assertContains(
            response,
            '<a href="/catalogue/id/C462/records/" class="browse-hierarchy__link">Central administrative records</a>',
        )
        self.assertContains(
            response,
            '<p class="browse-hierarchy__label">This series:</p>',
        )

        # test that sub-series open their records tab and pieces open the record
        self.assertContains(
            response,
            '<a href="/catalogue/id/C66343/records/" class="browse-hierarchy__link">Charters and Letters Patent</a>',
        )
        self.assertContains(
            response,
            '<a href="/catalogue/id/C3381871/" class="browse-hierarchy__link">A</a>',
        )

    @responses.activate
    def test_child_records_view_no_records_below(self, *mocks):
        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/get",
            json=SERIES_RESPONSE,
            status=HTTPStatus.OK,
        )
        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            json=NO_RESULTS_RESPONSE,
            status=HTTPStatus.OK,
        )

        response = self.client.get("/catalogue/id/C3044/records/")

        self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)

    def test_child_records_view_invalid_page(self, *mocks):
        for page in ("abc", "0", "1001"):
            with self.subTest(page=page):
                response = self.client.get(f"/catalogue/id/C3044/records/?page={page}")
                self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)


class HasChildrenTests(TestCase):
    """Tests whether a record has any records directly below it."""

    def record(self, level_code, group_values):
        return Record(
            {
                "id": "C1",
                "level": {"code": level_code},
                "groupArray": [{"value": value} for value in group_values],
            }
        )

    @responses.activate
    def test_aggregation_has_children(self):
        self.assertTrue(has_children(self.record(3, ["aggregation", "tna"])))
        self.assertEqual(len(responses.calls), 0)

    @responses.activate
    def test_item_has_no_children(self):
        self.assertFalse(has_children(self.record(7, ["record", "tna"])))
        self.assertEqual(len(responses.calls), 0)

    @responses.activate
    def test_non_tna_record_has_no_children(self):
        self.assertFalse(has_children(self.record(3, ["aggregation"])))
        self.assertEqual(len(responses.calls), 0)

    @responses.activate
    def test_piece_with_items_has_children(self):
        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            json=CHILDREN_RESPONSE,
            status=HTTPStatus.OK,
        )

        self.assertTrue(has_children(self.record(6, ["record", "tna"])))
        self.assertEqual(len(responses.calls), 1)

    @responses.activate
    def test_piece_without_items_has_no_children(self):
        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            json=NO_RESULTS_RESPONSE,
            status=HTTPStatus.OK,
        )

        self.assertFalse(has_children(self.record(6, ["record", "tna"])))

    @responses.activate
    def test_piece_api_error_has_no_children(self):
        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            status=HTTPStatus.INTERNAL_SERVER_ERROR,
        )

        with self.assertLogs("app.records.browse", level="WARNING"):
            self.assertFalse(has_children(self.record(6, ["record", "tna"])))
