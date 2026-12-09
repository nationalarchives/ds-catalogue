"""Utility functions for the main application."""

import logging

logger = logging.getLogger(__name__)


def prepare_collection_choices(
    api_entries: list[dict[str, str | int]],
    config_collection_names: dict[str, str],
    log_all_missing: bool = False,
) -> tuple[tuple[str, str], ...]:
    """Prepares collection choices for the form. Returns a tuple of tuples containing collection choices, with configured names first,
    followed by unknown API values.
    TODO: provision to view all missing values from command line or logs.
    log_all_missing: If True, log all missing values; otherwise, log only the first 5.
    """

    # Extract API values, order maintained as in the API response
    api_values = [item["value"] for item in api_entries]

    # Identify missing entries:
    # This may be due to discrepancies between the configured collection names and the API data.

    # Missing collection values from configured names not present in API data
    missing_collection_values_in_api_data = [
        name for name in config_collection_names if name not in api_values
    ]
    if missing_collection_values_in_api_data:
        # Log a warning rather than raising an error that would prevent the page from loading.
        missing_values = (
            missing_collection_values_in_api_data
            if log_all_missing
            else f"[First 5]: {missing_collection_values_in_api_data[:5]}"
        )
        logger.warning(
            "Missing collection values in API data %s",
            missing_values,
        )

    # Missing API values not present in the configured collection names
    missing_api_data_in_names = [
        value for value in api_values if value not in config_collection_names
    ]
    if missing_api_data_in_names:
        # Log a warning rather than raising an error that would prevent the page from loading.
        # Refreshing the cache ensures the latest API values are included in the choices,
        # while configured collection names retain priority.
        missing_values = (
            missing_api_data_in_names
            if log_all_missing
            else f"[First 5]: {missing_api_data_in_names[:5]}"
        )
        logger.warning(
            "Missing API values not present in the configured collection names %s",
            missing_values,
        )

    # Build choices: configured names first, followed by unknown API values
    choices = tuple(
        (k, f"{k} - {v}")
        for k, v in sorted(config_collection_names.items(), key=lambda x: x[1])
    )

    # Append unknown collection names / API values to the choices
    choices = choices + tuple((value, value) for value in missing_api_data_in_names)

    return choices


def prepare_held_by_choices(api_entries: list[dict]) -> tuple[tuple[str, str], ...]:
    """Prepare held by choices from API entries.
    E.g.
    entries -> [{"value": "Held by A"}, {"value": "Held by B"}]
    return -> (("Held by A", "Held by A"), ("Held by B", "Held by B"))
    """
    return tuple(
        (entry["value"], entry["value"]) for entry in api_entries if "value" in entry
    )
