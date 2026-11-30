import copy
import logging
import math
from typing import Any
from urllib.parse import urlencode

from django.core.exceptions import SuspiciousOperation
from django.http import HttpRequest, HttpResponse, JsonResponse, QueryDict
from django.shortcuts import redirect
from django.urls import reverse
from django.views import View
from django.views.generic import TemplateView

from app.errors import views as errors_view
from app.lib.constants import DATE_YMD_SEPARATOR
from app.lib.exceptions import NoResultsFound
from app.lib.fields import (
    CharField,
    ChoiceField,
    DateKeys,
    DynamicMultipleChoiceField,
    FromDateField,
    ToDateField,
)
from app.lib.pagination import pagination_object
from app.main.cache import fetch_global_notifications
from app.records.constants import TnaLevels
from app.search.api import search_records
from config.utils.query_string import qs_remove_value, qs_replace_value, qs_toggle_value

from .buckets import (
    CATALOGUE_BUCKETS,
    Aggregation,
    Bucket,
    BucketKeys,
    BucketList,
)
from .constants import (
    DATE_DISPLAY_FORMAT,
    FILTER_DATATYPE_RECORD,
    FILTER_FIELDS,
    LONG_FILTER_RESULTS_PER_PAGE,
    MAX_FILTER_CHOICES,
    MDR_API_AGGS_COUNTRY,
    MDR_API_FILTER_COUNTRY,
    MDR_API_FILTER_COUNTY,
    MDR_API_FILTER_END_DATE,
    MDR_API_FILTER_PARISH,
    MDR_API_FILTER_START_DATE,
    MDR_API_FILTERS,
    MDR_COUNTRIES,
    PAGE_LIMIT,
    PAGE_LIMIT_WARNING_MESSAGE,
    PAGE_LIMIT_WARNING_THRESHOLD,
    RESULTS_PER_PAGE,
    Display,
    Sort,
)
from .forms import (
    AdvancedSearchForm,
    AdvancedSearchQForm,
    CatalogueSearchBaseForm,
    CatalogueSearchNonTnaForm,
    CatalogueSearchTnaForm,
    FieldsConstant,
    MDRSearchForm,
)
from .mixins import SearchDataLayerMixin
from .models import APISearchResponse
from .utils import (
    camelcase_to_underscore,
    quote_if_needed,
    underscore_to_camelcase,
)

logger = logging.getLogger(__name__)


class PageNotFound(Exception):
    """Raised when a requested search results page number is out of range."""


_quote_if_needed = quote_if_needed


