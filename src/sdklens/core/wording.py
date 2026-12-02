"""Words every output uses the same way: setting statuses, "found" versus "possible", and how
confidence is explained. Neutral by rule: no output calls a setting or an SDK "safe",
"unsafe" or a "violation"; a setting is at the value the registry documents for child-directed
use, differs from it, was not found, or is set in code.
"""

from __future__ import annotations

import re

from sdklens.core.evidence import Confidence
from sdklens.core.result import SettingResult, SettingStatus
from sdklens.core.text import cell, code, link, md

# Output ids of a setting's status (JSON `settings[].status`, `reports.kids...status`).
AT_DOCUMENTED = "at_documented_value"
DIFFERS = "differs_from_documented_value"
NOT_FOUND = "not_found"
SET_IN_CODE = "set_in_code"
FOUND_IN_SOURCE = "found_in_source"
SERVER_SIDE = "server_side"
UNRESOLVED = "unresolved"
NOT_CHECKED = "not_checked"

SETTING_STATUSES: tuple[str, ...] = (
    AT_DOCUMENTED,
    DIFFERS,
    NOT_FOUND,
    SET_IN_CODE,
    FOUND_IN_SOURCE,
    SERVER_SIDE,
    UNRESOLVED,
    NOT_CHECKED,
)

SETTING_TEXT: dict[str, str] = {
    AT_DOCUMENTED: "setting found, at the value documented for child-directed use",
    DIFFERS: "setting found; value differs from the documented child-directed value",
    NOT_FOUND: "not found in build (the SDK's default applies)",
    SET_IN_CODE: "set in code: not visible in a built app",
    FOUND_IN_SOURCE: "set in code: the call was found in the source code",
    SERVER_SIDE: "a server-side setting: not visible in the app",
    UNRESOLVED: "set from a resource sdklens does not resolve",
    NOT_CHECKED: "not checked by sdklens",
}

# Statuses where sdklens read the value in the build.
CHECKED: frozenset[str] = frozenset({AT_DOCUMENTED, DIFFERS})
# Statuses where the value is not visible in a built app.
NOT_VISIBLE: frozenset[str] = frozenset({SET_IN_CODE, SERVER_SIDE, UNRESOLVED, NOT_CHECKED})

_BY_CORE = {
    SettingStatus.SAFE: AT_DOCUMENTED,
    SettingStatus.NOT_SAFE: DIFFERS,
    SettingStatus.NOT_SET: NOT_FOUND,
    SettingStatus.NOT_VISIBLE: SET_IN_CODE,
    SettingStatus.IN_SOURCE: FOUND_IN_SOURCE,
    SettingStatus.UNRESOLVED: UNRESOLVED,
}

_INIT = re.compile(r"(?i)auto[-_ ]?init|automatic (sdk )?initiali[sz]ation|auto[-_ ]?start\b")
INIT_NOTE = (
    "This setting turns automatic start on or off. With automatic start off, the app may "
    "still start the SDK in its own code; check the code."
)


def setting_status(item: SettingResult) -> str:
    """The output id of a setting's status."""
    if item.status in _BY_CORE:
        return _BY_CORE[item.status]
    if item.setting.where.lower().startswith("server"):
        return SERVER_SIDE
    return NOT_CHECKED


def setting_note(item: SettingResult) -> str | None:
    """A caveat for a setting that starts or stops the SDK (PE-21): its documented value says
    nothing about whether the app starts the SDK another way."""
    if _INIT.search(item.setting.key) or _INIT.search(item.setting.name):
        return INIT_NOTE
    return None


# --- detection -----------------------------------------------------------------------------

FOUND = "found"  # strong evidence (medium or high detection confidence)
POSSIBLE = "possible"  # weak evidence only (low): a string, a <queries> entry, an entitlement


def detection(level: Confidence) -> str:
    return POSSIBLE if level in (Confidence.LOW, Confidence.UNKNOWN) else FOUND


CONFIDENCE_EXPLAINED: tuple[str, ...] = (
    "**Detection confidence** says how sure sdklens is that an SDK is in the app: high when "
    "strong evidence comes from two independent sources (for example the app's code and the "
    "project's lock file), medium from one source, low (shown as *possible*) when only weak "
    "hints were seen, such as a name in a string or a `<queries>` entry.",
    "**Fact confidence** says how strong the source of an ownership fact is: high for a "
    "regulator filing or a current LEI record, medium for the company's own site, low for "
    "news and other secondary sources. Low-confidence and news facts are shown as reported, "
    "not confirmed, and never set an owner-country status.",
)


def settings_table(settings: list[dict[str, object]]) -> list[str]:
    """A compact Markdown table of settings (JSON setting objects), with escaping."""
    rows = ["| Setting | Key | Status | Value | Documented value |", "|---|---|---|---|---|"]
    for s in settings:
        value = code(s["value"]) if s.get("value") is not None else "-"
        status = str(s["status_text"]) + (f". {s['note']}" if s.get("note") else "")
        rows.append(
            "| "
            + " | ".join(
                cell(c)
                for c in (
                    link(str(s["doc_url"]), str(s["name"])),
                    code(s["key"]),
                    md(status),
                    value,
                    code(s["documented_value"]),
                )
            )
            + " |"
        )
    return rows
