"""The registry, indexed for matching a finished app: Android package prefixes, manifest names,
native libraries and version files; iOS framework, bundle and Objective-C class-prefix names.

Built once per scan for the app's platform. When two SDKs list the same value, the first SDK
id in alphabetical order wins, every run.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

from sdklens.core.android import maven_version_files
from sdklens.core.namespaces import prefixes
from sdklens.core.packages import PackageIndex, package_index
from sdklens.registry.schema import Platform, Registry, scheme_problem, scheme_regex


@dataclass
class SignalIndex:
    platform: str
    prefixes: dict[str, str] = field(default_factory=dict)  # package prefix -> sdk id
    manifest: dict[str, str] = field(default_factory=dict)  # component / meta-data name -> id
    setting_keys: dict[str, str] = field(default_factory=dict)  # meta-data setting key -> id
    native_libs: dict[str, str] = field(default_factory=dict)
    version_files: dict[str, str] = field(default_factory=dict)
    explicit_version_files: set[str] = field(default_factory=set)
    packages: PackageIndex = field(default_factory=PackageIndex)  # Maven artifacts -> id
    ios_frameworks: dict[str, str] = field(default_factory=dict)  # framework / module -> id
    ios_bundles: dict[str, str] = field(default_factory=dict)  # resource bundle name -> id
    # ObjC class prefix -> id, grouped by prefix length (longest first), so a class name is
    # looked up once per length instead of compared with every prefix.
    objc_by_length: dict[int, dict[str, str]] = field(default_factory=dict)
    # Info.plist configuration clues (sdklens.core.confidence, CONFIG_KINDS)
    skadnetwork_ids: dict[str, str] = field(default_factory=dict)  # lower-case id -> sdk id
    plist_keys: dict[str, str] = field(default_factory=dict)  # Info.plist key -> sdk id
    url_schemes: list[tuple[re.Pattern[str], str]] = field(default_factory=list)
    query_schemes: list[tuple[re.Pattern[str], str]] = field(default_factory=list)
    tracking_domains: dict[str, str] = field(default_factory=dict)  # domain -> sdk id

    def tracking_domain_owner(self, domain: str) -> str | None:
        """The SDK whose tracking domain is `domain` or a domain it is under (the longest
        listed one wins): a.b.vendor.com is under vendor.com, never vendor.com.evil.net."""
        labels = domain.split(".")
        for i in range(len(labels) - 1):
            sdk_id = self.tracking_domains.get(".".join(labels[i:]))
            if sdk_id is not None:
                return sdk_id
        return None

    def scheme_owner(self, scheme: str, query: bool) -> str | None:
        """The SDK whose URL scheme (or, with `query`, LSApplicationQueriesSchemes) pattern
        matches `scheme`, compared case-folded; the first SDK id in order wins."""
        folded = scheme.strip().casefold()
        for regex, sdk_id in self.query_schemes if query else self.url_schemes:
            if regex.match(folded):
                return sdk_id
        return None

    def by_prefix(self, name: str) -> tuple[str, str] | None:
        """The most specific registry package prefix that `name` is under, and its SDK id."""
        for candidate in prefixes(name):
            sdk_id = self.prefixes.get(candidate)
            if sdk_id is not None:
                return candidate, sdk_id
        return None


def valid(pattern: str) -> bool:
    return scheme_problem(pattern) is None


def build_index(registry: Registry, platform: str) -> SignalIndex:
    index = SignalIndex(platform)
    ordered = sorted(registry.sdks, key=lambda s: s.id)
    if platform == Platform.IOS:
        objc: dict[int, dict[str, str]] = defaultdict(dict)
        for sdk in ordered:
            for name in sdk.signals.ios_frameworks:
                index.ios_frameworks.setdefault(name, sdk.id)
            for name in sdk.signals.ios_bundles:
                index.ios_bundles.setdefault(name, sdk.id)
            for prefix in sdk.signals.ios_objc_prefixes:
                objc[len(prefix)].setdefault(prefix, sdk.id)
            for value in sdk.signals.skadnetwork_ids:
                index.skadnetwork_ids.setdefault(value.casefold(), sdk.id)
            for key in sdk.signals.ios_plist_keys:
                index.plist_keys.setdefault(key, sdk.id)
            for domain in sdk.signals.ios_tracking_domains:
                index.tracking_domains.setdefault(domain, sdk.id)
            # a pattern the validator would reject is left out, never compiled as given
            index.url_schemes += [
                (scheme_regex(p), sdk.id) for p in sdk.signals.ios_url_schemes if valid(p)
            ]
            index.query_schemes += [
                (scheme_regex(p), sdk.id) for p in sdk.signals.ios_query_schemes if valid(p)
            ]
        index.objc_by_length = {n: objc[n] for n in sorted(objc, reverse=True)}
        return index
    if platform != Platform.ANDROID:
        return index
    packages = package_index(registry)
    index.packages = packages
    for sdk in ordered:
        signals = sdk.signals
        for prefix in signals.android_packages:
            index.prefixes.setdefault(prefix, sdk.id)
        for name in signals.android_manifest:
            index.manifest.setdefault(name, sdk.id)
        for setting in sdk.settings:
            if setting.platform == platform and setting.where.startswith("manifest meta-data"):
                index.setting_keys.setdefault(setting.key, sdk.id)
        for lib in signals.android_native_libs:
            index.native_libs.setdefault(lib, sdk.id)
        for name in signals.android_version_files:
            index.version_files.setdefault(name, sdk.id)
            index.explicit_version_files.add(name)
        for name in maven_version_files(packages.names(sdk.id)):
            index.version_files.setdefault(name, sdk.id)
    return index