class APIMixin:
    """A mixin to get the api result, processes api result, sets the context."""

    def get_api_result(self, query, results_per_page, page, sort, params):
        api_result = search_records(
            query=query,
            results_per_page=results_per_page,
            page=page,
            sort=sort,
            params=params,
        )
        return api_result

    def get_api_params(self, form, current_bucket: Bucket) -> dict:
        """The API params
        filter: for querying buckets, aggs, dates
        aggs: for checkbox items with counts."""

        def add_filter(params: dict, value):
            if not isinstance(value, list):
                value = [value]
            return params.setdefault("filter", []).extend(value)

        params = {}

        # filter records for a bucket
        add_filter(params, f"group:{current_bucket.key}")

        # applies to catalogue records to filter records with id in the results
        if current_bucket.key == BucketKeys.NON_TNA.value:
            add_filter(params, FILTER_DATATYPE_RECORD)

        # aggregations, check long filter applied first
        if self.is_filter_list_applied(form):
            # aggs for long filter
            filter_list_value = form.fields.get(FieldsConstant.FILTER_LIST).cleaned
            params.update({"aggs": filter_list_value})
        else:
            # aggs for current bucket
            params.update({"aggs": current_bucket.aggregations})

        # date related filters
        add_filter(params, self._get_date_api_params(form))

        # filter aggregations for each field
        filter_aggregations = []
        for field_name in form.fields:
            if isinstance(form.fields[field_name], DynamicMultipleChoiceField):
                filter_name = underscore_to_camelcase(field_name)
                selected_values = form.fields[field_name].cleaned
                selected_values = self.replace_input_data(field_name, selected_values)
                filter_aggregations.extend(
                    f"{filter_name}:{value}" for value in selected_values
                )
        if filter_aggregations:
            add_filter(params, filter_aggregations)

        # online filter for TNA bucket
        if current_bucket.key == BucketKeys.TNA.value:
            if form.fields[FieldsConstant.ONLINE].cleaned == "true":
                params["digitised"] = "true"

        return params

    def is_filter_list_applied(self, form) -> bool:
        """Returns True if filter_list is applied and valid."""

        if (
            form.fields.get(FieldsConstant.FILTER_LIST)
            and form.fields[FieldsConstant.FILTER_LIST].cleaned
        ):
            return True
        return False

    def _get_date_api_params(self, form) -> list[str]:
        """Returns date related API params."""

        filter_list = []
        # map field name to filter value format
        filter_map = {
            FieldsConstant.COVERING_DATE_FROM: "coveringFromDate:(>={year}-{month}-{day})",
            FieldsConstant.COVERING_DATE_TO: "coveringToDate:(<={year}-{month}-{day})",
            FieldsConstant.OPENING_DATE_FROM: "openingFromDate:(>={year}-{month}-{day})",
            FieldsConstant.OPENING_DATE_TO: "openingToDate:(<={year}-{month}-{day})",
        }
        for field_name in form.fields:
            if isinstance(form.fields[field_name], (FromDateField, ToDateField)):
                if cleaned_date := form.fields[field_name].cleaned:
                    year, month, day = (
                        cleaned_date.year,
                        cleaned_date.month,
                        cleaned_date.day,
                    )
                    if field_name in filter_map:
                        filter_list.append(
                            filter_map[field_name].format(
                                year=year, month=month, day=day
                            )
                        )
        return filter_list

    def replace_input_data(self, field_name, selected_values: list[str]):
        """Updates user input/represented data for API querying."""

        # TODO: #LEVEL this is a temporary update until API data switches to Department
        if field_name == FieldsConstant.LEVEL:
            return [
                "Lettercode" if level == "Department" else level
                for level in selected_values
            ]
        return selected_values

    def process_api_result(
        self,
        form: CatalogueSearchTnaForm | CatalogueSearchNonTnaForm,
        api_result: APISearchResponse,
    ):
        """Update checkbox `choices` values on the form's `dynamic choice fields` to
        reflect data included in the API's `aggs` response."""

        for aggregation in api_result.aggregations:
            field_name = self._get_field_name_from_api_aggregation(aggregation)

            if field_name in form.fields:
                if isinstance(form.fields[field_name], DynamicMultipleChoiceField):
                    choice_api_data = aggregation.get("entries", ())
                    self.replace_api_data(field_name, choice_api_data)
                    form.fields[field_name].update_choices(
                        choice_api_data, form.fields[field_name].value
                    )

                    if field_name in [
                        FieldsConstant.COLLECTION,
                        FieldsConstant.SUBJECT,
                        FieldsConstant.HELD_BY,
                    ]:
                        self._build_more_filter_options(form, field_name)

    def _get_field_name_from_api_aggregation(self, aggregation: dict) -> str:
        """Get field name from aggregation name, considering long filters.
        Examples:
        aggs:collection -> field_name:collection
        aggs:longCollection -> field_name:collection
        aggs:heldBy -> field_name:held_by
        """

        aggregation_name = aggregation.get("name")
        field_name = Aggregation.get_field_name_for_long_aggs_name(aggregation_name)
        if not field_name:
            field_name = camelcase_to_underscore(aggregation_name)
        return field_name

    def _build_more_filter_options(
        self,
        form: CatalogueSearchTnaForm | CatalogueSearchNonTnaForm,
        field_name: str,
    ):
        """Builds more filter options. These options allow user to explore
        more filter choices in a separate page.

        When using longfilters, the API may return additional entries beyond max filter choices
        for display in the UI, we need to indicate if more filter choices are available.

        i.e.
        more_filter_choices_available:more choice availability,
        more_filter_choices_text: text for more choices link/button,
        more_filter_choices_url: url for dynamic multiple choice fields
        from api aggregation data.
        """

        # determine if more filter choices are available
        more_filter_choices_available = bool(
            len(form.fields[field_name].choices) > MAX_FILTER_CHOICES
        )
        form.fields[
            field_name
        ].more_filter_choices_available = more_filter_choices_available
        if more_filter_choices_available:
            # adds filter_list=<Aggregation long_aggs value> to existing query string

            long_aggs = Aggregation.get_long_aggs_name_for_field_name(field_name)

            form.fields[field_name].more_filter_choices_url = "?" + qs_replace_value(
                existing_qs=self.request.GET,
                filter=FieldsConstant.FILTER_LIST,
                by=long_aggs,
            )
        else:
            # override when no more options available
            form.fields[field_name].more_filter_choices_text = ""
            form.fields[field_name].more_filter_choices_url = ""

    def replace_api_data(self, field_name, entries_data: list[dict[str, str | int]]):
        """Update API data for representation purpose."""

        # TODO: #LEVEL this is a temporary update until API data switches to Department
        if field_name == FieldsConstant.LEVEL:
            for level_entry in entries_data:
                if level_entry.get("value") == "Lettercode":
                    level_entry["value"] = "Department"

    def get_context_data(self, **kwargs):
        context: dict = super().get_context_data(**kwargs)

        results = None
        stats = {"total": None, "results": None}
        if self.api_result:
            results = self.api_result.records
            stats = {
                "total": self.api_result.stats_total,
                "results": self.api_result.stats_results,
            }

        context.update(
            {
                "results": results,
                "stats": stats,
            }
        )

        return context


