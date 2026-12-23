from http import HTTPStatus

import responses
from django.conf import settings
from django.core.cache import cache
from django.test import TestCase

from app.search.constants import FieldsConstant
from app.search.forms import CatalogueSearchTnaForm
from test.utils import mock_collection_choices


class CatalogueSearchViewSortParamTests(TestCase):
    """Mainly tests the context.
    Sort param is available for all groups."""

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    @mock_collection_choices()
    @responses.activate
    def test_catalogue_search_context_with_sort_param(self, mock_collection_choices):

        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            json={
                "data": [
                    {
                        "@template": {
                            "details": {
                                "id": "C123456",
                                "source": "CAT",
                            }
                        }
                    }
                ],
                "aggregations": [],
                "buckets": [
                    {
                        "name": "group",
                        "entries": [
                            {"value": "tna", "count": 1},
                        ],
                    }
                ],
                "stats": {
                    "total": 26008838,
                    "results": 20,
                },
            },
            status=HTTPStatus.OK,
        )

        response = self.client.get("/catalogue/search/?sort=title:asc")
        sort_field = response.context_data.get("form").fields["sort"]

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(sort_field.id, "id_sort")
        self.assertEqual(sort_field.name, "sort")
        self.assertEqual(sort_field.value, "title:asc")
        self.assertEqual(sort_field.cleaned, "title:asc")
        self.assertEqual(
            sort_field.items,
            [
                {
                    "text": "Relevance",
                    "value": "",
                },
                {
                    "text": "Date (newest first)",
                    "value": "dateCovering:desc",
                },
                {"text": "Date (oldest first)", "value": "dateCovering:asc"},
                {"text": "Title (A–Z)", "value": "title:asc", "checked": True},
                {"text": "Title (Z–A)", "value": "title:desc"},
            ],
        )
        self.assertEqual(response.context_data.get("selected_filters"), [])
        self.assertTrue(response.context_data.get("filters_visible"))

    @mock_collection_choices()
    def test_search_with_invalid_sort(self, mock_collection_choices):
        """Tests invalid sort param returns base form with errors."""

        response = self.client.get("/catalogue/search/?sort=INVALID")
        form = response.context_data.get("form")
        sort_field = response.context_data.get("form").fields[FieldsConstant.SORT]

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertIsInstance(form, CatalogueSearchTnaForm)
        self.assertFalse(form.is_valid())
        self.assertEqual(
            form.errors,
            {
                "sort": {
                    "text": "sort: Enter a valid choice. [INVALID] is not one of the available choices. Valid choices are [, dateCovering:desc, dateCovering:asc, title:asc, title:desc]",
                    "href": "#id_sort",
                }
            },
        )
        self.assertEqual(form.non_field_errors, [])
        self.assertEqual(sort_field.value, "INVALID")
        self.assertEqual(sort_field.cleaned, None)
        self.assertEqual(
            sort_field.error,
            {
                "text": "sort: Enter a valid choice. [INVALID] is not one of the available choices. Valid choices are [, dateCovering:desc, dateCovering:asc, title:asc, title:desc]"
            },
        )
        self.assertEqual(response.context_data.get("selected_filters"), [])
        self.assertFalse(response.context_data.get("filters_visible"))

        self.assertEqual(
            response.context_data.get("show_banner_for_filters_not_applied"),
            False,
        )

    @mock_collection_choices()
    def test_filters_visible_with_invalid_sort_and_display(
        self, mock_collection_choices
    ):
        """Tests filters_visible is False when both sort and display params are invalid."""

        response = self.client.get("/catalogue/search/?sort=INVALID&display=INVALID")
        form = response.context_data.get("form")

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertFalse(form.is_valid())

        self.assertEqual(response.context_data.get("selected_filters"), [])
        self.assertFalse(response.context_data.get("filters_visible"))

        self.assertEqual(
            response.context_data.get("show_banner_for_filters_not_applied"),
            False,
        )
