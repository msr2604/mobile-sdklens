"""The evidence model: what was seen in an app, and what sdklens concluded from it."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class SignalKind(StrEnum):
    """What kind of thing was seen."""

    CLASS_PREFIX = "class_prefix"  # a Java/Kotlin package or class name in DEX code
    # an activity, service, receiver or provider whose class is in the app's code
    MANIFEST_COMPONENT = "manifest_component"
    # the same, but no code that was read defines a class of that name: a line left behind by a
    # removed SDK, code the scan could not see (a packed app, a feature module that was not
    # given), or an <activity-alias>, which is only a name
    DECLARED_COMPONENT = "declared_component"
    META_DATA = "meta_data"  # an Android manifest <meta-data> name
    NATIVE_LIB = "native_lib"  # a native library file (.so)
    VERSION_FILE = "version_file"  # a file that names a library and its version
    # a Maven artifact (`group:artifact`) named by a file the library ships: the Google Play SDK
    # Index file META-INF/<group path>/<artifact>/verification.properties
    MAVEN_ARTIFACT = "maven_artifact"
    FRAMEWORK_BUNDLE = "framework_bundle"  # an iOS framework or resource bundle
    OBJC_CLASS = "objc_class"  # an Objective-C class name in a Mach-O binary
    LINKED_LIBRARY = "linked_library"  # a library a Mach-O binary links (LC_LOAD_DYLIB)
    SWIFT_MODULE = "swift_module"  # a Swift module named in a binary's class or symbol names
    ENTITLEMENT = "entitlement"  # an entitlement in an iOS binary's code signature
    LOCKFILE = "lockfile"  # an entry in a dependency lock file or a resolved dependency tree
    # a dependency declared in a build or manifest file (build.gradle, a version catalog,
    # pubspec.yaml, package.json, config.xml), not resolved by a lock file
    DECLARED_DEPENDENCY = "declared_dependency"
    # a package of a cross-platform framework named exactly by a structured source in the app:
    # a node_modules path or a plugin list (npm), a `package:` URI or a plugin registrant (pub)
    NPM_PACKAGE = "npm_package"
    PUB_PACKAGE = "pub_package"
    MANIFEST_QUERY = "manifest_query"  # a package or intent the app asks to see (<queries>)
    STRING = "string"  # a plain string match anywhere
    # Configuration clues from an iOS app's own Info.plist. They show the app is set up for an
    # SDK, not that the SDK's code is in it (sdklens.core.confidence, CONFIG_KINDS). They stay
    # readable in App Store (FairPlay-encrypted) builds, which encrypt only the code.
    PLIST_KEY = "plist_key"  # a top-level key a vendor's setup guide adds (FacebookAppID)
    URL_SCHEME = "url_scheme"  # a CFBundleURLSchemes entry (fb1234567890)
    QUERY_SCHEME = "query_scheme"  # an LSApplicationQueriesSchemes entry (fbapi)
    # a domain in a privacy manifest's NSPrivacyTrackingDomains (app-measurement.example.com)
    TRACKING_DOMAIN = "tracking_domain"
    # an SKAdNetworkItems identifier: often listed for ad networks the app only reaches through
    # mediation, so never a finding (ScanResult.ad_networks)
    SKADNETWORK_ID = "skadnetwork_id"


class Confidence(StrEnum):
    """How sure a finding is."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class Signal:
    """One thing seen in an app: its kind, the value seen, and where it was found.

    `detail` carries extra facts about the value when there are any: the version a version
    file names, the value of a <meta-data> entry, or how many classes a package match covers.
    `version` is set when the signal itself states the SDK's version (an iOS framework's
    Info.plist); it is also part of `detail`, for people.
    """

    kind: SignalKind
    value: str
    location: str
    detail: str | None = None
    version: str | None = None


@dataclass(frozen=True, slots=True)
class Finding:
    """One SDK found in an app, with the evidence behind it. `sources` are the independent
    origins of the strong evidence (sdklens.core.confidence), which set `confidence`."""

    sdk_id: str
    version: str | None
    evidence: tuple[Signal, ...]
    confidence: Confidence
    sources: tuple[str, ...] = ()