class CatalogueSearchFormMixin(APIMixin, TemplateView):
    """A mixin that supports form operations"""

    default_group = BucketKeys.TNA.value
    default_sort = Sort.RELEVANCE.value  # sort includes ordering
    default_display = Display.LIST.value

    def setup(self, request: HttpRequest, *args, **kwargs) -> None:
        """Creates the form instance and some attributes"""

        super().setup(request, *args, **kwargs)
        self.form_kwargs = self.get_form_kwargs()

        self.bucket_list: BucketList = copy.deepcopy(CATALOGUE_BUCKETS)
        self.api_result = None

        # validate group param first to create appropriate form
        if self.form_kwargs.get("data").get("group") not in [
            BucketKeys.TNA.value,
            BucketKeys.NON_TNA.value,
        ]:
            # invalid group param, create base form to show errors
            self.form = CatalogueSearchBaseForm(**self.form_kwargs)

            self.current_bucket_key = None
            self.validate_suspicious_operation()
            return

        # create two separate forms for TNA and NonTNA with different fields
        if self.form_kwargs.get("data").get("group") == BucketKeys.TNA.value:
            self.form = CatalogueSearchTnaForm(**self.form_kwargs)
        else:
            self.form = CatalogueSearchNonTnaForm(**self.form_kwargs)

        # keep current bucket key for display focus
        self.current_bucket_key = self.form.fields[FieldsConstant.GROUP].value

        self.validate_suspicious_operation()

    def get_form_kwargs(self) -> dict[str, Any]:
        """Returns request data with default values if not given."""

        kwargs = {}
        data = self.request.GET.copy()

        # remove param with empty string values to properly set default values ex group v/s required settings
        for key in list(data.keys()):
            if all(value == "" for value in data.getlist(key)):
                del data[key]

        # Add any default values
        for k, v in self.get_defaults().items():
            data.setdefault(k, v)

        kwargs["data"] = data
        return kwargs

    def get_defaults(self):
        """sets default for request"""

        return {
            FieldsConstant.GROUP: self.default_group,
            FieldsConstant.SORT: self.default_sort,
            FieldsConstant.DISPLAY: self.default_display,
        }

    def validate_suspicious_operation(self):
        """Validates that ChoiceField, CharField, FromDateField, and ToDateField
        each only bind to a single value.
        Raises SuspiciousOperation if multiple values are bound to these fields.
        """

        for field_name, field in self.form.fields.items():
            # ensure only single value is bound to fields
            if isinstance(field, (ChoiceField, CharField)):
                if len(self.form_kwargs.get("data").getlist(field_name)) > 1:
                    logger.info(f"Field {field_name} can only bind to single value")
                    raise SuspiciousOperation(
                        f"Field {field_name} can only bind to single value"
                    )
            elif isinstance(field, (FromDateField, ToDateField)):
                for date_key in (
                    DateKeys.YEAR.value,
                    DateKeys.MONTH.value,
                    DateKeys.DAY.value,
                ):
                    # add date part key to field name to check input params
                    date_field_name = (
                        f"{field_name}{field.date_ymd_separator}{date_key}"
                    )
                    if len(self.form_kwargs.get("data").getlist(date_field_name)) > 1:
                        logger.info(
                            f"Field {date_field_name} can only bind to single value"
                        )
                        raise SuspiciousOperation(
                            f"Field {date_field_name} can only bind to single value"
                        )

    def get(self, request, *args, **kwargs) -> HttpResponse:
        """
        Overrrides TemplateView.get() to process the form
        For an invalid page renders page not found, otherwise renders the template
        with the form.
        """

        try:
            _ = self.page  # checks valid page
            if self.form.is_valid():
                self.query = self.form.fields[FieldsConstant.Q].cleaned
                self.sort = self.form.fields[FieldsConstant.SORT].cleaned
                self.current_bucket = self.bucket_list.get_bucket(
                    self.form.fields[FieldsConstant.GROUP].cleaned
                )
                # if filter_list is set, use the filter_list template
                if (
                    "filter_list" in self.form.fields
                    and self.form.fields[FieldsConstant.FILTER_LIST].cleaned
                ):
                    self.template_name = self.templates.get("filter_list")
                return self.form_valid()
            else:
                return self.form_invalid()
        except PageNotFound:
            # for page=<invalid page number>, page > page limit
            return errors_view.page_not_found_error_view(request=self.request)
        except NoResultsFound:
            return self.form_invalid()

    @property
    def page(self) -> int:
        try:
            page = int(self.request.GET.get("page", 1))
            if page < 1:
                raise ValueError
            # raise PageNotFound if page number exceeds PAGE_LIMIT,
            # before querying the API
            if page > PAGE_LIMIT:
                raise PageNotFound
        except (ValueError, KeyError):
            raise PageNotFound from None
        return page

    def form_valid(self):
        """Gets the api result and processes it after the form and fields
        are cleaned and validated. Renders with form, context."""

        if self.is_filter_list_applied(self.form):
            results_per_page = LONG_FILTER_RESULTS_PER_PAGE
        else:
            results_per_page = RESULTS_PER_PAGE

        self.api_result = self.get_api_result(
            query=self.query,
            results_per_page=results_per_page,
            page=self.page,
            sort=self.sort,
            params=self.get_api_params(self.form, self.current_bucket),
        )
        self.process_api_result(self.form, self.api_result)
        context = self.get_context_data(form=self.form)
        return self.render_to_response(context=context)

    def form_invalid(self):
        """Renders invalid form, context."""
        # keep current bucket in focus
        self.bucket_list.update_buckets_for_display(
            query="",
            buckets={},
            current_bucket_key=self.current_bucket_key,
        )

        context = self.get_context_data(form=self.form)
        return self.render_to_response(context=context)

    def get_context_data(self, **kwargs):
        context: dict = super().get_context_data(**kwargs)

        results_range = pagination = None
        if self.api_result and self.api_result.stats_total > 0:
            results_range, pagination = self.paginate_api_result()
        if self.api_result:
            self.bucket_list.update_buckets_for_display(
                query=self.query,
                buckets=self.api_result.buckets,
                current_bucket_key=self.current_bucket_key,
            )
        context.update(
            {
                "bucket_list": self.bucket_list,
                "results_range": results_range,
                "pagination": pagination,
                "page": self.page,
            }
        )
        return context

    def paginate_api_result(self) -> tuple | HttpResponse:

        pages = math.ceil(self.api_result.stats_total / RESULTS_PER_PAGE)
        # limit pages to PAGE_LIMIT since Elasticsearch can only return first 10,000 results
        pages = min(pages, PAGE_LIMIT)

        # check if requested page is greater than calculated total pages, raise PageNotFound
        # e.g. calculated 35 pages, and user requests page=36
        if self.page > pages:
            raise PageNotFound

        results_range = {
            "from": ((self.page - 1) * RESULTS_PER_PAGE) + 1,
            "to": ((self.page - 1) * RESULTS_PER_PAGE) + self.api_result.stats_results,
        }

        pagination = pagination_object(self.page, pages, self.request.GET)

        return (results_range, pagination)


