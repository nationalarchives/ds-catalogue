"""Parliamentary archives related search utilities."""

import logging

from django.http import HttpRequest

from config.utils.query_string import qs_toggle_value

from .buckets import Aggregation
from .constants import (
    LONG_AGGS_PARLIAMENTARY_ARCHIVE,
    MAX_FILTER_CHOICES,
    NESTED_CHILDREN_KEY,
    PARLIAMENTARY_ARCHIVE_COLLECTION_PARENT_VALUE,
    FieldsConstant,
)

logger = logging.getLogger(__name__)


def is_parliamentary_archive_parent(value: str):
    """Returns True if the value represents a parliamentary archive parent collection. False otherwise."""

    return value == PARLIAMENTARY_ARCHIVE_COLLECTION_PARENT_VALUE


def is_parliamentary_archive_child(value: str):
    """Returns True if the value represents a parliamentary archive child collection. False otherwise."""

    return value.startswith(
        PARLIAMENTARY_ARCHIVE_COLLECTION_PARENT_VALUE
    ) and not is_parliamentary_archive_parent(value)


def is_parent_or_child_selected(selected_values: list[str]) -> bool:
    """Returns True if the selection contains any parliamentary archive parent or child."""

    return any(
        is_parliamentary_archive_parent(value) or is_parliamentary_archive_child(value)
        for value in selected_values
    )


def is_collection_filter_list_applied(form):
    """Returns True if the collection filter list is applied for the collection field. False otherwise."""

    if form.fields.get(FieldsConstant.FILTER_LIST) and form.fields[
        FieldsConstant.FILTER_LIST
    ].cleaned == Aggregation.get_long_aggs_name_for_field_name(
        FieldsConstant.COLLECTION
    ):
        return True

    return False


def is_parliamentary_archive_collection_filter_list_applied(form):
    """Returns True if the parliamentary archives collection filter list is applied. False otherwise."""

    if (
        form.fields.get(FieldsConstant.FILTER_LIST)
        and form.fields[FieldsConstant.FILTER_LIST].cleaned
        == LONG_AGGS_PARLIAMENTARY_ARCHIVE
    ):
        return True

    return False


def get_non_parliamentary_archive_selections(selected_values: list[str]) -> list[str]:
    """Returns the selections that are not parliamentary archive parent or child."""

    return [
        value
        for value in selected_values
        if not (
            is_parliamentary_archive_parent(value)
            or is_parliamentary_archive_child(value)
        )
    ]


def filter_api_entries(
    api_entries: list[dict[str, str | int]] | dict[str, str | int],
) -> list[dict[str, str | int]]:
    """Filter out API entries for parliamentary archives where the parent has doc_count 0.
    This ensures that the parent entry with doc_count 0 is not included in the choices.
    Note: This handles a CIIM-specific edge case. Call this at start of processing API
    entries to minimise conditional logic later in the processing pipeline. Also ensures
    consistency in the data format returned.
    """

    if isinstance(api_entries, dict) and api_entries == {"value": "Y", "doc_count": 0}:
        # Special case: api returns single entry for parent "Y" with zero doc_count as dict
        # remove the empty parent and return list for consistency
        # e.g. when an invalid collection is queried ?collection=PIZZA
        return []

    # Special case: api returns parent entry "Y" with zero doc_count
    # remove empty parent entry with doc_count 0 and retain all other entries
    return [
        entry
        for entry in api_entries
        if not (
            entry.get("value") == PARLIAMENTARY_ARCHIVE_COLLECTION_PARENT_VALUE
            and entry.get("doc_count") == 0
        )
    ]


def build_choice_api_data_for_collection_filter(
    field_name: str,
    form,
    choice_api_data: list[dict[str, str | int]],
    request: HttpRequest,
) -> list[dict[str, str | int | list[dict[str, str | int]]]]:
    """Builds choice API data for the collection field, handling both direct and nested choices."""

    if is_collection_filter_list_applied(form):
        # set to direct updating choices, items for long filters page that
        # do not have nested choices
        form.fields[field_name].collection_filter_list_applied = True
        choice_api_data = prepare_api_long_filter_list_entries_for_collections(
            choice_api_data, form.fields[field_name].value
        )
    elif is_parliamentary_archive_collection_filter_list_applied(form):
        # set to direct updating choices, items for long filters page that
        # do not have nested choices
        form.fields[
            field_name
        ].parliamentary_archive_collection_filter_list_applied = True
        choice_api_data = (
            prepare_api_long_filter_list_entries_for_parliamentary_archives(
                choice_api_data, form.fields[field_name].value
            )
        )
    else:
        # set request for nested choice more options link handling
        form.fields[field_name].request = request
        nested_choice_api_data = (
            prepare_api_parent_child_entries_for_parliamentary_archives(choice_api_data)
        )
        choice_api_data = nested_choice_api_data

    return choice_api_data


