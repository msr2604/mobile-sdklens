"""Words every output uses the same way: setting statuses, "found" versus "possible", and how
confidence is explained. Neutral by rule: no output calls a setting or an SDK "safe",
"unsafe" or a "violation"; a setting is at the more protective value the vendor documents,
differs from it, was not found, or is set in code. Only a setting the vendor documents for
children or COPPA (sdklens.core.purpose_of) is called child-directed.
"""

from __future__ import annotations

import re

from sdklens.core import CHILD_DIRECTED, Confidence, SettingResult, SettingStatus, purpose_of
from sdklens.reports.common.markdown import cell, code, link, md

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
    AT_DOCUMENTED: "setting found, at the more protective value per the vendor's docs",
    DIFFERS: "setting found; value differs from the more protective value per the vendor's docs",
    # A static scan cannot see a value the app sets in code at run time, so it never says
    # outright that the SDK's default applies.
    NOT_FOUND: "not found in the build; unless the app sets it in code, the SDK's default "
    "applies (default not recorded)",
    SET_IN_CODE: "set in code: not visible in a built app",
    FOUND_IN_SOURCE: "set in code: a call was found in the source code (sdklens does not judge "
    "its value)",
    SERVER_SIDE: "a server-side setting: not visible in the app",
    UNRESOLVED: "set from a resource sdklens does not resolve",
    NOT_CHECKED: "not checked by sdklens",
}
# For a setting the vendor documents for children or COPPA.
_CHILD_TEXT: dict[str, str] = {
    AT_DOCUMENTED: "setting found, at the value the vendor documents for child-directed use",
    DIFFERS: "setting found; value differs from the value the vendor documents for "
    "child-directed use",
}
PURPOSE_TEXT: dict[str, str] = {
    CHILD_DIRECTED: "child-directed (the vendor's doc names children or COPPA)",
    "privacy": "data collection (the vendor's doc does not describe it for children)",
}


def setting_text(item: SettingResult) -> str:
    """The status of one setting in words, with its purpose and, when the registry records
    it, the SDK's default value."""
    status = setting_status(item)
    if status == NOT_FOUND and item.setting.default_value is not None:
        return (
            "not found in the build; unless the app sets it in code, the SDK's default "
            f"applies ({item.setting.default_value})"
        )
    if purpose_of(item.setting) == CHILD_DIRECTED and status in _CHILD_TEXT:
        return _CHILD_TEXT[status]
    return SETTING_TEXT[status]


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
POSSIBLE = "possible"  # weak evidence only (low): a string, a <queries> entry, an entitlement,
# or an iOS framework with a common-word name (Segment, Heap) the registry cannot confirm


def detection(level: Confidence) -> str:
    return POSSIBLE if level in (Confidence.LOW, Confidence.UNKNOWN) else FOUND


# --- iOS App Store builds -------------------------------------------------------------------


def store_build_text(encrypted: int, binaries: int) -> str:
    """What an App Store build means for the scan, said once at the top of a report (each
    encrypted binary is also listed under "Not read"). No closing full stop."""
    verb = "is" if encrypted == 1 else "are"
    return (
        f"App Store build: {encrypted} of {binaries} app binaries {verb} encrypted, so SDKs linked "
        "into them with no framework, resource bundle, Info.plist entry or privacy manifest of "
        "their own cannot be seen; scan your own unencrypted build for full results"
    )


# --- configuration clues (sdklens.core.confidence, CONFIG_KINDS) ------------------------------
# Every output says the app is *set up for* such an SDK, never that its code is in the app.

SET_UP_SHORT = "set up only"


def detection_label(level: Confidence, set_up_only: bool) -> str:
    """`found`, `possible`, or `possible, set up only` (for headings and table cells)."""
    return f"{detection(level)}, {SET_UP_SHORT}" if set_up_only else detection(level)


def set_up_text(name: str) -> str:
    """The plain sentence for an SDK known only from set-up clues."""
    return (
        f"The app is set up for {name} (its manifest, Info.plist or a privacy manifest names it: "
        "a setup key, declared component, URL scheme, app query or tracking domain); its code "
        "was not seen, so it may not be in the app"
    )


def ad_network_text(name: str, found: bool) -> str:
    """The plain sentence for an ad network whose SKAdNetwork ID the app lists."""
    text = (
        f"The app lists {name}'s SKAdNetwork ID (often added for ad mediation partners); "
        "the app is set up for its ad attribution"
    )
    if found:
        return text + f", and {name} is also among the SDKs found by other evidence"
    return text + "; its SDK may not be in the app"


CONFIDENCE_EXPLAINED: tuple[str, ...] = (
    "**Detection confidence** says how sure sdklens is that an SDK is in the app: high when "
    "strong evidence comes from two independent sources (for example the app's code and the "
    "project's lock file), medium from one source, low (shown as *possible*) when only weak "
    "hints were seen, such as a name in a string or a `<queries>` entry. *Set up only* "
    "means the app's manifest, Info.plist or a privacy manifest names the SDK (a setup key, a "
    "component whose class is not in the code, a URL scheme, app query or tracking domain) but "
    "its code was not seen: the app is set up for it, which "
    "does not show the SDK is in the app; such clues never raise the confidence of an SDK "
    "found by its code.",
    "**Fact confidence** says how strong the source of an ownership fact is: high for a "
    "regulator filing or a current LEI record, medium for the company's own site, low for "
    "news and other secondary sources. Low-confidence and news facts are shown as reported, "
    "not confirmed, and never set an owner-chain country status.",
)


_PURPOSE_SHORT = {CHILD_DIRECTED: "child-directed", "privacy": "data collection"}


def settings_table(settings: list[dict[str, object]]) -> list[str]:
    """A compact Markdown table of settings (JSON setting objects), with escaping."""
    rows = [
        "| Setting | Key | Purpose | Status | Value | More protective value (vendor docs) |",
        "|---|---|---|---|---|---|",
    ]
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
                    md(_PURPOSE_SHORT.get(str(s.get("purpose")), "-")),
                    md(status),
                    value,
                    code(s["documented_value"]),
                )
            )
            + " |"
        )
    return rows


DATA_LICENSE = "CC-BY-4.0"
"""The licence of the registry data (LICENSE-DATA)."""
DATA_CREDIT = "sdklens registry, https://github.com/msr2604/mobile-sdklens"
"""How to credit the registry data, as NOTICE asks."""
