from enum import StrEnum

# Elasticsearch limitation: can only return first 10,000 results
# With RESULTS_PER_PAGE=20, PAGE_LIMIT=500 ensures we never request beyond
# that limit: 500 pages × 20 results/page = 10,000 results.
RESULTS_PER_PAGE = 20  # max records to show per page
LONG_FILTER_RESULTS_PER_PAGE = 0  # for long filter, skip pagination to get all options
LONG_FILTER_SUBJECT_PARAMS = {"filter": ["group:tna"], "aggs": "longSubject"}
LONG_FILTER_COLLECTION_PARAMS = {"filter": ["group:tna"], "aggs": "longCollection"}
LONG_FILTER_HELD_BY_PARAMS = {
    "filter": ["group:nonTna", "datatype:record"],
    "aggs": "longHeldBy",
}
PAGE_LIMIT = 500  # max page number that can be queried

# UI: warn users when approaching page limit
PAGE_LIMIT_WARNING_THRESHOLD = PAGE_LIMIT - 5  # Show warning at page 495
PAGE_LIMIT_WARNING_MESSAGE = (
    "Only the first 10,000 results are shown, apply filters to narrow your search."
)

FILTER_DATATYPE_RECORD = "datatype:record"  # filter for records in search results


class Sort(StrEnum):
    """Options for sorting /search results by a given field."""

    RELEVANCE = ""
    TITLE_ASC = "title:asc"
    TITLE_DESC = "title:desc"
    DATE_ASC = "dateCovering:asc"
    DATE_DESC = "dateCovering:desc"


# date format for displaying dates in the UI (e.g. active filters, error message
DATE_DISPLAY_FORMAT = "%d-%m-%Y"


class FieldsConstant:
    Q = "q"
    SORT = "sort"
    LEVEL = "level"
    GROUP = "group"
    COLLECTION = "collection"
    ONLINE = "online"
    SUBJECT = "subject"
    HELD_BY = "held_by"
    CLOSURE = "closure"
    FILTER_LIST = "filter_list"
    ALL_WORDS = "all_words"
    EXACT_WORDS = "exact_words"
    ANY_WORDS = "any_words"
    IGNORE_WORDS = "ignore_words"
    REFERENCES = "references"
    COVERING_DATE_FROM = "covering_date_from"
    COVERING_DATE_TO = "covering_date_to"
    OPENING_DATE_FROM = "opening_date_from"
    OPENING_DATE_TO = "opening_date_to"
    DISPLAY = "display"
    REFERENCE_NUMBER = "reference_number"


FILTER_FIELDS = [
    FieldsConstant.ONLINE,
    FieldsConstant.LEVEL,
    FieldsConstant.COLLECTION,
    FieldsConstant.SUBJECT,
    FieldsConstant.CLOSURE,
    FieldsConstant.HELD_BY,
    FieldsConstant.COVERING_DATE_FROM,
    FieldsConstant.COVERING_DATE_TO,
    FieldsConstant.OPENING_DATE_FROM,
    FieldsConstant.OPENING_DATE_TO,
    FieldsConstant.REFERENCE_NUMBER,
]

SEE_MORE_CHOICES_FIELDS = [
    FieldsConstant.COLLECTION,
    FieldsConstant.SUBJECT,
    FieldsConstant.HELD_BY,
]


class Display(StrEnum):
    """Options for displaying /search results."""

    LIST = "list"
    GRID = "grid"


# Advanced search input limits
ADV_SEARCH_TEXTAREA_MAX_CHARS = 2000
ADV_SEARCH_TEXTAREA_MAX_LINES = 200

PARLIAMENTARY_ARCHIVE_COLLECTION_PARENT_VALUE = "Y"
PARLIAMENTARY_ARCHIVE_COLLECTION_PARENT_HINT = (
    "Select to show more specific collections"
)

# only used at Application level, not part of the API
LONG_AGGS_PARLIAMENTARY_ARCHIVE = "longCollectionY"
PARLIAMENTARY_ARCHIVE_FILTER_LIST_CHOICE = (
    LONG_AGGS_PARLIAMENTARY_ARCHIVE,
    FieldsConstant.COLLECTION,
)

MAX_FILTER_CHOICES = (
    10  # max number of filter choices to display before showing "more" option
)
NESTED_CHILDREN_KEY = "children"
NESTED_IS_PARENT_KEY = "is_parent"
NESTED_IS_CHILD_KEY = "is_child"
HINT_KEY = "hint"


# messages that override default date field error messages
DATE_FIELD_ERROR_MESSAGES = {
    "date_part_not_integer": "Entered date must be a real date, for example Year 2017, Month 9, Day 23"
}
