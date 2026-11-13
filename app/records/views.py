"""Class-based views for displaying archive records."""

import logging
import math
from functools import cached_property

from django.http import Http404, HttpResponse
from django.http.request import MediaType
from django.utils.decorators import method_decorator
from django.views.decorators.vary import vary_on_headers
from django.views.generic import TemplateView

from app.errors import views as errors_view
from app.lib.exceptions import NoResultsFound
from app.lib.pagination import pagination_object
from app.main.cache import (
    fetch_global_notifications,
    get_departments_grouped_by_letter,
)
from app.records.browse import fetch_children
from app.records.enrichment import RecordEnrichmentHelper
from app.records.labels import FIELD_LABELS
from app.records.markdown import record_page_to_markdown
from app.records.mixins import RecordContextMixin

from .constants import (
    BROWSE_PAGE_LIMIT,
    BROWSE_RESULTS_PER_PAGE,
    RecordTypes,
    TnaLevels,
)

logger = logging.getLogger(__name__)


class RecordDetailView(RecordContextMixin, TemplateView):
    """View for rendering an individual archive record's details page."""

    template_name = "records/record_detail.html"
    related_records_limit = 3

    @method_decorator(vary_on_headers("Accept"))
    def get(self, request, *args, **kwargs):
        preferred_type = self._get_preferred_type(request)
        if preferred_type is None:
            return HttpResponse(
                "Available representations: text/html, text/markdown.\n",
                status=406,
                content_type="text/plain; charset=utf-8",
            )

        response = super().get(request, *args, **kwargs)
        if preferred_type == "text/markdown; charset=utf-8":
            response.add_post_render_callback(self._render_markdown)
        return response

    def _get_preferred_type(self, request):
        ranges = [
            MediaType(value)
            for value in (request.headers.get("Accept") or "*/*").split(",")
            if value.strip()
        ]
        for media_range in ranges:
            try:
                quality = float(media_range.params.get("q", 1))
            except ValueError:
                return None
            if not 0 <= quality <= 1:
                return None
        preferred_type = None
        preferred_priority = (0, -1)
        for content_type in (
            "text/html; charset=utf-8",
            "text/markdown; charset=utf-8",
        ):
            matches = [
                media_range
                for media_range in ranges
                if MediaType(content_type).match(media_range)
            ]
            # Specific q=0 exclusions take precedence over wildcards.
            best_match = max(
                matches,
                key=lambda media_range: (
                    media_range.specificity,
                    media_range.quality,
                ),
                default=None,
            )
            if best_match is not None and best_match.quality > 0:
                priority = (best_match.quality, best_match.specificity)
                if priority > preferred_priority:
                    preferred_type = content_type
                    preferred_priority = priority
        return preferred_type

    def _render_markdown(self, response):
        response.content = record_page_to_markdown(
            response.content.decode(response.charset),
            self.request.build_absolute_uri(),
        )
        response["Content-Type"] = "text/markdown; charset=utf-8"

    def get_template_names(self):
        """Determine template based on record type."""
        record = self.get_record()

        if record.custom_record_type == RecordTypes.ARCHON:
            return ["records/archon_detail.html"]
        elif record.custom_record_type == RecordTypes.CREATORS:
            return ["records/creator_detail.html"]

        return [self.template_name]

    def get_context_data(self, **kwargs):
        """Build context with record and enrichment data."""
        context = super().get_context_data(**kwargs)

        # Global alerts
        notifications = fetch_global_notifications()
        context["global_alert"] = (
            notifications.get("global_alert") if notifications else None
        )
        context["mourning_notice"] = (
            notifications.get("mourning_notice") if notifications else None
        )

        record = context["record"]

        # Fetch enrichment data
        enrichment_helper = RecordEnrichmentHelper(
            record, related_limit=self.related_records_limit
        )
        enrichment = enrichment_helper.fetch_all()

        # Add enrichment to context
        record._subjects_enrichment = enrichment["subjects_enrichment"]
        context["related_records"] = enrichment["related_records"]
        context["distressing_content"] = enrichment_helper.fetch_distressing()

        if enrichment["delivery_options"]:
            context.update(enrichment["delivery_options"])

        # Add field labels and analytics
        context["field_labels"] = FIELD_LABELS
        self._add_analytics_data(context)

        return context

    def _add_analytics_data(self, context) -> None:
        """Add analytics data to context for data layer tracking."""
        record = context["record"]
        data = {}

        # Content group
        if record.is_tna:
            data["content_group"] = "TNA catalogue"
        else:
            data["content_group"] = "Other Archives catalogue"

        # Page type
        class_name = self.__class__.__name__
        if record.is_tna:
            if record.is_digitised:
                data["page_type"] = (
                    class_name + "[TNA catalogue digitised record description]"
                )
            else:
                data["page_type"] = class_name + "[TNA catalogue record description]"
        else:
            data["page_type"] = class_name + "[Other archive record description]"

        data["reader_type"] = ""
        data["user_type"] = ""
        data["taxonomy_topic"] = ";".join(record.subjects)
        data["taxonomy_term"] = "not in use"
        data["time_period"] = "not in use"

        # Repository
        if record.is_held_by_tna:
            held_by = "66-The National Archives"
        else:
            held_by = record.held_by
        data["catalogue_repository"] = held_by

        # Level
        data["catalogue_level"] = str(record.level_code) + "-" + record.level

        # Series
        if series := record.hierarchy_series:
            data["catalogue_series"] = (
                series.reference_number + "-" + series.summary_title
            )
        else:
            data["catalogue_series"] = ""

        # Reference
        if record.reference_number and record.summary_title:
            data["catalogue_reference"] = (
                record.reference_number + "-" + record.summary_title
            )
        else:
            data["catalogue_reference"] = record.reference_number

        data["catalogue_datasource"] = record.source
        data["delivery_option_category"] = context.get("do_availability_group", "")
        data["delivery_option"] = context.get("delivery_option", "")

        context["analytics_data"] = data


class RelatedRecordsView(RecordContextMixin, TemplateView):
    """View for rendering a record's related records page."""

    template_name = "records/related_records.html"


class RecordsHelpView(RecordContextMixin, TemplateView):
    """View for rendering help/guidance for users new to archives."""

    template_name = "records/new_to_archives.html"


class BrowseView(RecordContextMixin, TemplateView):
    """View for browsing the records below a record in the TNA catalogue hierarchy."""

    template_name = "records/browse.html"
    focused_template_name = "records/browse_focused.html"

    def get_template_names(self):
        """Records at series level and below are shown in the focused view."""
        if (self.get_record().level_code or 0) >= int(TnaLevels.SERIES.level_code):
            return [self.focused_template_name]
        return [self.template_name]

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
