import json

from django.core.cache import cache
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    """Manage Django cache keys: view or delete a specific key"""

    help = "View or delete a specific Django cache key"

    def add_arguments(self, parser):
        parser.add_argument(
            "action",
            choices=["get", "delete"],
            help="Action to perform: get or delete",
        )
        parser.add_argument(
            "key",
            help="Cache key to inspect or delete",
        )

    def handle(self, *args, **options):
        action = options["action"]
        key = options["key"]

        if action == "get":
            value = cache.get(key)

            if value is None:
                self.stdout.write(self.style.WARNING(f"Cache key '{key}' not found"))
                return

            try:
                output = json.dumps(value, indent=2, default=str)
            except (TypeError, ValueError):
                output = str(value)

            self.stdout.write(self.style.SUCCESS(f"Cache key: {key}"))
            self.stdout.write(output)

        elif action == "delete":
            deleted = cache.delete(key)

            if deleted:
                self.stdout.write(self.style.SUCCESS(f"Cache key '{key}' deleted"))
            else:
                self.stdout.write(self.style.WARNING(f"Cache key '{key}' not found"))
