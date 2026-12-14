import logging

from app.search.api import search_records
from app.search.constants import (
    LONG_FILTER_COLLECTION_PARAMS,
    LONG_FILTER_HELD_BY_PARAMS,
    LONG_FILTER_RESULTS_PER_PAGE,
    LONG_FILTER_SUBJECT_PARAMS,
)

logger = logging.getLogger(__name__)


def fetch_all_subjects() -> list[dict[str, str]]:
    """Fetch all subjects from the search API using longSubject aggregation."""

    api_result = search_records(
        query="",
        results_per_page=LONG_FILTER_RESULTS_PER_PAGE,
        params=LONG_FILTER_SUBJECT_PARAMS,
    )
    # Note:
    # It is expected that the search API will always return the longSubject aggregation
    # as the first aggregation in the list. If the API response structure changes, it must
    # error out and be handled appropriately.
    return api_result.aggregations[0].get("entries", {})


def fetch_collection_api_entries() -> list[dict[str, str]]:
    """Fetch all collections entries from the search API using longCollection aggregation."""

    api_result = search_records(
        query="",
        results_per_page=LONG_FILTER_RESULTS_PER_PAGE,
        params=LONG_FILTER_COLLECTION_PARAMS,
    )
    # Note:
    # It is expected that the search API will always return the longCollection aggregation
    # as the first aggregation in the list. If the API response structure changes, it must
    # error out and be handled appropriately.
    return api_result.aggregations[0].get("entries", [])


def fetch_held_by_api_entries() -> list[dict[str, str]]:
    """Fetch all held_by entries from the search API using longHeldBy aggregation."""

    api_result = search_records(
        query="",
        results_per_page=LONG_FILTER_RESULTS_PER_PAGE,
        params=LONG_FILTER_HELD_BY_PARAMS,
    )
    # Note:
    # It is expected that the search API will always return the longHeldBy aggregation
    # as the first aggregation in the list. If the API response structure changes, it must
    # error out and be handled appropriately.
    return api_result.aggregations[0].get("entries", [])
