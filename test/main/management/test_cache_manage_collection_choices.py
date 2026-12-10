from io import StringIO

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase


class CacheManageCommandTests(TestCase):
    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_get_existing_cache(self):
        value = [
            ("BT", "Board of Trade and successors"),
            ("ADM", "Admiralty, Navy, Royal Marines, and Coastguard"),
        ]
        cache.set("COLLECTION_CHOICES", value)

        output = StringIO()

        call_command(
            "cache_manage",
            "get",
            "COLLECTION_CHOICES",
            stdout=output,
        )

        self.assertIn("COLLECTION_CHOICES", output.getvalue())
        self.assertIn("BT", output.getvalue())
        self.assertIn("Board of Trade and successors", output.getvalue())

    def test_get_missing_cache(self):
        output = StringIO()

        call_command(
            "cache_manage",
            "get",
            "UNKNOWN_KEY",
            stdout=output,
        )

        self.assertIn("not found", output.getvalue())

    def test_delete_existing_cache(self):
        cache.set("COLLECTION_CHOICES", [("id", "name")])

        output = StringIO()

        call_command(
            "cache_manage",
            "delete",
            "COLLECTION_CHOICES",
            stdout=output,
        )

        self.assertIsNone(cache.get("COLLECTION_CHOICES"))
        self.assertIn("deleted", output.getvalue())

    def test_delete_missing_cache(self):
        output = StringIO()

        call_command(
            "cache_manage",
            "delete",
            "UNKNOWN_KEY",
            stdout=output,
        )

        self.assertIn("not found", output.getvalue())
