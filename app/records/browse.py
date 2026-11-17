"""Helpers for browsing the records below a record in the TNA catalogue hierarchy."""

import logging

from app.lib.exceptions import NoResultsFound
from app.records.models import Record
from app.search.api import search_records
from app.search.constants import Sort
from app.search.models import APISearchResponse

from .constants import BROWSE_RESULTS_PER_PAGE, TnaLevels

logger = logging.getLogger(__name__)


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


def has_children(record: Record) -> bool:
    """Returns True if there are any records directly below the record.
    Aggregations such as series always have records below them, pieces may have
    items below them and items are the lowest level."""

    if not record.is_tna or record.level_code == int(TnaLevels.ITEM.level_code):
        return False
    if record.is_aggregation:
        return True
    try:
        return fetch_children(record, page=1).stats_total > 0
    except NoResultsFound:
        return False
    except Exception:
        logger.warning(f"Failed to check for records below record {record.id}")
        return False
