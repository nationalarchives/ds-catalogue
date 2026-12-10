"""Constants and configuration for cache management commands."""

from django.core.management.base import BaseCommand, CommandError

from ._constants import CACHE_HANDLERS


class Command(BaseCommand):
    """Django management command to refresh specific cache keys."""

    help = "Refresh a specific cache key from its source"

    def add_arguments(self, parser):
        parser.add_argument(
            "key",
            type=str,
            help="Cache key to refresh",
        )

    def handle(self, *args, **options):
        key = options["key"]

        handler = CACHE_HANDLERS.get(key)

        if handler is None:
            available_keys = ", ".join(CACHE_HANDLERS.keys())

            raise CommandError(
                f"Unknown cache key: {key}. Available keys: {available_keys}"
            )

        self.stdout.write(f"Refreshing cache: {key}...")

        try:
            data = handler(force_refresh=True)

            count = len(data) if hasattr(data, "__len__") else "unknown"

            self.stdout.write(
                self.style.SUCCESS(f"Successfully refreshed {key} ({count} items)")
            )

        except Exception as exc:
            raise CommandError(f"Failed to refresh {key}: {exc}") from exc
