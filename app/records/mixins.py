import logging
import math
from functools import cached_property

from django.http import Http404

from app.errors import views as errors_view
from app.lib.exceptions import NoResultsFound
from app.lib.pagination import pagination_object
from app.main.cache import (
    fetch_global_notifications,
    get_departments_grouped_by_letter,
)
from app.records.api import record_details_by_id
from app.records.browse import fetch_children, has_children
from app.records.models import Record

from .constants import BROWSE_PAGE_LIMIT, BROWSE_RESULTS_PER_PAGE

logger = logging.getLogger(__name__)


class RecordContextMixin:
    """Mixin for adding record to view context."""

    def get_record(self) -> Record:
        """Fetch the record by ID from URL kwargs."""
        if not hasattr(self, "_record"):
            self._record = record_details_by_id(id=self.kwargs["id"])
        return self._record

    def get_context_data(self, **kwargs):
        """Add record to context."""
        context = super().get_context_data(**kwargs)
        context["record"] = self.get_record()
        return context


class RecordTabsMixin:
    """Mixin for adding whether the record's tabs include the records below it."""

    def get_context_data(self, **kwargs):
        """Add has_child_records to context."""
        context = super().get_context_data(**kwargs)
        context["has_child_records"] = has_children(context["record"])
        return context


class ChildRecordsMixin:
    """Mixin for adding a page of the records directly below the record, in the
    TNA catalogue hierarchy, to view context."""

    def get(self, request, *args, **kwargs):
        """Renders the page not found error page for an invalid page number
        or a record that is not part of the TNA catalogue."""
        try:
            return super().get(request, *args, **kwargs)
        except Http404:
            return errors_view.page_not_found_error_view(request=request)

    @cached_property
    def page(self) -> int:
        """Returns the requested page number, raises Http404 if invalid."""
        try:
            page = int(self.request.GET.get("page", 1))
        except ValueError:
            raise Http404 from None
        if not 1 <= page <= BROWSE_PAGE_LIMIT:
            raise Http404
        return page

    def get_context_data(self, **kwargs):
        """Build context with the record, the records below it and pagination."""
        _ = self.page  # checks valid page
        context = super().get_context_data(**kwargs)

        record = context["record"]
        if not record.is_tna:
            raise Http404

        # Global alerts
        notifications = fetch_global_notifications()
        context["global_alert"] = (
            notifications.get("global_alert") if notifications else None
        )
        context["mourning_notice"] = (
            notifications.get("mourning_notice") if notifications else None
        )

        children = []
        pages = 0
        try:
            api_result = fetch_children(record, self.page)
            children = api_result.records
            pages = min(
                math.ceil(api_result.stats_total / BROWSE_RESULTS_PER_PAGE),
                BROWSE_PAGE_LIMIT,
            )
        except NoResultsFound:
            # no records below this record
            pass

        if self.page > max(pages, 1):
            raise Http404

        pagination = None
        if pages > 1:
            pagination = pagination_object(self.page, pages, self.request.GET)

        departments_grouped_by_letter = get_departments_grouped_by_letter()

        context.update(
            {
                "children": children,
                "pagination": pagination,
                "department_count": sum(
                    len(departments)
                    for departments in departments_grouped_by_letter.values()
                ),
            }
        )

        return context