def prepare_api_parent_child_entries_for_parliamentary_archives(
    api_entries: list[dict[str, str | int]],
) -> list[dict[str, str | int | list[dict]]]:
    """Returns transformed entries with parent positioned correctly and children nested appropriately.

    Note:
    "Y" represents the parent collection for parliamentary archives.
    "YHC" and "YHL" represent child collections under the parent "Y".

    Format:
    1. If children exist, attach children to the parent entry under the key specified by NESTED_CHILDREN_KEY.
        E.g.:
        api entries before transformation:
            [{"value": "BT", "doc_count": 50},
            {"value": "Y", "doc_count": 15},
            {"value": "WO", "doc_count": 12},
            {"value": "YHC", "doc_count": 13},
            {"value": "YHL", "doc_count": 9}]
        api entries after transformation:
            [{"value": "BT", "doc_count": 50},
            {"value": "Y", "doc_count": 15,
                            "children": [{"value": "YHC", "doc_count": 13},
                                         {"value": "YHL", "doc_count": 9}],
            {"value": "WO", "doc_count": 12}}]
    2. Remove empty parent entry: { "value": "Y", "doc_count": 0 }
    3. Preserve original order of entries and adjust position of parent "Y" if it appears after
    MAX_FILTER_CHOICES (e.g. 10 entries) if necessary so that it remains visible (subject to FE constraints)
    """

    parent = None
    children = []
    remaining = []
    original_parent_index = None

    # Identify the parent, children, and remaining entries
    for index, entry in enumerate(api_entries):
        value = entry["value"]

        if is_parliamentary_archive_parent(value):
            parent = entry.copy()
            original_parent_index = index
        elif is_parliamentary_archive_child(value):
            children.append(entry.copy())
        else:
            remaining.append(entry.copy())

    # If no parent exists, return the entries unchanged
    if parent is None:
        # The API is expected to return parliamentary child collections
        # (e.g. YHC, YHL) together with their parent collection (Y).
        # Log unexpected child-only responses rather than synthesising the parent
        # or raising an error that would that would prevent the page from loading.
        if children:
            logger.warning(
                "Received parliamentary child collections without parent collection Y",
            )
        return remaining

    # Attach children to the parent
    if children:
        parent[NESTED_CHILDREN_KEY] = children

    # Preserve the parent's original relative position
    adjusted_index = sum(
        1
        for entry in api_entries[:original_parent_index]
        if not is_parliamentary_archive_child(entry["value"])
    )

    # Insert the parent back into the remaining entries at its adjusted index
    remaining.insert(adjusted_index, parent)

    # Find the current index of the parent in the remaining entries
    parent_index = next(
        (
            i
            for i, entry in enumerate(remaining)
            if is_parliamentary_archive_parent(entry["value"])
        ),
        None,
    )

    # Keep the parent visible after its children have been nested.
    if parent_index >= MAX_FILTER_CHOICES:
        remaining.insert(MAX_FILTER_CHOICES - 1, remaining.pop(parent_index))

    return remaining


def prepare_api_long_filter_list_entries_for_collections(
    api_entries: list[dict[str, str | int]], selected_values: list[str]
):
    """Returns transformed entries that are used for long filter lists. Preserves the original
    order of entries and adjusts the position of parliamentary archive parent if necessary."""

    def prepare_entries_parent_without_children(
        api_entries: list[dict[str, str | int]],
    ) -> list[dict[str, str | int]]:
        """This is usually for entries related to the "See more collections" link.
        Keep parent entries and other entries, discarding child entries.
        Preserves the original order of entries. Adjusts parent's position if necessary."""

        # Remove child entries
        remaining = [
            entry.copy()
            for entry in api_entries
            if not is_parliamentary_archive_child(entry["value"])
        ]

        # Find the current index of the parent in the remaining entries
        parent_index = next(
            (
                i
                for i, entry in enumerate(remaining)
                if is_parliamentary_archive_parent(entry["value"])
            ),
            None,
        )

        # Move Y to the 10th position if it is outside the first 10
        if parent_index is not None:
            if parent_index >= MAX_FILTER_CHOICES:
                remaining.insert(
                    MAX_FILTER_CHOICES - 1,
                    remaining.pop(parent_index),
                )

        return remaining

    if is_parent_or_child_selected(selected_values):
        # Return all API entries as-is when a parent or child is selected.
        # This usually applies to the "see more" links for a Parliamentary Archives parent collection.
        return api_entries
    else:
        # If neither parent nor child is selected, prepare the entries without children.
        # This usually applies to the generic link e.g. "See more collections" link.
        return prepare_entries_parent_without_children(api_entries)


