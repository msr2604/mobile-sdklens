from __future__ import annotations

from sdklens.core import ownership
from sdklens.registry import load


def test_disagreeing_sources_are_flagged_and_both_kept() -> None:
    owned = ownership(load().sdk("pushwoosh"))
    assert owned.sources_disagree
    assert owned.disputed == {"inc_us_vendor", "hq_ru_reuters", "hq_ru_krebs"}
    assert owned.countries == ("US", "RU")
    assert owned.owners == ("Pushwoosh Inc.", "Pushwoosh, Inc. and its group of companies")


def test_history_is_kept_but_not_counted_as_current() -> None:
    registry = load()
    yandex = ownership(registry.sdk("yandex_mobile_ads"))
    assert not any("Nebius" in p for p in yandex.ultimate_parents)
    assert any("Nebius" in f.value for f in yandex.facts)
    meta = ownership(registry.sdk("facebook_sdk"))
    assert "Facebook Inc" not in meta.owners
    assert not meta.sources_disagree


def test_region_dependent_owners_are_all_listed() -> None:
    huawei = ownership(load().sdk("huawei_hms_core"))
    assert huawei.owners == (
        "Huawei Software Technologies Co., Ltd.",
        "Aspiegel SE",
        "Huawei Services (Hong Kong) Co., Limited",
        "Shenzhen Huawei Siray Technologies Co., Ltd.",
    )
    assert huawei.countries == ("CN", "IE", "HK", "RU")
    assert huawei.sources_disagree
