import json
import os

from django.conf import settings
from django.templatetags.static import static
from django.urls import reverse
from jinja2 import Environment
from tna_utilities.content import tna_html
from tna_utilities.string import slugify

from app.lib.xslt_transformations import apply_generic_xsl
from config.utils.date_iso8601 import now_iso_8601, now_iso_8601_date
from config.utils.encoding import base64_decode, base64_encode
from config.utils.json_utils import dump_json, parse_json
from config.utils.markup_truncation import truncate_preserve_mark_tags
from config.utils.number import format_number
from config.utils.query_string import (
    qs_append_value,
    qs_is_value_active,
    qs_remove_value,
    qs_replace_value,
    qs_toggle_value,
    sanitise_search_qs,
)
from config.utils.records import normalise_record_field, override_tna_record_count
from config.utils.string_processing import (
    none_to_empty_string,
    remove_string_case_insensitive,
)


def environment(**options):
    env = Environment(**options)
    env.add_extension("jinja2.ext.do")

    TNA_FRONTEND_VERSION = ""
    try:
        package_lock_json_path = os.path.join(
            os.path.realpath(os.path.dirname(__file__)),
            "../",
            "package-lock.json",
        )
        with open(package_lock_json_path) as package_json:
            data = json.load(package_json)
            TNA_FRONTEND_VERSION = (
                data.get("packages", {})
                .get("node_modules/@nationalarchives/frontend", {})
                .get("version", "")
            )
    except FileNotFoundError:
        # Error getting version of TNA frontend
        pass

    env.globals.update(
        {
            "static": static,
            "app_config": {
                "GA4_ID": settings.GA4_ID,
                "CONTAINER_IMAGE": settings.CONTAINER_IMAGE,
                "BUILD_VERSION": settings.BUILD_VERSION,
                "TNA_FRONTEND_VERSION": TNA_FRONTEND_VERSION,
                "COOKIE_DOMAIN": settings.COOKIE_DOMAIN,
            },
            "feature": {"PHASE_BANNER": settings.FEATURE_PHASE_BANNER},
            "url": reverse,
            "now_iso_8601": now_iso_8601,
            "now_iso_8601_date": now_iso_8601_date,
            "qs_append_value": qs_append_value,
            "qs_is_value_active": qs_is_value_active,
            "qs_remove_value": qs_remove_value,
            "qs_replace_value": qs_replace_value,
            "qs_toggle_value": qs_toggle_value,
        }
    )
    env.filters.update(
        {
            "slugify": slugify,
            "dump_json": dump_json,
            "format_number": format_number,
            "base64_encode": base64_encode,
            "base64_decode": base64_decode,
            "sanitise_search_qs": sanitise_search_qs,
            "normalise_record_field": normalise_record_field,
            "apply_generic_xsl": apply_generic_xsl,
            "parse_json": parse_json,
            "tna_html": tna_html,
            "remove_string_case_insensitive": remove_string_case_insensitive,
            "truncate_preserve_mark_tags": truncate_preserve_mark_tags,
            "override_tna_record_count": override_tna_record_count,
            "none_to_empty_string": none_to_empty_string,
        }
    )
    return env
