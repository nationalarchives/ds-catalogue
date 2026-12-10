from http import HTTPStatus

import responses
from django.conf import settings
from django.core.cache import cache
from django.test import TestCase

from test.utils import patch_collection_choices


class CatalogueSearchViewNestedCollectionFilterTests(TestCase):
    """Tests for the catalogue search view with nested collection filters."""

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    @patch_collection_choices()
    @responses.activate
    def test_search_with_unknown_filter_returns_400(self, mock_get_collection_choices):
        """Tests search with an unknown collection filter."""

        response = self.client.get(
            "/catalogue/search/?collection=DOESNOTEXIST",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        # Leave error page rendering to Nginx; do not return response details.
        self.assertEqual(response.content, b"")

        # Validation must reject the request before the search API is called
        self.assertEqual(len(responses.calls), 0)

    @patch_collection_choices()
    @responses.activate
    def test_cached_collection_returns_no_results(self, mock_get_collection_choices):
        """Test when queried for a cached collection, but no results are returned."""

        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            json={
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
                "aggregations": [
                    {
                        # Special case: api returns single entry for parent "Y" with zero doc_count as dict
                        "name": "longCollection",
                        "total": 0,
                        "other": 0,
                        "entries": {"value": "Y", "doc_count": 0},
                        "Y": {"name": "Y", "total": 0},
                    }
                ],
            },
            status=HTTPStatus.OK,
        )

        response = self.client.get(
            "/catalogue/search/?q=UFO&collection=ADM",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        context_data = response.context_data
        form = context_data.get("form")
        collection_field = form.fields["collection"]
        level_field = form.fields["level"]

        self.assertEqual(len(context_data.get("results")), 0)

        self.assertEqual(
            collection_field.value,
            ["ADM"],
        )
        self.assertEqual(
            collection_field.cleaned,
            ["ADM"],
        )
        self.assertEqual(collection_field.choices_updated, True)
        self.assertEqual(
            collection_field.choices,
            [("ADM", "ADM - Admiralty, Navy, Royal Marines, and Coastguard (0)", None)],
        )

        self.assertEqual(len(collection_field.items), 1)
        self.assertEqual(
            context_data.get("selected_filters"),
            [
                {
                    "label": "Collection: ADM - Admiralty, Navy, Royal Marines, and Coastguard",
                    "href": "?q=UFO",
                    "title": "Remove ADM - Admiralty, Navy, Royal Marines, and Coastguard collection",
                }
            ],
        )

        self.assertEqual(level_field.choices_updated, True)
        # should not reflect configured choices
        self.assertEqual(len(level_field.items), 0)
        self.assertEqual(
            collection_field.more_filter_choices_available,
            False,
        )

        self.assertTrue(response.context_data.get("filters_visible"))
        self.assertTrue(collection_field.is_visible)

    # TODO: FILTER_CHOICES_LIMIT: discuss limit with team
    # @responses.activate
    # def test_search_with_exceeding_limit_returns_error_with_no_results(
    #     self,
    # ):
    #     """Tests filter with exceeding param values."""

    #     # with valid and invalid param values
    #     response = self.client.get(
    #         "/catalogue/search/?collection=value1"
    #         "&collection=value2"
    #         "&collection=value3"
    #         "&collection=value4"
    #         "&collection=value5"
    #         "&collection=value6"
    #     )

    #     form = response.context_data.get("form")
    #     context_data = response.context_data
    #     collection_field = response.context_data.get("form").fields[
    #         "collection"
    #     ]

    #     self.assertFalse(form.is_valid())

    #     # returns None when errors present
    #     self.assertEqual(context_data.get("results"), None)

    #     self.assertEqual(
    #         form.errors,
    #         {
    #             "collection": {
    #                 "text": "Maximum filter choices exceeded. Must be 5 or fewer.",
    #             }
    #         },
    #     )
    #     self.assertEqual(
    #         collection_field.value,
    #         [
    #             "value1",
    #             "value2",
    #             "value3",
    #             "value4",
    #             "value5",
    #             "value6",
    #         ],
    #     )
    #     self.assertEqual(collection_field.cleaned, None)
    #     self.assertEqual(collection_field.choices_updated, True)
    #     # invalid inputs are not shown, so items is empty
    #     self.assertEqual(
    #         collection_field.items,
    #         [],
    #     )
    #     # all inputs including invalid are shown in selected filters
    #     print(context_data.get("selected_filters"))
    #     self.assertEqual(
    #         context_data.get("selected_filters"),
    #         [
    #             {
    #                 "label": "Collection: value1",
    #                 "href": "?collection=value2"
    #                 "&collection=value3"
    #                 "&collection=value4"
    #                 "&collection=value5"
    #                 "&collection=value6",
    #                 "title": "Remove value1 collection",
    #             },
    #             {
    #                 "label": "Collection: value2",
    #                 "href": "?collection=value1"
    #                 "&collection=value3"
    #                 "&collection=value4"
    #                 "&collection=value5"
    #                 "&collection=value6",
    #                 "title": "Remove value2 collection",
    #             },
    #             {
    #                 "label": "Collection: value3",
    #                 "href": "?collection=value1"
    #                 "&collection=value2"
    #                 "&collection=value4"
    #                 "&collection=value5"
    #                 "&collection=value6",
    #                 "title": "Remove value3 collection",
    #             },
    #             {
    #                 "label": "Collection: value4",
    #                 "href": "?collection=value1"
    #                 "&collection=value2"
    #                 "&collection=value3"
    #                 "&collection=value5"
    #                 "&collection=value6",
    #                 "title": "Remove value4 collection",
    #             },
    #             {
    #                 "label": "Collection: value5",
    #                 "href": "?collection=value1"
    #                 "&collection=value2"
    #                 "&collection=value3"
    #                 "&collection=value4"
    #                 "&collection=value6",
    #                 "title": "Remove value5 collection",
    #             },
    #             {
    #                 "label": "Collection: value6",
    #                 "href": "?collection=value1"
    #                 "&collection=value2"
    #                 "&collection=value3"
    #                 "&collection=value4"
    #                 "&collection=value5",
    #                 "title": "Remove value6 collection",
    #             },
    #         ],
    #     )