def prepare_api_long_filter_list_entries_for_parliamentary_archives(
    api_entries: list[dict[str, str | int]], selected_values: list[str]
):
    """Prepare API entries for long filter lists related to parliamentary archives.
    Keeps only child entries and preserves their original order."""

    # Consider only child entries for the long filter list
    child_entries = [
        entry.copy()
        for entry in api_entries
        if is_parliamentary_archive_child(entry["value"])
    ]

    return child_entries


def remove_parliamentary_archives_parent_collection_filter(
    params: dict[str, str | list[str]],
) -> dict[str, str | list[str]]:
    """Remove the Parliamentary Archives parent filter if any child collection filter is present.
    E.g.
    before adjustment params: {'filter': ['group:tna', 'collection:Y', 'collection:YHC']}
    after adjustment params: {'filter': ['group:tna', 'collection:YHC']}
    """

    filter_name = FieldsConstant.COLLECTION
    if filter_values := params.get("filter", []):
        # split out the collection filter values from the overall filter list
        collection_filter_values = [
            f.split(":", 1)[1] for f in filter_values if f.startswith(f"{filter_name}:")
        ]

        # remove parent collection filter if any child collection filter is present
        params["filter"] = [
            value
            for value in filter_values
            if not (
                value.startswith(f"{filter_name}:")
                and is_parliamentary_archive_parent(value.split(":", 1)[1])
                and any(
                    is_parliamentary_archive_child(child)
                    for child in collection_filter_values
                )
            )
        ]

    return params


def reset_long_filter_list_for_parliamentary_archives(
    params: dict[str, str | list[str]],
) -> dict[str, str | list[str]]:
    """Reset long filter list for parliamentary archives.
    E.g.
    before adjustment params: {'aggs': 'longCollectionY'}
    after adjustment params: {'aggs': 'longCollection'}
    """

    # Long filter adjustment for parliamentary archives
    # Reset long aggs at API level
    if params.get("aggs") == LONG_AGGS_PARLIAMENTARY_ARCHIVE:
        params["aggs"] = Aggregation.get_long_aggs_name_for_field_name(
            FieldsConstant.COLLECTION
        )

    return params


def build_collection_active_filters(
    choice_labels: dict[str, str],
    collection_field,
    request: HttpRequest,
    existing_filters: list[dict[str, str]],
):
    """Build active filters for the Parliamentary Archives collection field."""

    # Note: copy the input values to avoid modifying the original field value directly
    input_values = collection_field.value.copy()

    # if child and no parent is selected,
    # add parent active filter since Parent should be visible if any child is selected
    # and data contains parent
    for value in input_values:
        if is_parliamentary_archive_child(value):
            parent_value = PARLIAMENTARY_ARCHIVE_COLLECTION_PARENT_VALUE
            if parent_value not in input_values and any(
                item["value"] == parent_value for item in collection_field.items
            ):
                # modify the input values to include the parent if a child is selected
                input_values.append(parent_value)

    for item in input_values:
        href = f"?{qs_toggle_value(request.GET, collection_field.name, item)}"
        if item == PARLIAMENTARY_ARCHIVE_COLLECTION_PARENT_VALUE:
            # Remove all parent and child values from the current field if the parent is selected
            qs = request.GET.copy()
            qs.setlist(
                collection_field.name,
                [
                    value
                    for value in qs.getlist(collection_field.name)
                    if not is_parliamentary_archive_parent(value)
                    and not is_parliamentary_archive_child(value)
                ],
            )
            href = f"?{qs.urlencode()}"

        existing_filters.append(
            {
                "label": f"{collection_field.active_filter_label}: {choice_labels.get(item, item)}",
                "href": href,
                "title": f"Remove {choice_labels.get(item, item)} {collection_field.active_filter_label.lower()}",
            }
        )


def add_parliamentary_archives_child_values_to_first_n(
    item: dict[str, str | int | list[dict]], first_n_values_displayed: list[str]
):
    """Add child values of the given item to the first_n_values_displayed list."""

    if item.get(NESTED_CHILDREN_KEY):
        for child in item[NESTED_CHILDREN_KEY][:MAX_FILTER_CHOICES]:
            first_n_values_displayed.append(child["value"])


