from io import StringIO
from unittest.mock import patch

from django.core.management import CommandError, call_command
from django.test import SimpleTestCase

from app.main.management.commands._constants import CACHE_HANDLERS


class RefreshCacheCommandTests(SimpleTestCase):
    @patch.dict(
        CACHE_HANDLERS,
        {
            "COLLECTION_CHOICES": lambda **kwargs: [
                ("BT", "Board of Trade and successors"),
                ("ADM", "Admiralty, Navy, Royal Marines, and Coastguard"),
            ]
        },
    )
    def test_refresh_existing_cache(self):
        output = StringIO()

        call_command(
            "refresh_cache",
            "COLLECTION_CHOICES",
            stdout=output,
        )

        self.assertIn("Successfully refreshed", output.getvalue())
        self.assertIn("2 items", output.getvalue())

    def test_refresh_unknown_cache_key(self):
        with self.assertRaises(CommandError) as context:
            call_command(
                "refresh_cache",
                "UNKNOWN_KEY",
                stdout=StringIO(),
            )

        self.assertIn(
            "Unknown cache key",
            str(context.exception),
        )

    def test_refresh_api_failure(self):
        def failing_handler(**kwargs):
            raise ValueError("External API unavailable")

        with patch.dict(
            CACHE_HANDLERS,
            {"COLLECTION_CHOICES": failing_handler},
        ):
            with self.assertRaises(CommandError) as context:
                call_command(
                    "refresh_cache",
                    "COLLECTION_CHOICES",
                    stdout=StringIO(),
                )

        self.assertIn(
            "External API unavailable",
            str(context.exception),
        )

    @patch.dict(
        CACHE_HANDLERS,
        {"COLLECTION_CHOICES": lambda **kwargs: []},
    )
    def test_refresh_empty_cache(self):
        output = StringIO()

        call_command(
            "refresh_cache",
            "COLLECTION_CHOICES",
            stdout=output,
        )

        self.assertIn("0 items", output.getvalue())