class CatalogueSearchView(SearchDataLayerMixin, CatalogueSearchFormMixin):
    # templates for the view
    templates = {
        "default": "search/catalogue.html",
        "filter_list": "search/filter_list.html",
    }
    template_name = templates.get("default")  # default template
    # list of selected filters for display and removal links
    selected_filters = []

    def get_datalayer_data(self, request):
        """Assigns datalayer values specific to catalogue search pages."""

        data = super().get_datalayer_data(request)

        group = self.form.fields[FieldsConstant.GROUP].value
        if group == BucketKeys.TNA.value:
            data["content_source"] = "TNA catalogue"
            data["search_type"] = "Records at The National Archives"
        elif group == BucketKeys.NON_TNA.value:
            data["content_source"] = "Other Archives catalogues"
            data["search_type"] = "Records at other UK archives"

        data["search_term"] = self.form.fields[FieldsConstant.Q].value

        if self.api_result:
            data["search_total"] = self.api_result.stats_total
        else:
            data["search_total"] = 0

        data["search_filters"] = len(self.selected_filters)

        return data

    def get_context_data(self, **kwargs):
        context: dict = super().get_context_data(**kwargs)

        context["show_banner_for_filters_not_applied"] = (
            self._show_banner_for_filters_not_applied()
        )

        # add more filter options context if applicable
        if filter_context := self._get_context_data_for_more_filter_options():
            context.update(filter_context)

        self.selected_filters = self.build_selected_filters_list()

        notifications = fetch_global_notifications()
        context["global_alert"] = (
            notifications.get("global_alert") if notifications else None
        )
        context["mourning_notice"] = (
            notifications.get("mourning_notice") if notifications else None
        )

        context.update(
            {
                "bucket_list": self.bucket_list,
                "selected_filters": self.selected_filters,
                "analytics_data": self.get_datalayer_data(self.request),
                "bucket_keys": BucketKeys,
                "display_options": Display,
                "fields_constant": FieldsConstant,
                "page_limit_warning_threshold": PAGE_LIMIT_WARNING_THRESHOLD,
                "page_limit_warning_message": PAGE_LIMIT_WARNING_MESSAGE,
            }
        )
        # call to set filter fields visibility after context is set
        self._set_filters_visible_attr(context)
        return context

    def _show_banner_for_filters_not_applied(self) -> bool:
        """Returns True if there are any input params that are not valid filter fields.
        Used in template to show banner to inform user that some filters were not applied.
        """

        input_params = set(self.request.GET.keys())

        # normalize input params to check against form fields - date fields
        date_input_param_suffixes = (
            f"{DATE_YMD_SEPARATOR}{DateKeys.YEAR}",
            f"{DATE_YMD_SEPARATOR}{DateKeys.MONTH}",
            f"{DATE_YMD_SEPARATOR}{DateKeys.DAY}",
        )
        for param in list(input_params):
            if param.endswith(date_input_param_suffixes):
                input_params.discard(param)  # remove date part params
                input_params.add(
                    param.rsplit(DATE_YMD_SEPARATOR, 1)[0]
                )  # add base date field param

        for param in input_params:
            # check if param is a filter field
            if param in FILTER_FIELDS:
                # check if param is not in form fields
                if param not in self.form.fields:
                    return True

        return False

    def _get_context_data_for_more_filter_options(self) -> dict:
        """Returns context data for more filter choices page.
        mfc - more filter choices
        mfc_cancel_and_return_to_search_url: url to cancel and return to search results
        mfc_field: the dynamic multiple choice field for long filter choices
        """

        filter_context = {}
        if self.is_filter_list_applied(self.form):
            cancel_and_return_to_search = (
                f"?{qs_remove_value(self.request.GET, FieldsConstant.FILTER_LIST)}"
            )
            filter_context["mfc_cancel_and_return_to_search_url"] = (
                cancel_and_return_to_search
            )

            # get field name from filter_list value
            filter_list_value = self.form.fields[FieldsConstant.FILTER_LIST].cleaned

            field_name = Aggregation.get_field_name_for_long_aggs_name(
                filter_list_value
            )
            if field_name:
                filter_context["mfc_field"] = self.form.fields.get(field_name)
                filter_context["aggregation"] = Aggregation
        return filter_context

    def build_selected_filters_list(self):
        """Builds a list of selected filters for display and removal links."""

        selected_filters = []
        # TODO: commented code is retained from previous code, want to have q in filter?
        # if request.GET.get("q", None):
        #     selected_filters.append(
        #         {
        #             "label": f"\"{request.GET.get('q')}\"",
        #             "href": f"?{qs_remove_value(request.GET, 'q')}",
        #             "title": f"Remove query: \"{request.GET.get('q')}\"",
        #         }
        #     )
        if self.request.GET.get("search_within", None):
            selected_filters.append(
                {
                    "label": f"Sub query {self.request.GET.get('search_within')}",
                    "href": f"?{qs_remove_value(self.request.GET, 'search_within')}",
                    "title": "Remove search within",
                }
            )
        if field := self.form.fields.get(FieldsConstant.ONLINE, None):
            if field.cleaned:
                selected_filters.append(
                    {
                        "label": field.active_filter_label,
                        "href": f"?{qs_remove_value(self.request.GET, 'online')}",
                        "title": f"Remove {field.active_filter_label.lower()}",
                    }
                )

        self._build_dynamic_multiple_choice_field_filters(selected_filters)

        if isinstance(self.form, (CatalogueSearchTnaForm, CatalogueSearchNonTnaForm)):
            self._build_date_filters(
                existing_filters=selected_filters,
                form_kwargs=self.form_kwargs,
                from_field=self.form.fields.get(FieldsConstant.COVERING_DATE_FROM),
                to_field=self.form.fields.get(FieldsConstant.COVERING_DATE_TO),
            )

        if isinstance(self.form, CatalogueSearchTnaForm):
            self._build_date_filters(
                existing_filters=selected_filters,
                form_kwargs=self.form_kwargs,
                from_field=self.form.fields.get(FieldsConstant.OPENING_DATE_FROM),
                to_field=self.form.fields.get(FieldsConstant.OPENING_DATE_TO),
            )

        return selected_filters

    def _build_dynamic_multiple_choice_field_filters(self, existing_filters):
        """Appends selected filters for dynamic multiple choice fields."""
        for field_name in self.form.fields:
            if isinstance(self.form.fields[field_name], DynamicMultipleChoiceField):
                field = self.form.fields[field_name]
                if field_name == FieldsConstant.LEVEL:
                    choice_labels = {m.level: m.level for m in TnaLevels}
                else:
                    choice_labels = self.form.fields[
                        field_name
                    ].configured_choice_labels

                for item in field.value:
                    existing_filters.append(
                        {
                            "label": f"{field.active_filter_label}: {choice_labels.get(item, item)}",
                            "href": f"?{qs_toggle_value(self.request.GET, field.name, item)}",
                            "title": f"Remove {choice_labels.get(item, item)} {field.active_filter_label.lower()}",
                        }
                    )

    def _build_date_filters(
        self,
        existing_filters: list,
        form_kwargs: QueryDict,
        from_field: FromDateField,
        to_field: ToDateField,
    ):
        """Appends selected filters for date fields. Builds filters to remove
        date fields from url query string.
        """

        for field in (from_field, to_field):
            if field.cleaned:
                # build only when we have a valid date
                qs_value = self._build_href_for_date_filter(
                    form_kwargs=form_kwargs, field=field
                )

                label_value = field.cleaned.strftime(DATE_DISPLAY_FORMAT)

                existing_filters.append(
                    {
                        "label": f"{field.active_filter_label}: {label_value}",
                        "href": f"?{qs_value}",
                        "title": f"Remove {label_value} {field.active_filter_label.lower()}",
                    }
                )

    def _build_href_for_date_filter(
        self,
        form_kwargs: QueryDict,
        field: FromDateField | ToDateField,
    ) -> str:
        """Builds href for date filter removal."""

        year, month, day = (
            field.value.get(date_key)
            for date_key in (
                DateKeys.YEAR.value,
                DateKeys.MONTH.value,
                DateKeys.DAY.value,
            )
        )
        filter_name = ""
        qs_value = ""

        if year:
            date_key = DateKeys.YEAR.value
            filter_name = f"{field.name}-{date_key}"
            return_object = bool(year and month)  # False if last date part
            qs_value = qs_toggle_value(
                existing_qs=form_kwargs.get("data"),  # start from original query dict
                filter=filter_name,
                by=year,
                return_object=return_object,
            )

            if month:
                date_key = DateKeys.MONTH.value
                filter_name = f"{field.name}-{date_key}"
                return_object = bool(month and day)  # False if last date part
                qs_value = qs_toggle_value(
                    existing_qs=qs_value,  # chain from previous part
                    filter=filter_name,
                    by=month,
                    return_object=return_object,
                )

                if day:
                    # all date parts present
                    date_key = DateKeys.DAY.value
                    filter_name = f"{field.name}-{date_key}"
                    qs_value = qs_toggle_value(
                        existing_qs=qs_value,  # chain from previous part
                        filter=filter_name,
                        by=day,
                        return_object=False,  # last date part, returns string
                    )

        return qs_value

    def _set_filters_visible_attr(self, context):
        """Sets filter fields visibility based on current form state and api results.
        Also sets context['filters_visible'] to indicate if any filters are visible.

        Calls and sets individual filter field's is_visible attribute only when group
        field has a valid value.

        NOTE: Ensure that this method is called after all context data is set to
        determine visibility.
        """

        has_results = bool(self.api_result and self.api_result.stats_total > 0)

        # overall filters visibility
        group = self.form.fields[FieldsConstant.GROUP].cleaned

        # typically used to show/hide the filters label
        context["filters_visible"] = False  # default to False
        # valid group value present
        if group:
            # hide filters - only online field has error and no results
            if (
                (
                    group == BucketKeys.TNA.value
                    and FieldsConstant.ONLINE in self.form.errors
                    and len(self.form.errors) == 1
                )
                and not has_results
                or (
                    not has_results
                    and len(self.form.errors) == 0
                    and len(self.form.non_field_errors) == 0
                    and self.selected_filters == []
                )
                or (
                    not has_results
                    # using any() since there could be either sort or display
                    # field errors or both
                    and any(
                        field in self.form.errors
                        for field in (FieldsConstant.SORT, FieldsConstant.DISPLAY)
                    )
                    and self.selected_filters == []
                )
            ):
                pass  # default is False
            # everything else, show filters
            else:
                context["filters_visible"] = True

        # call individual group specific filter visibility setters only when
        # group field has a valid value, since fields depend on group value
        if group == BucketKeys.TNA.value:
            self._set_tna_filter_attr(has_results)
        elif group == BucketKeys.NON_TNA.value:
            self._set_non_tna_filter_attr(has_results)

    def _set_tna_filter_attr(self, has_results):
        """Sets TNA specific filter fields visibility. The is_visible
        attribute is added dynamically here instead of the field definition
        to allow more complex logic based on form state and api results.
        """

        # online filter
        self.form.fields[FieldsConstant.ONLINE].is_visible = False
        if has_results:
            self.form.fields[FieldsConstant.ONLINE].is_visible = True

        # covering date filters
        self.form.fields[FieldsConstant.COVERING_DATE_FROM].is_visible = False
        self.form.fields[FieldsConstant.COVERING_DATE_TO].is_visible = False
        if (
            has_results
            or self.form.fields[FieldsConstant.COVERING_DATE_FROM].value.get("year")
            or self.form.fields[FieldsConstant.COVERING_DATE_TO].value.get("year")
        ):
            # visible if api results or input values are set
            self.form.fields[FieldsConstant.COVERING_DATE_FROM].is_visible = True
            self.form.fields[FieldsConstant.COVERING_DATE_TO].is_visible = True

        # collection filter
        self.form.fields[FieldsConstant.COLLECTION].is_visible = False
        if self.form.fields[FieldsConstant.COLLECTION].items:
            # visible if items set (with api agg values or input values)
            self.form.fields[FieldsConstant.COLLECTION].is_visible = True

        # subject filter
        self.form.fields[FieldsConstant.SUBJECT].is_visible = False
        if self.form.fields[FieldsConstant.SUBJECT].items:
            # visible if items set (with api agg values or input values)
            self.form.fields[FieldsConstant.SUBJECT].is_visible = True

        # level filter
        self.form.fields[FieldsConstant.LEVEL].is_visible = False
        if self.form.fields[FieldsConstant.LEVEL].items:
            # visible if items set (with api agg values or input values)
            self.form.fields[FieldsConstant.LEVEL].is_visible = True

        # opening date filters
        self.form.fields[FieldsConstant.OPENING_DATE_FROM].is_visible = False
        self.form.fields[FieldsConstant.OPENING_DATE_TO].is_visible = False
        if (
            has_results
            or self.form.fields[FieldsConstant.OPENING_DATE_FROM].value.get("year")
            or self.form.fields[FieldsConstant.OPENING_DATE_TO].value.get("year")
        ):
            # visible if api results or input values are set
            self.form.fields[FieldsConstant.OPENING_DATE_FROM].is_visible = True
            self.form.fields[FieldsConstant.OPENING_DATE_TO].is_visible = True

        # closure filter
        self.form.fields[FieldsConstant.CLOSURE].is_visible = False
        if self.form.fields[FieldsConstant.CLOSURE].items:
            # visible if items set (with api agg values or input values)
            self.form.fields[FieldsConstant.CLOSURE].is_visible = True

    def _set_non_tna_filter_attr(self, has_results):
        """Sets Non TNA specific filter fields visibility. The is_visible
        attribute is added dynamically here instead of the field definition
        to allow more complex logic based on form state and api results.
        """

        # covering date filters
        self.form.fields[FieldsConstant.COVERING_DATE_FROM].is_visible = False
        self.form.fields[FieldsConstant.COVERING_DATE_TO].is_visible = False
        if (
            has_results
            or self.form.fields[FieldsConstant.COVERING_DATE_FROM].value.get("year")
            or self.form.fields[FieldsConstant.COVERING_DATE_TO].value.get("year")
        ):
            # visible if api results or input values are set
            self.form.fields[FieldsConstant.COVERING_DATE_FROM].is_visible = True
            self.form.fields[FieldsConstant.COVERING_DATE_TO].is_visible = True

        # held_by filter
        self.form.fields[FieldsConstant.HELD_BY].is_visible = False
        if self.form.fields[FieldsConstant.HELD_BY].items:
            # visible if items set (with api agg values or input values)
            self.form.fields[FieldsConstant.HELD_BY].is_visible = True


