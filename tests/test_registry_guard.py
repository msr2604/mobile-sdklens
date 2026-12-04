"""Guards on the shipped registry as a whole: changes that would quietly change what a scan
says must show up here as a failing test and a visible change to a file under review.

- `golden/origin_status.json` pins every SDK's origin status, the country lists and the US
  list links. A registry edit that flips a status fails until the file is updated in the same
  change, so a reviewer sees the flip.
- No detection signal may be so broad that an app holding only common open-source libraries
  gets a finding.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from helpers import apk, dex, manifest_tree
from ios_helpers import framework_info, info, macho, plist, write_ipa
from report_helpers import context, registry, scan_result
from sdklens.cli import main
from sdklens.core.namespaces import is_under, namespaces
from sdklens.reports.origin import build_data

GOLDEN = Path(__file__).parent / "golden" / "origin_status.json"
UPDATE = "SDKLENS_UPDATE_GOLDEN"  # set to 1 to rewrite the golden file after a reviewed change


def _current() -> dict[str, Any]:
    reg = registry()
    data = build_data(scan_result([s.id for s in reg.sdks]), context())
    links = [(link.entry, entity) for link in reg.party_list_links for entity in link.entity_ids]
    return {
        "country_lists": {c.id: sorted(c.countries) for c in reg.country_lists},
        "us_list_links": sorted(f"{entry} -> {entity}" for entry, entity in links),
        "status": {s["sdk_id"]: s["status"] for s in data["sdks"]},
    }


def test_origin_statuses_lists_and_links_match_the_golden_file() -> None:
    current = _current()
    if os.environ.get(UPDATE):
        GOLDEN.parent.mkdir(exist_ok=True)
        GOLDEN.write_text(json.dumps(current, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    golden = json.loads(GOLDEN.read_text("utf-8"))
    changed = {
        sdk: (golden["status"].get(sdk), status)
        for sdk, status in current["status"].items()
        if golden["status"].get(sdk) != status
    }
    removed = sorted(set(golden["status"]) - set(current["status"]))
    hint = f"if every change is intended and sourced, run the tests once with {UPDATE}=1"
    assert not changed and not removed, f"status changes {changed}, removed {removed}; {hint}"
    assert current["country_lists"] == golden["country_lists"], hint
    assert current["us_list_links"] == golden["us_list_links"], hint


def test_no_android_package_signal_covers_a_shared_or_platform_namespace() -> None:
    """`com.google.firebase` or `androidx` as an SDK's package would match unrelated code."""
    names = namespaces()
    broad = names.platform | names.shared
    for sdk in registry().sdks:
        for package in sdk.signals.android_packages:
            assert not any(is_under(b, package) for b in broad), (sdk.id, package)
            assert not any(is_under(package, p) for p in names.platform), (sdk.id, package)


