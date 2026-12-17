"""The scan result: what the matcher (and the source comparison) hand to every output and
report."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from sdklens.core.app import AppIdentity, Permission, PrivacyManifest
from sdklens.core.confidence import set_up_only
from sdklens.core.data_reach import APP_LEVEL_NOTE, DataReach
from sdklens.core.evidence import Confidence, Finding, Signal
from sdklens.core.framework import FrameworkResult
from sdklens.core.namespaces import root_of
from sdklens.core.run import RunInfo
from sdklens.core.source import Comparison, SourceResult
from sdklens.registry.schema import Sdk, Setting

LIMITS = (
    "sdklens reads the finished app without running it. It shows which SDKs are present and "
    "what the app can reach, not what runs or what data is sent. Code renamed by a shrinker "
    "(R8 or ProGuard), loaded at run time, or inside parts listed as unreadable can be missed. "
    "SDKs that are not in the registry are not reported, so finding none is not a finding that "
    "the app has no third-party code. Owner facts come from the registry, each with its source "
    "and date. This is evidence for review, not legal advice."
)

# AppIdentity.platform of a source-only scan whose dependency files are not for Android or
# iOS in particular (a JavaScript or Dart project without native dependency files read).
PLATFORM_UNKNOWN = "unknown"


class SettingStatus(StrEnum):
    SAFE = "safe"  # set, to the value that is safer for children's data
    NOT_SAFE = "not_safe"  # set, to another value
    NOT_SET = "not_set"  # not in the manifest, so the SDK's default applies
    UNRESOLVED = "unresolved"  # set from a resource that sdklens does not resolve
    NOT_VISIBLE = "not_visible"  # made in code, which a manifest check cannot see
    NOT_CHECKED = "not_checked"  # a kind of setting sdklens does not check yet
    IN_SOURCE = "in_source"  # made in code, and the call was found in the source (--source)


@dataclass(frozen=True, slots=True)
class SdkFinding:
    """One registry SDK found in the app: the finding and the registry record behind it."""

    finding: Finding
    sdk: Sdk  # name, category, owner facts... for the reports
    version_source: str | None  # the file the version was read from

    @property
    def sdk_id(self) -> str:
        return self.finding.sdk_id

    @property
    def version(self) -> str | None:
        return self.finding.version

    @property
    def confidence(self) -> Confidence:
        return self.finding.confidence

    @property
    def evidence(self) -> tuple[Signal, ...]:
        return self.finding.evidence

    @property
    def sources(self) -> tuple[str, ...]:
        return self.finding.sources

    @property
    def set_up_only(self) -> bool:
        """Only set-up clues (Info.plist, or Android manifest lines with no code behind them):
        the app is set up for the SDK; its code was not seen."""
        return set_up_only(self.finding.evidence)


MAKER_HINT_MIN_NAME = 4  # letters in the company part of the root (com.<name>)


def maker_hint(app: AppIdentity, sdk: Sdk) -> str | None:
    """The name an app's id and an SDK's own packages both start with (com.example), else None.
    The app and the SDK may then come from the same company, so the SDK may be the maker's own
    code and not a third party's. A hint from names only: who made the app is not looked up."""
    if not app.app_id or "." not in app.app_id:
        return None
    root = root_of(app.app_id)
    if len(root.rsplit(".", 1)[-1]) < MAKER_HINT_MIN_NAME:
        return None  # com.my, com.qq, com.ss: too short to tell a company from a word
    names = (*sdk.signals.android_packages, *(b.rstrip(".") for b in sdk.signals.ios_bundle_ids))
    return root if any(root_of(name) == root for name in names) else None


@dataclass(frozen=True, slots=True)
class AdNetworkClue:
    """A registry ad network whose own SKAdNetwork identifier the app's Info.plist lists.

    Apps often list dozens of these, for every network a mediation partner may buy ads from,
    so this says only that the app is set up for the network's ad attribution, not that its SDK
    is in the app. `found` is true when the SDK is also a finding by evidence other than
    Info.plist clues (its code or bundles)."""

    sdk: Sdk
    evidence: tuple[Signal, ...]  # SKADNETWORK_ID signals
    found: bool

    @property
    def sdk_id(self) -> str:
        return self.sdk.id


@dataclass(frozen=True, slots=True)
class SettingResult:
    sdk_id: str
    setting: Setting
    status: SettingStatus
    value: str | None  # the value found, if any
    location: str | None  # where it was found, if anywhere


@dataclass(frozen=True, slots=True)
class PackageRoot:
    """Third-party code the registry does not know: worth a look when growing the registry."""

    root: str
    classes: int
    packages: int
    locations: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AgeSignalCheck:
    """Whether the app uses a platform age-signal API: a registry SDK ("sdk", for example
    Google Play Age Signals) or an operating-system API ("platform_api", for example Apple's
    Declared Age Range). `below_min_confidence` is true when the SDK was found, but only below
    the --min-confidence shown, so `found` is false in that output."""

    sdk_id: str  # the registry id, or the PlatformAgeApi id
    name: str
    found: bool
    kind: str = "sdk"
    evidence: tuple[Signal, ...] = ()
    below_min_confidence: bool = False


@dataclass(frozen=True, slots=True)
class DeclaredPrivacy:
    """A privacy manifest and who it speaks for: APP for the app's own bundles, an SDK id when
    the manifest lives inside that SDK's bundle (the SDK's own declaration), or BUNDLE_PREFIX
    and the bundle path for a third-party bundle the registry does not know."""

    manifest: PrivacyManifest
    attributed_to: str


@dataclass(frozen=True, slots=True)
class ScanResult:
    identity: AppIdentity
    findings: tuple[SdkFinding, ...]
    unmatched_roots: tuple[PackageRoot, ...]
    unmatched_version_files: tuple[Signal, ...]
    unmatched_native_libs: tuple[Signal, ...]
    permissions: tuple[Permission, ...]
    data_reach: tuple[DataReach, ...]
    settings: tuple[SettingResult, ...]
    age_signals: tuple[AgeSignalCheck, ...]
    queries: tuple[Signal, ...]
    unreadable: tuple[str, ...]
    notes: tuple[str, ...]
    stats: tuple[tuple[str, int], ...]
    registry_size: int
    data_reach_note: str = APP_LEVEL_NOTE
    limits: str = LIMITS
    own_namespaces: tuple[str, ...] = field(default=())
    privacy_manifests: tuple[DeclaredPrivacy, ...] = ()
    entitlements: tuple[Signal, ...] = ()
    # iOS: framework and resource bundles and Swift modules not in the registry.
    unmatched_bundles: tuple[Signal, ...] = ()
    # The project's source (--source): its dependencies and the SDKs they name; and, when a
    # finished app was scanned too, the two compared. See sdklens.core.compare.
    source: SourceResult | None = None
    comparison: Comparison | None = None
    # Cross-platform frameworks (React Native, Flutter...) and their npm or pub packages,
    # each linked to the registry SDK it names. See sdklens.core.framework.
    frameworks: tuple[FrameworkResult, ...] = ()
    # iOS: registry ad networks whose SKAdNetwork identifier the Info.plist lists. Not
    # findings (see AdNetworkClue).
    ad_networks: tuple[AdNetworkClue, ...] = ()
    # How the scan was made (tool, registry, config, inputs, time); filled by the command
    # line. See sdklens.core.run.
    run: RunInfo | None = None