class AdvancedSearchView(TemplateView):
    template_name = "search/advanced_search_js.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(self._base_context())
        context["request"] = self.request
        context["bucket_keys"] = BucketKeys
        return context

    def _base_context(self) -> dict:
        notifications = fetch_global_notifications() or {}
        return {
            "mourning_notice": notifications.get("mourning_notice")
            if notifications
            else None,
            "global_alert": notifications,
        }

    def get(self, request, *args, **kwargs):
        # If query parameters present, treat as form submission (GET-based search)
        form = AdvancedSearchForm(data=request.GET)
        context = self.get_context_data()
        context["form"] = form
        return self.render_to_response(context)

    def post(self, request, *args, **kwargs):

        form_data = request.POST.copy()

        form_data.setdefault(FieldsConstant.GROUP, BucketKeys.TNA)

        form = AdvancedSearchForm(data=form_data)

        context = self.get_context_data()
        context["form"] = form

        if not form.is_valid():
            return self.render_to_response(context)

        redirect_qs, errors = _build_advanced_search_query(form)
        if errors:
            # attach build-time errors to the form so template can render them
            form.add_non_field_error(errors)
            return self.render_to_response(context)

        search_url = reverse("search:catalogue")
        return redirect(f"{search_url}?{redirect_qs}")