# Classes of widely used open-source libraries and platform code that are not SDKs of any
# registry vendor. None may be claimed by a registry signal.
BENIGN_CLASSES = [
    "okhttp3.OkHttpClient",
    "okhttp3.internal.connection.RealCall",
    "okio.Buffer",
    "retrofit2.Retrofit",
    "com.google.gson.Gson",
    "com.google.common.collect.ImmutableList",
    "com.google.protobuf.GeneratedMessageLite",
    "com.google.android.material.button.MaterialButton",
    "com.google.android.gms.common.GoogleApiAvailability",
    "com.google.android.gms.tasks.Task",
    "com.google.firebase.FirebaseApp",
    "com.google.firebase.components.ComponentRegistrar",
    "com.squareup.moshi.Moshi",
    "com.squareup.picasso.Picasso",
    "com.bumptech.glide.Glide",
    "com.airbnb.lottie.LottieAnimationView",
    "com.fasterxml.jackson.databind.ObjectMapper",
    "com.jakewharton.rxbinding4.view.RxView",
    "coil.ImageLoader",
    "dagger.hilt.android.internal.managers.ActivityComponentManager",
    "dagger.internal.DoubleCheck",
    "io.reactivex.rxjava3.core.Observable",
    "io.ktor.client.HttpClient",
    "javax.inject.Inject",
    "kotlin.jvm.internal.Intrinsics",
    "kotlinx.coroutines.CoroutineScope",
    "kotlinx.serialization.json.Json",
    "androidx.appcompat.app.AppCompatActivity",
    "androidx.room.RoomDatabase",
    "androidx.work.WorkManager",
    "androidx.startup.InitializationProvider",
    "androidx.media3.exoplayer.ExoPlayer",
    "org.apache.commons.io.IOUtils",
    "org.greenrobot.eventbus.EventBus",
    "org.slf4j.Logger",
    "timber.log.Timber",
    "com.example.app.MainActivity",
]
BENIGN_COMPONENTS = [
    ("provider", "androidx.startup.InitializationProvider"),
    ("provider", "androidx.core.content.FileProvider"),
    ("service", "androidx.work.impl.background.systemjob.SystemJobService"),
    ("receiver", "androidx.profileinstaller.ProfileInstallReceiver"),
    ("activity", "com.google.android.gms.common.api.GoogleApiActivity"),
]
BENIGN_IOS_FRAMEWORKS = {  # framework name: (bundle id, an Objective-C or Swift class in it)
    "Alamofire": ("org.alamofire.Alamofire", "_TtC9Alamofire7Session"),
    "AFNetworking": ("com.alamofire.AFNetworking", "AFHTTPSessionManager"),
    "SDWebImage": ("org.cocoapods.SDWebImage", "SDWebImageManager"),
    "Kingfisher": ("com.onevcat.Kingfisher", "_TtC10Kingfisher17KingfisherManager"),
    "SnapKit": ("io.snapkit.SnapKit", "_TtC7SnapKit10Constraint"),
    "RxSwift": ("io.rx.RxSwift", "_TtC7RxSwift10Observable"),
    "Lottie": ("com.airbnb.Lottie", "_TtC6Lottie19LottieAnimationView"),
    "Realm": ("io.Realm.Realm", "RLMRealm"),
    "FMDB": ("org.cocoapods.FMDB", "FMDatabase"),
    "MBProgressHUD": ("org.cocoapods.MBProgressHUD", "MBProgressHUD"),
    "Masonry": ("org.cocoapods.Masonry", "MASConstraint"),
    "SwiftyJSON": ("com.swiftyjson.SwiftyJSON", "_TtC10SwiftyJSON4JSON"),
}


def _findings(capsys: pytest.CaptureFixture[str], app: Path) -> list[str]:
    assert main(["scan", str(app), "--format", "json"]) == 0
    doc = json.loads(capsys.readouterr().out)
    return [f["sdk_id"] for f in doc["findings"]]


def test_android_app_with_only_common_libraries_has_no_findings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    app = apk(
        tmp_path / "plain.apk",
        manifest_tree(components=BENIGN_COMPONENTS, permissions=["android.permission.INTERNET"]),
        {
            "classes.dex": dex(BENIGN_CLASSES),
            "lib/arm64-v8a/libc++_shared.so": b"\x7fELF",
            "lib/arm64-v8a/libsqlite3x.so": b"\x7fELF",
            "META-INF/androidx.core_core.version": b"1.13.0\n",
            "okhttp3/internal/publicsuffix/publicsuffixes.gz": b"",
        },
    )
    assert _findings(capsys, app) == []


def test_ios_app_with_only_common_libraries_has_no_findings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    files = {
        "Info.plist": plist(info()),
        "Example": macho(
            classnames=["AppDelegate", "SceneDelegate", "NSURLSessionHelper", "UIViewExtras"],
            dylibs=[f"@rpath/{n}.framework/{n}" for n in BENIGN_IOS_FRAMEWORKS],
        ),
    }
    for name, (bundle_id, classname) in BENIGN_IOS_FRAMEWORKS.items():
        files[f"Frameworks/{name}.framework/Info.plist"] = framework_info(bundle_id, "1.0.0", name)
        files[f"Frameworks/{name}.framework/{name}"] = macho(classnames=[classname])
    assert _findings(capsys, write_ipa(tmp_path / "plain.ipa", files)) == []
