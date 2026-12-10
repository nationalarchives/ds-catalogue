from http import HTTPStatus

import responses
from django.conf import settings
from django.core.cache import cache
from django.test import TestCase

from app.search.forms import (
    CatalogueSearchNonTnaForm,
    FieldsConstant,
)
from test.utils import patch_held_by_choices


class CatalogueSearchViewGroupParamTests(TestCase):
    """Mainly tests the context.
    Group param decides which form to use."""

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    @patch_held_by_choices()
    @responses.activate
    def test_catalogue_search_context_with_non_tna_group(self, mock_held_by_choices):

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
                        "name": "longHeldBy",
                        "entries": [
                            {
                                "value": "Devon Archives and Local Studies Service (South West Heritage Trust)",
                                "doc_count": 1,
                            },
                            {
                                "value": "National Library of Wales: Department of Collection Services",
                                "doc_count": 1,
                            },
                        ],
                    }
                ],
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
            },
            status=HTTPStatus.OK,
        )

        response = self.client.get("/catalogue/search/?group=nonTna")

        form = response.context_data.get("form")
        group_field = form.fields[FieldsConstant.GROUP]

        self.assertEqual(response.status_code, HTTPStatus.OK)

        self.assertIsInstance(form, CatalogueSearchNonTnaForm)
        self.assertEqual(form.errors, {})
        self.assertEqual(len(form.fields), 9)
        non_tna_field_names = [
            FieldsConstant.GROUP,
            FieldsConstant.Q,
            FieldsConstant.SORT,
            FieldsConstant.FILTER_LIST,
            FieldsConstant.DISPLAY,
            FieldsConstant.COVERING_DATE_FROM,
            FieldsConstant.COVERING_DATE_TO,
            FieldsConstant.HELD_BY,
            FieldsConstant.REFERENCE_NUMBER,
        ]

        non_tna_form_field_names = list(form.fields.keys())

        self.assertEqual(non_tna_form_field_names, non_tna_field_names)

        self.assertEqual(group_field.name, "group")
        self.assertEqual(
            group_field.value,
            "nonTna",
        )
        self.assertEqual(
            group_field.cleaned,
            "nonTna",
        )

        self.assertEqual(
            group_field.items,
            [
                {
                    "text": "Records at the National Archives",
                    "value": "tna",
                },
                {
                    "text": "Records at other UK archives",
                    "value": "nonTna",
                    "checked": True,
                },
            ],
        )
        self.assertEqual(response.context_data.get("selected_filters"), [])

        self.assertTrue(response.context_data.get("filters_visible"))
        self.assertFalse(hasattr(group_field, "is_visible"))

        # test held_by field choices and items
        held_by_field = form.fields[FieldsConstant.HELD_BY]
        self.assertEqual(len(held_by_field.choices), 2)
        self.assertEqual(len(held_by_field.items), 2)
        self.assertTrue(held_by_field.is_visible)