def _cleaned_list(form: AdvancedSearchForm, field_name: str) -> list[str]:
    """Returns a list of non-empty, stripped lines from the specified form field."""

    return [
        line.strip()
        for line in (form.fields[field_name].cleaned or "").splitlines()
        if line.strip()
    ]


def _build_q(form: AdvancedSearchForm | AdvancedSearchQForm) -> str:
    """Builds the main query string from form data.

    Quoting and escaping behaviour
    ------------------------------
    - Server-side: `_quote_if_needed` escapes backslashes and double quotes
      (so an input like `He said "hi"` becomes `"He said \"hi\""`) and
      wraps values containing spaces in double quotes. This ensures API
      query parts are well-formed and avoids injection of unbalanced quotes.
    - Client-side preview: `AdvancedSearchBuildQView` uses this same builder
      and returns structured parts for `src/scripts/advanced-search-query.js`
      to render.
    """

    query = ""
    for part in _build_q_parts(form):
        value = part["value"]

        if not query:
            query = value
        elif part["type"] == "paren" and value == ")":
            query = f"{query})"
        elif query.endswith("("):
            query = f"{query}{value}"
        else:
            query = f"{query} {value}"

    return query


def _build_q_parts(
    form: AdvancedSearchForm | AdvancedSearchQForm,
) -> list[dict[str, str]]:
    """Build structured preview parts for the main query string."""

    all_words = (form.fields[FieldsConstant.ALL_WORDS].cleaned or "").strip()
    exact_words = _cleaned_list(form, FieldsConstant.EXACT_WORDS)
    any_words = _cleaned_list(form, FieldsConstant.ANY_WORDS)
    ignore_words = _cleaned_list(form, FieldsConstant.IGNORE_WORDS)

    parts: list[dict[str, str]] = []
    if all_words:
        parts.append({"type": "term", "value": all_words})

    for word in exact_words:
        if parts:
            parts.append({"type": "operator", "value": "AND"})
        parts.append({"type": "term", "value": f'"{word}"'})

    if any_words:
        if parts:
            parts.append({"type": "operator", "value": "AND"})
        if len(any_words) > 1:
            parts.append({"type": "paren", "value": "("})
        for index, word in enumerate(any_words):
            if index:
                parts.append({"type": "operator", "value": "OR"})
            parts.append({"type": "term", "value": _quote_if_needed(word)})
        if len(any_words) > 1:
            parts.append({"type": "paren", "value": ")"})

    for word in ignore_words:
        parts.append({"type": "operator", "value": "NOT"})
        parts.append({"type": "term", "value": f'"{word}"'})

    return parts


