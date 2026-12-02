"""SDK settings read from the finished app: the registry says where a setting lives (a
manifest <meta-data> key, an Info.plist key, or code) and which value is safer for children's
data; this compares that with what the app holds."""

from __future__ import annotations

from collections.abc import Sequence

from sdklens.core.app import REFERENCE, MetaData
from sdklens.core.result import SdkFinding, SettingResult, SettingStatus
from sdklens.registry.schema import Setting


def settings(
    found: Sequence[SdkFinding], meta_data: Sequence[MetaData], platform: str
) -> tuple[SettingResult, ...]:
    by_name: dict[str, MetaData] = {}
    for entry in meta_data:
        by_name.setdefault(entry.name, entry)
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