def remove_parliamentary_archives_parent_from_api_data(
    api_entries: list[dict[str, str | int]],
) -> list[dict[str, str | int]]:
    """Removes items from the API data that are parliamentary archive parent.
    E.g.
    "Y" is a parliamentary archive parent.
    [{"value": "Y","doc_count": 10},] -> []
    """

    return [
        item
        for item in api_entries
        if not is_parliamentary_archive_parent(item["value"])
    ]


def build_hidden_collections_for_filter_list(form, is_filter_list_applied) -> list[str]:
    """Builds a list of hidden collections for the current form."""

    hidden_collections = []
    if is_filter_list_applied:
        input_values = form.fields[FieldsConstant.COLLECTION].value
        # has parent or child
        if is_parent_or_child_selected(input_values):
            # parent collection filter for parliamentary archives is not visible for selection, show it as hidden if applicable
            hidden_collections = [PARLIAMENTARY_ARCHIVE_COLLECTION_PARENT_VALUE]

        if is_parliamentary_archive_collection_filter_list_applied(form):
            non_parliamentary_archive_selections = (
                get_non_parliamentary_archive_selections(input_values)
            )
            hidden_collections.extend(non_parliamentary_archive_selections)

    return hidden_collections


def prepare_collection_choices(
    api_entries: list[dict[str, str | int]], config_collection_names: dict[str, str]
) -> tuple[tuple[str, str], ...]:
    """Prepares collection choices for the form. Returns a tuple of tuples containing collection choices, with configured names first,
    followed by unknown API values.
    """

    # Extract API values
    api_values = {item["value"] for item in api_entries}

    # Identify missing entries:
    # This may be due to discrepancies between the configured collection names and the API data.

    # Missing collection values from configured names not present in API data
    missing_collection_values_in_api_data = [
        name for name in config_collection_names if name not in api_values
    ]
    if missing_collection_values_in_api_data:
        logger.warning(
            f"Missing collection values in API data [5+]: {missing_collection_values_in_api_data[:5]}"
        )

    # Missing API values not present in the configured collection names
    missing_api_data_in_names = [
        value for value in api_values if value not in config_collection_names
    ]
    if missing_api_data_in_names:
        logger.warning(
            f"Missing API values not present in the configured collection names [5+]: {missing_api_data_in_names[:5]}"
        )

    # Build choices: configured names first, followed by unknown API values
    choices = tuple(
        (k, f"{k} - {v}")
        for k, v in sorted(config_collection_names.items(), key=lambda x: x[1])
    )

    # Append unknown collection names / API values to the choices
    choices = choices + tuple((value, value) for value in missing_api_data_in_names)

    return choices


def remove_parent_from_selected_values(selected_values: list[str]) -> list[str]:
    """Removes the parent collection from the selected values e.g. Y is removed from the selected values."""
    return [
        value for value in selected_values if not is_parliamentary_archive_parent(value)
    ]


def keep_child_from_selected_values(selected_values: list[str]) -> list[str]:
    """Keeps only the Y-child selections, e.g. YHC, YHL."""
    return [value for value in selected_values if is_parliamentary_archive_child(value)]


def merge_choices(
    existing_choices: list[tuple[str, str, list | None]],
    missing_choices: list[tuple[str, str, list | None]],
) -> list[tuple[str, str, list | None]]:
    """Returns a new list of choices with missing choices merged in.
    Missing Y-prefixed choices are nested under the top-level "Y" choice.
    Other missing choices are appended to the end of the existing choices list.
    """

    existing_choices = existing_choices.copy()
    missing_choices = missing_choices.copy()

    # Find the index of the top-level "Y" choice.
    y_index = next(
        (
            i
            for i, choice in enumerate(existing_choices)
            if choice[0] == PARLIAMENTARY_ARCHIVE_COLLECTION_PARENT_VALUE
        ),
        None,
    )

    if y_index is not None:
        # Copy the existing children of "Y", or initialise an empty list.
        y_choice = existing_choices[y_index]
        y_children = (y_choice[2] or []).copy()

        # Move all "Y"-prefixed entries (excluding "Y") into its children.
        remaining = []

        for choice in missing_choices:
            if is_parliamentary_archive_child(choice[0]):
                y_children.append(choice)
            else:
                remaining.append(choice)

        # Update the "Y" choice with its expanded children.
        existing_choices[y_index] = (*y_choice[:2], y_children)

        # Retain only entries that do not belong under "Y".
        missing_choices = remaining

    # Append all remaining entries to the end of existing choices.
    existing_choices.extend(missing_choices)

    return existing_choices