def _build_advanced_search_query(form: AdvancedSearchForm) -> tuple[str, list[str]]:
    """Builds the advanced search query from the form data and returns a tuple containing
    the URL-encoded query string and a list of errors.
    Note: `references` are sent as a dedicated query param for Rosetta filter
    """

    group = form.fields[FieldsConstant.GROUP].cleaned
    params: dict[str, str] = {
        FieldsConstant.GROUP: group or BucketKeys.TNA,
    }

    params[FieldsConstant.Q] = _build_q(form)

    if references := _cleaned_list(form, FieldsConstant.REFERENCES):
        params[FieldsConstant.REFERENCE_NUMBER] = references

    # set the covering date from and to parameters for the query
    if form.fields[FieldsConstant.COVERING_DATE_FROM].cleaned:
        params[
            FieldsConstant.COVERING_DATE_FROM + DATE_YMD_SEPARATOR + DateKeys.YEAR
        ] = form.fields[FieldsConstant.COVERING_DATE_FROM].value.get(DateKeys.YEAR)
        params[
            FieldsConstant.COVERING_DATE_FROM + DATE_YMD_SEPARATOR + DateKeys.MONTH
        ] = form.fields[FieldsConstant.COVERING_DATE_FROM].value.get(DateKeys.MONTH)
        params[
            FieldsConstant.COVERING_DATE_FROM + DATE_YMD_SEPARATOR + DateKeys.DAY
        ] = form.fields[FieldsConstant.COVERING_DATE_FROM].value.get(DateKeys.DAY)

    if form.fields[FieldsConstant.COVERING_DATE_TO].cleaned:
        params[FieldsConstant.COVERING_DATE_TO + DATE_YMD_SEPARATOR + DateKeys.YEAR] = (
            form.fields[FieldsConstant.COVERING_DATE_TO].value.get(DateKeys.YEAR)
        )
        params[
            FieldsConstant.COVERING_DATE_TO + DATE_YMD_SEPARATOR + DateKeys.MONTH
        ] = form.fields[FieldsConstant.COVERING_DATE_TO].value.get(DateKeys.MONTH)
        params[FieldsConstant.COVERING_DATE_TO + DATE_YMD_SEPARATOR + DateKeys.DAY] = (
            form.fields[FieldsConstant.COVERING_DATE_TO].value.get(DateKeys.DAY)
        )
    return urlencode(params, doseq=True), []


class AdvancedSearchBuildQView(View):
    """Build an advanced search query for q param and return it as JSON for the query preview."""

    def post(self, request, *args, **kwargs):
        form = AdvancedSearchQForm(request.POST)
        if form.is_valid():
            return JsonResponse({"q": _build_q(form), "parts": _build_q_parts(form)})
        # return empty JSON response if the form is not valid
        return JsonResponse({})


