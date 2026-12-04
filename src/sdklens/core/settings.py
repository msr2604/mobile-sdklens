"""SDK settings read from the finished app: the registry says where a setting lives (a
manifest <meta-data> key, an Info.plist key, or code) and the more protective value the
vendor's doc gives; this compares that with what the app holds.

What the setting is for (`purpose_of`): only a setting the vendor documents for children or
COPPA is called child-directed in any output. Most settings in the registry are general
data-collection switches (turn off analytics, do not collect the advertising ID); their value
is "the more protective value per the vendor's docs", never a child-directed one. The
registry can say so with `purpose`; without it, a setting is child-directed only when its
name, key or doc URL names children, COPPA, an age restriction or under-age users.

How a manifest setting is read follows Android. An SDK gets the app's settings from
ApplicationInfo.metaData, which holds the <meta-data> entries directly under <application>
(entries inside an activity or service belong to that component), so the platform module
passes only those, in the order Android reads them (the base APK, then split APKs by split
name). Android stores them in one Bundle by name, so when a key is there twice the last
entry counts. The Bundle keeps each value's type, and SDKs ask for a boolean: a
boolean setting is at the documented value only when the manifest value is that boolean, not
the text "TRUE" or the number 1. The platform module sees the types, so it hands over a
boolean as "true" or "false" and text that only reads like one in another form
(platforms/android/manifest.py, meta_data_text), which never equals a documented value."""

from __future__ import annotations

import re
from collections.abc import Sequence

from sdklens.core.app import REFERENCE, MetaData
from sdklens.core.result import SdkFinding, SettingResult, SettingStatus
from sdklens.registry.schema import Setting

CHILD_DIRECTED = "child_directed"
PRIVACY = "privacy"

_CHILD_WORDS = re.compile(
    r"(?i)child|coppa|kids?\b|kids?[_ -]?(apps?|compliance)|under[ _-]?13|under[ _-]?age|"
    r"age[ _-]?restricted|families"
)


def purpose_of(setting: Setting) -> str:
    """CHILD_DIRECTED or PRIVACY: the registry's `purpose`, else inferred from the setting's
    own name, key and doc URL."""
    if setting.purpose in (CHILD_DIRECTED, PRIVACY):
        return setting.purpose
    text = " ".join((setting.name, setting.key, setting.doc_url))
    return CHILD_DIRECTED if _CHILD_WORDS.search(text) else PRIVACY


def settings(
    found: Sequence[SdkFinding], meta_data: Sequence[MetaData], platform: str
) -> tuple[SettingResult, ...]:
    by_name = {entry.name: entry for entry in meta_data}  # the last entry of a name counts
    results: list[SettingResult] = []
    for item in found:
        for setting in item.sdk.settings:
            if setting.platform != platform:
                continue
            results.append(setting_result(item.sdk_id, setting, by_name))
    return tuple(results)


def setting_result(sdk_id: str, setting: Setting, by_name: dict[str, MetaData]) -> SettingResult:
    where = setting.where
    if where.startswith("code"):
        return SettingResult(sdk_id, setting, SettingStatus.NOT_VISIBLE, None, None)
    if not where.startswith(("manifest meta-data", "Info.plist")):
        return SettingResult(sdk_id, setting, SettingStatus.NOT_CHECKED, None, None)
    entry = by_name.get(setting.key)
    if entry is None:
        return SettingResult(sdk_id, setting, SettingStatus.NOT_SET, None, None)
    if entry.value is None or entry.value == REFERENCE:
        status = SettingStatus.UNRESOLVED
    elif entry.value.strip().lower() == setting.safe_value.strip().lower():
        status = SettingStatus.SAFE
    else:
        status = SettingStatus.NOT_SAFE
    return SettingResult(sdk_id, setting, status, entry.value, entry.location)
