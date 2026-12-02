"""core.packages: one parse of lockfile_names and one index, used by the source comparison,
the framework analyzers and the Android version files alike (PE-08)."""

from __future__ import annotations

import pytest

from sdklens.core import (
    AppIdentity,
    AppSignals,
    FrameworkPackage,
    FrameworkSignals,
    InputKind,
    PackageIndex,
    PackageName,
    Signal,
    SignalKind,
    match,
    parse_package_name,
)
from sdklens.core.compare import match_source
from sdklens.core.framework import framework_results
from sdklens.core.source import Dependency, Ecosystem, Scope, SourceSignals
from sdklens.registry.schema import Platform, Registry, Sdk, Signals


def _sdk(sdk_id: str, *names: str) -> Sdk:
    return Sdk(
        id=sdk_id,
        name=sdk_id,
        category="analytics",
        platforms=(Platform.ANDROID, Platform.IOS),
        signals=Signals(lockfile_names=names),
        settings=(),
        facts=(),
        owner_unknown=True,
    )


REGISTRY = Registry(
    sdks=(
        _sdk("a", "maven:com.a:core", "maven:com.a.extra:*", "npm:@a/rn", "pub:a_flutter"),
        _sdk("b", "pod:BKit", "spm:b-swift", "maven:com.b"),  # maven without an artifact
        _sdk("c", "maven:com.a:core"),  # the same name as a: the first id wins
    ),
    countries=(),
    country_lists=(),
)


@pytest.mark.parametrize(
    ("entry", "parsed"),
    [
        ("maven:g:a", PackageName("maven", "g:a", "g", "a")),
        ("maven:g:*", PackageName("maven", "g:*", "g", None)),
        ("maven:g", None),  # no artifact: nothing could ever match it
        ("maven:g:a:b", None),
        ("pod:Firebase", PackageName("pod", "Firebase")),
        ("cargo:x", None),
        ("npm:", None),
    ],
)
def test_parse(entry: str, parsed: PackageName | None) -> None:
    assert parse_package_name(entry) == parsed


@pytest.mark.parametrize(
    ("ecosystem", "name", "owner"),
    [
        ("maven", "com.a:core", "a"),
        ("maven", "com.a.extra:anything", "a"),  # group:*
        ("maven", "com.a:other", None),
        ("maven", "com.b:x", None),
        ("pod", "BKit/Subspec", "b"),
        ("pod", "bkit", "b"),  # pods without regard to case
        ("spm", "B-Swift", "b"),
        ("carthage", "vendor/b-swift.git", "b"),
        ("npm", "@a/rn", "a"),
        ("npm", "@A/rn", None),  # npm names are exact
        ("pub", "a_flutter", "a"),
    ],
)
def test_owner_rules(ecosystem: str, name: str, owner: str | None) -> None:
    assert PackageIndex.build(REGISTRY.sdks).owner(ecosystem, name) == owner


def test_source_and_framework_paths_match_alike() -> None:
    """The same npm name matches the same SDK from a lock file and from an app's bundle."""
    signals = SourceSignals(
        root="p",
        dependencies=(
            Dependency(Ecosystem.NPM, "@a/rn", "1", "package.json:2", "x", Scope.RUNTIME),
        ),
    )
    assert [s.sdk_id for s in match_source(signals, REGISTRY).sdks] == ["a"]
    package = FrameworkPackage(
        "npm", "@a/rn", (Signal(SignalKind.NPM_PACKAGE, "@a/rn", "index.bundle"),)
    )
    framework = FrameworkSignals("react_native", "React Native", packages=(package,))
    (result,) = framework_results((framework,), REGISTRY, ())
    assert result.links[0].sdk_id == "a"
    app = AppSignals(AppIdentity("android", "x", None, None, InputKind.APK, ("a.apk",)))
    assert [f.sdk_id for f in match(app, REGISTRY, (framework,)).findings] == ["a"]