class MDRSearchView(CatalogueSearchView):
    """Manorial Documents Register (MDR) search.

    Renders the search form when no search has been submitted, or when the
    search terms are invalid. Otherwise queries the API and renders the results,
    reusing the catalogue search buckets, filters and pagination."""

    templates = {
        "search": "search/mdr_search.html",
        "default": "search/mdr_results.html",
    }
    template_name = templates.get("default")

    # manors are records at other UK archives
    default_group = BucketKeys.NON_TNA.value

    # params submitted by the MDR search form
    search_fields = (
        FieldsConstant.Q,
        FieldsConstant.PARISH,
        FieldsConstant.COUNTY,
    )

    def setup(self, request: HttpRequest, *args, **kwargs) -> None:
        """Creates the MDR form instance and attributes used by the catalogue
        search mixins."""

        # skip CatalogueSearchFormMixin.setup() which creates the catalogue forms
        super(CatalogueSearchFormMixin, self).setup(request, *args, **kwargs)
        self.form_kwargs = self.get_form_kwargs()

        self.bucket_list: BucketList = copy.deepcopy(CATALOGUE_BUCKETS)
        self.api_result = None
        self.query = ""

        self.form = MDRSearchForm(**self.form_kwargs)

        # keep current bucket key for display focus
        self.current_bucket_key = self.form.fields[FieldsConstant.GROUP].value

        self.validate_suspicious_operation()

    def get(self, request, *args, **kwargs) -> HttpResponse:
        if self.is_search_submitted():
            return super().get(request, *args, **kwargs)

        try:
            return self.render_search_form()
        except PageNotFound:
            return errors_view.page_not_found_error_view(request=self.request)

    def is_search_submitted(self) -> bool:
        """Returns True when any of the MDR search form params are present."""
        return any(field_name in self.request.GET for field_name in self.search_fields)

    def render_search_form(self) -> HttpResponse:
        """Renders the search form, with errors when the form has been validated."""

        self.template_name = self.templates.get("search")
        return super().form_invalid()

    def form_invalid(self) -> HttpResponse:
        """Renders the search form when the search terms are invalid, otherwise
        renders the results template with errors or no results."""

        if any(self.form.fields[field_name].error for field_name in self.search_fields):
            return self.render_search_form()
        return super().form_invalid()

    def get_api_params(self, form: MDRSearchForm, current_bucket: Bucket) -> dict:
        """The API params
        filter: for querying buckets, MDR search terms, country, dates
        aggs: for checkbox items with counts."""

        filters = [f"group:{current_bucket.key}", *MDR_API_FILTERS]

        if parish := form.fields[FieldsConstant.PARISH].cleaned:
            filters.append(f"{MDR_API_FILTER_PARISH}:{parish}")

        if county := form.fields[FieldsConstant.COUNTY].cleaned:
            filters.append(f"{MDR_API_FILTER_COUNTY}:{county}")
        else:
            # TODO: backend - county and country use the same API field, and
            # filters on the same field are OR'd, so the country filter is only
            # applied without a county (a county is within a single country)
            filters.extend(
                f"{MDR_API_FILTER_COUNTRY}:{country}"
                for country in form.fields[FieldsConstant.COUNTRY].cleaned
            )

        filters.extend(self._get_mdr_date_api_params(form))

        return {
            "filter": filters,
            "aggs": [MDR_API_AGGS_COUNTRY],
        }

    def _get_mdr_date_api_params(self, form: MDRSearchForm) -> list[str]:
        """Returns the record date API params. Record creators have start and
        end dates rather than covering dates. Ex for 'from' 1300 and 'to' 1500,
        manors with a start date on or after 1300 and an end date on or before 1500."""

        filter_list = []
        filter_map = {
            FieldsConstant.COVERING_DATE_FROM: MDR_API_FILTER_START_DATE
            + ":(>={year}-{month}-{day})",
            FieldsConstant.COVERING_DATE_TO: MDR_API_FILTER_END_DATE
            + ":(<={year}-{month}-{day})",
        }
        for field_name, filter_format in filter_map.items():
            if cleaned_date := form.fields[field_name].cleaned:
                filter_list.append(
                    filter_format.format(
                        year=cleaned_date.year,
                        month=cleaned_date.month,
                        day=cleaned_date.day,
                    )
                )
        return filter_list

    def process_api_result(self, form: MDRSearchForm, api_result: APISearchResponse):
        """The country aggregation includes all places e.g. regions and counties,
        only keep the countries used by the country filter."""

        for aggregation in api_result.aggregations:
            if aggregation.get("name") == MDR_API_AGGS_COUNTRY:
                aggregation["entries"] = [
                    entry
                    for entry in aggregation.get("entries", [])
                    if entry.get("value") in MDR_COUNTRIES
                ]
                aggregation["other"] = 0

        super().process_api_result(form, api_result)

    def get_context_data(self, **kwargs):
        context: dict = super().get_context_data(**kwargs)

        # TODO: backend - API bucket counts are not scoped to the MDR search,
        # show the results total for the current bucket only
        for bucket in self.bucket_list:
            bucket.record_count = None
            if bucket.is_current and self.api_result:
                bucket.record_count = self.api_result.stats_total

        search_terms = self._get_search_terms()

        # keep the MDR search terms when switching between buckets
        for bucket in self.bucket_list:
            bucket.href = "?" + urlencode(
                {FieldsConstant.GROUP: bucket.key} | search_terms
            )

        # reset filters keeps the search terms, bucket and display
        context["reset_filters_href"] = "?" + urlencode(
            {
                FieldsConstant.GROUP: self.form.fields[FieldsConstant.GROUP].value,
                FieldsConstant.DISPLAY: self.form.fields[FieldsConstant.DISPLAY].value,
            }
            | search_terms
        )

        return context

    def _get_search_terms(self) -> dict[str, str]:
        """Returns the MDR search terms that have a value."""

        return {
            field_name: self.form.fields[field_name].value
            for field_name in self.search_fields
            if self.form.fields[field_name].value
        }

    def build_selected_filters_list(self):
        """Builds a list of selected filters for display and removal links.
        The Manor filter is always applied to the MDR search."""

        selected_filters = [
            {
                "label": "Manor",
                # TODO: confirm with design, removing the manor filter searches
                # the general catalogue for the manor name
                "href": f"{reverse('search:catalogue')}?"
                + urlencode(
                    {FieldsConstant.Q: self.form.fields[FieldsConstant.Q].value}
                ),
                "title": "Remove manor filter",
            }
        ]

        selected_filters.extend(
            selected_filter
            for selected_filter in super().build_selected_filters_list()
            # the country filter is not applied with a county
            if not (
                self.form.fields[FieldsConstant.COUNTY].cleaned
                and selected_filter["label"].startswith(
                    self.form.fields[FieldsConstant.COUNTRY].active_filter_label
                )
            )
        )

        self._build_date_filters(
            existing_filters=selected_filters,
            form_kwargs=self.form_kwargs,
            from_field=self.form.fields.get(FieldsConstant.COVERING_DATE_FROM),
            to_field=self.form.fields.get(FieldsConstant.COVERING_DATE_TO),
        )

        return selected_filters

    def _set_filters_visible_attr(self, context):
        """Sets filter fields visibility based on current form state and api results.
        Also sets context['filters_visible'] to indicate if any filters are visible."""

        has_results = bool(self.api_result and self.api_result.stats_total > 0)

        context["filters_visible"] = has_results

        # covering date filters, visible if api results or input values are set
        date_from = self.form.fields[FieldsConstant.COVERING_DATE_FROM]
        date_to = self.form.fields[FieldsConstant.COVERING_DATE_TO]
        date_from.is_visible = date_to.is_visible = bool(
            has_results or date_from.value.get("year") or date_to.value.get("year")
        )

        # country filter, visible if items set (with api agg values or input values)
        # and not searching within a county
        country = self.form.fields[FieldsConstant.COUNTRY]
        country.is_visible = bool(
            country.items and not self.form.fields[FieldsConstant.COUNTY].cleaned
        )
