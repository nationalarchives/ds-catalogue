from http import HTTPStatus

import responses
from django.conf import settings
from django.core.cache import cache
from django.test import TestCase

from app.search.constants import FieldsConstant
from test.utils import patch_collection_choices


class CatalogueSearchViewLevelFilterTests(TestCase):
    """Mainly tests the context.
    Level filter is only available for tna group."""

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    @patch_collection_choices()
    @responses.activate
    def test_search_with_valid_level_filters(self, mock_collection_choices):
        """Test level filter with valid param value."""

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
                "aggregations": [
                    {
                        "name": "level",
                        "entries": [
                            {"value": "Lettercode", "doc_count": 100},
                        ],
                        "total": 100,
                        "other": 0,
                    }
                ],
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

        # valid level params, Department->Lettercode replacement
        response = self.client.get(
            "/catalogue/search/?q=ufo&level=Department&level=Division"
        )
        form = response.context_data.get("form")
        level_field = response.context_data.get("form").fields[FieldsConstant.LEVEL]

        self.assertTrue(form.is_valid())

        self.assertEqual(level_field.value, ["Department", "Division"])
        self.assertEqual(
            level_field.cleaned,
            ["Department", "Division"],
        )
        self.assertEqual(level_field.choices_updated, True)
        # queried valid values without their response have a count of 0
        # shows Lettercode to Deparment replacement
        self.assertEqual(
            level_field.items,
            [
                {
                    "text": "Department (100)",
                    "value": "Department",
                    "checked": True,
                },
                {"text": "Division (0)", "value": "Division", "checked": True},
            ],
        )
        self.assertEqual(
            response.context_data.get("selected_filters"),
            [
                {
                    "label": "Level: Department",
                    "href": "?q=ufo&level=Division",
                    "title": "Remove Department level",
                },
                {
                    "label": "Level: Division",
                    "href": "?q=ufo&level=Department",
                    "title": "Remove Division level",
                },
            ],
        )

        self.assertTrue(response.context_data.get("filters_visible"))
        self.assertTrue(level_field.is_visible)

        self.assertEqual(
            response.context_data.get("show_banner_for_filters_not_applied"),
            False,
        )

    @patch_collection_choices()
    @responses.activate
    def test_search_with_unknown_filter_returns_400(
        self,
        mock_collection_choices,
    ):
        """Tests search with an unknown level filter."""

        # with valid and invalid param values
        response = self.client.get("/catalogue/search/?level=DOESNOTEXIST")

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        # Leave error page rendering to Nginx; do not return response details.
        self.assertEqual(response.content, b"")

        # Validation must reject the request before the search API is called
        self.assertEqual(len(responses.calls), 0)
