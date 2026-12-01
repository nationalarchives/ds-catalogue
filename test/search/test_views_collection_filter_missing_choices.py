from http import HTTPStatus

import responses
from django.conf import settings
from django.core.cache import cache
from django.test import TestCase

from app.search.constants import MAX_FILTER_CHOICES, FieldsConstant
from test.utils import patch_collection_choices


class MissingChoicesCollectionFilterTests(TestCase):
    """Tests for missing choices in collection filter."""

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_max_filter_choices(self):
        """Test MAX_FILTER_CHOICES value."""

        self.assertEqual(MAX_FILTER_CHOICES, 10)

    @patch_collection_choices()
    @responses.activate
    def test_for_filter_list_shows_missing_choices(self, mock_collection_choices):
        """Test that the filter list shows missing choices correctly
        with filter list values - longCollectionY and longCollection."""

        # 0 results for long filter
        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            json={
                "aggregations": [
                    {
                        "name": "longCollection",
                        # does not return YHL, CSPR
                        "entries": [
                            {"value": "Y", "doc_count": 100},
                            {"value": "YHC", "doc_count": 50},
                        ],
                        "total": 28083703,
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
                    "total": 10000,
                    "results": 0,
                },
            },
            status=HTTPStatus.OK,
        )

        for filter_list_value, expected_items_with_missing_choices, test_name in (
            (
                "longCollection",
                [
                    {
                        "text": "YHC - Records of the House of Commons (50)",
                        "value": "YHC",
                        "checked": True,
                    },
                    {
                        "text": "YHL - Records of the House of Commons; Records of the House of Lords (0)",
                        "value": "YHL",
                        "checked": True,
                    },
                    {
                        "text": "CSPR - Civil Service Pay Research Unit (0)",
                        "value": "CSPR",
                        "checked": True,
                    },
                ],
                "Filter list longCollection",
            ),
            (
                "longCollectionY",
                [
                    {
                        "text": "YHC - Records of the House of Commons (50)",
                        "value": "YHC",
                        "checked": True,
                    },
                    {
                        "text": "YHL - Records of the House of Commons; Records of the House of Lords (0)",
                        "value": "YHL",
                        "checked": True,
                    },
                ],
                "Filter list longCollectionY",
            ),
        ):
            with self.subTest(test_name=test_name):
                response = self.client.get(
                    f"/catalogue/search/?filter_list={filter_list_value}&collection=Y&collection=YHC&collection=YHL&collection=CSPR"
                )
                context_data = response.context_data
                mfc_field = context_data.get("mfc_field")

                # tests which filter list is applied
                if filter_list_value == "longCollection":
                    self.assertTrue(mfc_field.collection_filter_list_applied)
                elif filter_list_value == "longCollectionY":
                    self.assertTrue(
                        mfc_field.parliamentary_archive_collection_filter_list_applied
                    )

                # tests missing choices are included e.g. YHL and CSPR with (0) count
                self.assertEqual(
                    mfc_field.items,
                    expected_items_with_missing_choices,
                )

    @patch_collection_choices()
    @responses.activate
    def test_search_with_missing_choices_without_filter_list_below_max_limit(
        self, mock_collection_choices
    ):
        """Test that the filter list shows missing choices correctly withthout filter list param values"""

        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            json={
                "data": [
                    {
                        "@template": {
                            "details": {
                                "id": "4e3917ff-34cb-4d76-9c7f-6d97c9a78130",
                                "referenceNumber": "YHC/CL/JO/10/105/156",
                            }
                        }
                    },
                ],
                "aggregations": [
                    {
                        "name": "longCollection",
                        # does not return YHL, CSPR
                        "entries": [
                            {"value": "Y", "doc_count": 100},
                            {"value": "YHC", "doc_count": 50},
                        ],
                        "total": 28083703,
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
                    "total": 10000,
                    "results": 0,
                },
            },
            status=HTTPStatus.OK,
        )

        response = self.client.get(
            "/catalogue/search/?collection=Y&collection=YHC&collection=YHL&collection=CSPR"
        )
        context_data = response.context_data
        form = context_data.get("form")
        collection_field = form.fields[FieldsConstant.COLLECTION]

        # tests missing choices are included according to the expected nested structure
        # e.g. YHL and CSPR with (0) count
        self.assertEqual(
            collection_field.choices,
            [
                (
                    "Y",
                    "Y - UK Parliament (100)",
                    [
                        ("YHC", "YHC - Records of the House of Commons (50)", None),
                        (
                            "YHL",
                            "YHL - Records of the House of Commons; Records of the House of Lords (0)",
                            None,
                        ),
                    ],
                ),
                ("CSPR", "CSPR - Civil Service Pay Research Unit (0)", None),
            ],
        )

        # below max limit (number of items below MAX_FILTER_CHOICES)
        self.assertLess(len(collection_field.items), MAX_FILTER_CHOICES)
        self.assertEqual(len(collection_field.items), 2)

        # tests missing items are included according to the expected nested structure
        # e.g. YHL and CSPR with (0) count
        self.assertEqual(
            collection_field.items,
            [
                {
                    "text": "Y - UK Parliament (100)",
                    "value": "Y",
                    "checked": True,
                    "is_parent": True,
                    "hint": "Select to show more specific collections",
                    "children": [
                        {
                            "text": "YHC - Records of the House of Commons (50)",
                            "value": "YHC",
                            "checked": True,
                            "is_child": True,
                        },
                        {
                            "text": "YHL - Records of the House of Commons; Records of the House of Lords (0)",
                            "value": "YHL",
                            "checked": True,
                            "is_child": True,
                        },
                    ],
                },
                {
                    "text": "CSPR - Civil Service Pay Research Unit (0)",
                    "value": "CSPR",
                    "checked": True,
                },
            ],
        )

    @patch_collection_choices()
    @responses.activate
    def test_search_with_missing_choices_above_max_limit(self, mock_collection_choices):
        """Test that the filter list shows missing choices correctly withthout filter list param values"""

        responses.add(
            responses.GET,
            f"{settings.ROSETTA_API_URL}/search",
            json={
                "data": [
                    {
                        "@template": {
                            "details": {
                                "id": "4e3917ff-34cb-4d76-9c7f-6d97c9a78130",
                                "referenceNumber": "YHC/CL/JO/10/105/156",
                            }
                        }
                    },
                ],
                "aggregations": [
                    {
                        "name": "longCollection",
                        # does not return various PA and non PA collections
                        # that are selected in the query string
                        "entries": [
                            {"value": "Y", "doc_count": 100},
                            {"value": "YHC", "doc_count": 50},
                        ],
                        "total": 28083703,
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
                    "total": 10000,
                    "results": 0,
                },
            },
            status=HTTPStatus.OK,
        )

        # selecting more than MAX_FILTER_CHOICES in the query string
        # 11 child PA collections -> See more collections
        # (Y Parent + 10 non PA) 11 collections -> See more UK Parliament collections
        response = self.client.get(
            "/catalogue/search/?collection=Y&collection=YHC"
            "&collection=CSPR&collection=ADM&collection=BT&collection=WO&collection=HO"
            "&collection=E&collection=C&collection=AIR&collection=GTI&collection=RAIL"
            "&collection=YHL&collection=YHNN&collection=YFLS&collection=YHEA&collection=YWAR"
            "&collection=YBAL&collection=YBLU&collection=YOWE&collection=YLG&collection=YBLK"
        )
        context_data = response.context_data
        form = context_data.get("form")
        collection_field = form.fields[FieldsConstant.COLLECTION]

        self.assertEqual(
            collection_field.more_filter_choices_available,
            True,
        )
        self.assertEqual(
            collection_field.more_filter_choices_url,
            "?collection=Y&collection=YHC"
            "&collection=CSPR&collection=ADM&collection=BT&collection=WO&collection=HO"
            "&collection=E&collection=C&collection=AIR&collection=GTI&collection=RAIL"
            "&collection=YHL&collection=YHNN&collection=YFLS&collection=YHEA&collection=YWAR"
            "&collection=YBAL&collection=YBLU&collection=YOWE&collection=YLG&collection=YBLK"
            "&filter_list=longCollection",
        )
        self.assertEqual(
            collection_field.more_filter_choices_text, "See more collections"
        )

        # tests missing choices are included according to the expected nested structure
        # e.g. YHL and CSPR with (0) count
        self.assertEqual(
            collection_field.choices,
            [
                (
                    "Y",
                    "Y - UK Parliament (100)",
                    [
                        ("YHC", "YHC - Records of the House of Commons (50)", None),
                        (
                            "YHL",
                            "YHL - Records of the House of Commons; Records of the House of Lords (0)",
                            None,
                        ),
                        (
                            "YHNN",
                            "YHNN - Papers of Sir Patrick Joseph Henry Hannon MP (1874-1963) (0)",
                            None,
                        ),
                        (
                            "YFLS",
                            "YFLS - Papers of Frances Stevenson (1888-1972) (0)",
                            None,
                        ),
                        (
                            "YHEA",
                            "YHEA - Papers of Timothy Michael Healy, KC (0)",
                            None,
                        ),
                        ("YWAR", "YWAR - The Wargrave Papers (0)", None),
                        (
                            "YBAL",
                            "YBAL - Papers of Harold Harrington Balfour (1897-1988, 1st Baron Balfour of Inchrye (0)",
                            None,
                        ),
                        ("YBLU", "YBLU - Papers of Ralph David Blumenfeld (0)", None),
                        ("YOWE", "YOWE - The Owen Papers (0)", None),
                        ("YLG", "YLG - The Lloyd George Papers (0)", None),
                        (
                            "YBLK",
                            "YBLK - Papers of Robert Norman William Blake (1916-2003, Baron Blake of Braydeston (0)",
                            None,
                        ),
                    ],
                ),
                ("CSPR", "CSPR - Civil Service Pay Research Unit (0)", None),
                (
                    "ADM",
                    "ADM - Admiralty, Navy, Royal Marines, and Coastguard (0)",
                    None,
                ),
                ("BT", "BT - Board of Trade and successors (0)", None),
                (
                    "WO",
                    "WO - War Office, Armed Forces, Judge Advocate General, and related bodies (0)",
                    None,
                ),
                ("HO", "HO - Home Office (0)", None),
                (
                    "E",
                    "E - Exchequer, Office of First Fruits and Tenths, and the Court of Augmentations (0)",
                    None,
                ),
                (
                    "C",
                    "C - Chancery, the Wardrobe, Royal Household, Exchequer and various commissions (0)",
                    None,
                ),
                ("AIR", "AIR - Air Ministry and Royal Air Force records (0)", None),
                ("GTI", "GTI - Grenfell Tower Inquiry (0)", None),
                (
                    "RAIL",
                    "RAIL - Pre-nationalisation railway companies, pre-nationalisation canal and related companies (0)",
                    None,
                ),
            ],
        )

        # above max limit (number of items exceeds MAX_FILTER_CHOICES)
        self.assertGreater(len(collection_field.items), MAX_FILTER_CHOICES)
        self.assertEqual(len(collection_field.items), 11)

        # tests missing items are included according to the expected nested structure
        # e.g. YHL and CSPR with (0) count
        self.assertEqual(
            collection_field.items,
            [
                {
                    "text": "Y - UK Parliament (100)",
                    "value": "Y",
                    "checked": True,
                    "is_parent": True,
                    "hint": "Select to show more specific collections",
                    "children": [
                        {
                            "text": "YHC - Records of the House of Commons (50)",
                            "value": "YHC",
                            "checked": True,
                            "is_child": True,
                        },
                        {
                            "text": "YHL - Records of the House of Commons; Records of the House of Lords (0)",
                            "value": "YHL",
                            "checked": True,
                            "is_child": True,
                        },
                        {
                            "text": "YHNN - Papers of Sir Patrick Joseph Henry Hannon MP (1874-1963) (0)",
                            "value": "YHNN",
                            "checked": True,
                            "is_child": True,
                        },
                        {
                            "text": "YFLS - Papers of Frances Stevenson (1888-1972) (0)",
                            "value": "YFLS",
                            "checked": True,
                            "is_child": True,
                        },
                        {
                            "text": "YHEA - Papers of Timothy Michael Healy, KC (0)",
                            "value": "YHEA",
                            "checked": True,
                            "is_child": True,
                        },
                        {
                            "text": "YWAR - The Wargrave Papers (0)",
                            "value": "YWAR",
                            "checked": True,
                            "is_child": True,
                        },
                        {
                            "text": "YBAL - Papers of Harold Harrington Balfour (1897-1988, 1st Baron Balfour of Inchrye (0)",
                            "value": "YBAL",
                            "checked": True,
                            "is_child": True,
                        },
                        {
                            "text": "YBLU - Papers of Ralph David Blumenfeld (0)",
                            "value": "YBLU",
                            "checked": True,
                            "is_child": True,
                        },
                        {
                            "text": "YOWE - The Owen Papers (0)",
                            "value": "YOWE",
                            "checked": True,
                            "is_child": True,
                        },
                        {
                            "text": "YLG - The Lloyd George Papers (0)",
                            "value": "YLG",
                            "checked": True,
                            "is_child": True,
                        },
                        {
                            "text": "YBLK - Papers of Robert Norman William Blake (1916-2003, Baron Blake of Braydeston (0)",
                            "value": "YBLK",
                            "checked": True,
                            "is_child": True,
                        },
                    ],
                    "more_filter_choices_available": True,
                    "more_filter_choices_text": "See more UK Parliament collections",
                    "more_filter_choices_url": "?collection=Y&collection=YHC&collection=CSPR&collection=ADM&collection=BT&collection=WO&collection=HO&collection=E&collection=C&collection=AIR&collection=GTI&collection=RAIL&collection=YHL&collection=YHNN&collection=YFLS&collection=YHEA&collection=YWAR&collection=YBAL&collection=YBLU&collection=YOWE&collection=YLG&collection=YBLK&filter_list=longCollectionY",
                },
                {
                    "text": "CSPR - Civil Service Pay Research Unit (0)",
                    "value": "CSPR",
                    "checked": True,
                },
                {
                    "text": "ADM - Admiralty, Navy, Royal Marines, and Coastguard (0)",
                    "value": "ADM",
                    "checked": True,
                },
                {
                    "text": "BT - Board of Trade and successors (0)",
                    "value": "BT",
                    "checked": True,
                },
                {
                    "text": "WO - War Office, Armed Forces, Judge Advocate General, and related bodies (0)",
                    "value": "WO",
                    "checked": True,
                },
                {"text": "HO - Home Office (0)", "value": "HO", "checked": True},
                {
                    "text": "E - Exchequer, Office of First Fruits and Tenths, and the Court of Augmentations (0)",
                    "value": "E",
                    "checked": True,
                },
                {
                    "text": "C - Chancery, the Wardrobe, Royal Household, Exchequer and various commissions (0)",
                    "value": "C",
                    "checked": True,
                },
                {
                    "text": "AIR - Air Ministry and Royal Air Force records (0)",
                    "value": "AIR",
                    "checked": True,
                },
                {
                    "text": "GTI - Grenfell Tower Inquiry (0)",
                    "value": "GTI",
                    "checked": True,
                },
                {
                    "text": "RAIL - Pre-nationalisation railway companies, pre-nationalisation canal and related companies (0)",
                    "value": "RAIL",
                    "checked": True,
                },
            ],
        )
