"""Helpers for browsing the records below a record in the TNA catalogue hierarchy."""

from app.records.models import Record
from app.search.api import search_records
from app.search.constants import Sort
from app.search.models import APISearchResponse

from .constants import BROWSE_RESULTS_PER_PAGE


def fetch_children(record: Record, page: int) -> APISearchResponse:
    """Returns a page of the records directly below the record, of any level,
    sorted by title."""

    return search_records(
        query="",
        results_per_page=BROWSE_RESULTS_PER_PAGE,
        page=page,
        sort=Sort.TITLE_ASC,
        params={"filter": [f"parent.@admin.id:{record.id}"]},
    )
