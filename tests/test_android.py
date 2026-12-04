from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from helpers import El, aab, apk, dex, manifest_tree
from sdklens.core import (
    REFERENCE,
    InputKind,
    MetaData,
    Signal,
    SignalKind,
    UnreadableInputError,
    UnsupportedInputError,
)
from sdklens.platforms.android import AndroidExtractor
from sdklens.platforms.android.extract import FLUTTER_NOTE, REACT_NATIVE_NOTE, sdk_index_artifact

EXTRACT = AndroidExtractor()


def kinds(signals: tuple[Signal, ...], kind: SignalKind) -> list[str]:
    return [s.value for s in signals if s.kind is kind]


def test_apk_signals(tmp_path: Path) -> None:
    tree = manifest_tree(
        components=[
            ("service", "com.vendor.sdk.PushService"),
            ("receiver", ".Boot"),
            ("provider", "Init"),
        ],
        app_meta={"com.vendor.sdk.ApiKey": "abc", "auto_log": False, "level": 3, "res": "@x"},
        permissions=["android.permission.CAMERA", "com.google.android.gms.permission.AD_ID"],
        queries=["com.vendor.app"],
        app_class="com.example.app.App",
    )
    path = apk(
        tmp_path / "app.apk",
        tree,
        {
            "classes.dex": dex(["com.vendor.sdk.Push", "com.example.app.Main", "a.b"]),
            "classes2.dex": dex(["com.vendor.sdk.Push2", "com.vendor.sdk.net.Http"]),
            "lib/arm64-v8a/libvendor.so": b"\x7fELF",
            "lib/x86_64/libvendor.so": b"\x7fELF",
            "META-INF/com.vendor_sdk.version": b"4.5.6\n",
            "META-INF/sub/ignored.version": b"1",
            "vendor-sdk.properties": b"version=7.8.9\nclient=vendor-sdk\n",
            "META-INF/com/vendor/ads-mediation/vendor-sdk/verification.properties": (
                b"#This is the verification token for the com.vendor.ads-mediation:vendor-sdk "
                b"SDK.\ntoken=ABC\n"
            ),
            "res/raw/other.properties": b"version=1",
            "assets/index.android.bundle": b"//js",
        },
    )
    app = EXTRACT.extract([path], InputKind.APK)

    ident = app.identity
    assert (ident.app_id, ident.version_name, ident.version_code) == (
        "com.example.app",
        "1.2.3",
        "42",
    )
    assert ident.files == ("app.apk",) and not ident.partial
    assert {(p.name, p.classes, p.locations) for p in app.packages} == {
        ("com.vendor.sdk", 2, ("classes.dex", "classes2.dex")),
        ("com.vendor.sdk.net", 1, ("classes2.dex",)),
        ("com.example.app", 1, ("classes.dex",)),
        ("a", 1, ("classes.dex",)),
    }
    components = kinds(app.signals, SignalKind.MANIFEST_COMPONENT)
    assert set(components) == {
        "com.example.app.MainActivity",
        "com.vendor.sdk.PushService",
        "com.example.app.Boot",
        "com.example.app.Init",
    }
    assert MetaData("com.vendor.sdk.ApiKey", "abc", "AndroidManifest.xml <application>") in (
        app.meta_data
    )
    values = {m.name: m.value for m in app.meta_data}
    assert values == {
        "com.vendor.sdk.ApiKey": "abc",
        "auto_log": "false",
        "level": "3",
        "res": REFERENCE,
    }
    assert kinds(app.signals, SignalKind.META_DATA) == list(values)
    assert kinds(app.signals, SignalKind.MANIFEST_QUERY) == ["com.vendor.app"]
    libs = [s for s in app.signals if s.kind is SignalKind.NATIVE_LIB]
    assert [(s.value, s.detail) for s in libs] == [("libvendor.so", "ABIs: arm64-v8a, x86_64")]
    versions = {s.value: s.detail for s in app.signals if s.kind is SignalKind.VERSION_FILE}
    assert versions == {
        "META-INF/com.vendor_sdk.version": "4.5.6",
        "vendor-sdk.properties": "7.8.9",
    }
    index_files = [s for s in app.signals if s.kind is SignalKind.MAVEN_ARTIFACT]
    assert [(s.value, s.location, s.detail) for s in index_files] == [
        (
            "com.vendor.ads-mediation:vendor-sdk",
            "META-INF/com/vendor/ads-mediation/vendor-sdk/verification.properties",
            "Google Play SDK Index file",
        )
    ]
    assert [p.name for p in app.permissions] == [
        "android.permission.CAMERA",
        "com.google.android.gms.permission.AD_ID",
    ]
    assert app.own_namespaces == ("com.example",)
    assert REACT_NATIVE_NOTE in app.notes
    assert any("1 of 5 classes" in n for n in app.notes)  # the renamed package "a"
    assert dict(app.stats)["dex_files"] == 2
    assert app.unreadable == ()


def test_bad_dex_is_reported_not_fatal(tmp_path: Path) -> None:
    path = apk(
        tmp_path / "app.apk",
        manifest_tree(),
        {"classes.dex": b"dex\n035\0" + b"\0" * 10, "classes2.dex": dex(["com.ok.A"])},
    )
    app = EXTRACT.extract([path], InputKind.APK)
    assert [p.name for p in app.packages] == ["com.ok"]
    assert len(app.unreadable) == 1 and app.unreadable[0].startswith("classes.dex: ")


def test_apk_without_code_says_so(tmp_path: Path) -> None:
    app = EXTRACT.extract([apk(tmp_path / "app.apk", manifest_tree())], InputKind.APK)
    assert app.unreadable == ("No DEX code found, so no class names could be read.",)


def test_oversized_dex_is_skipped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sdklens.platforms.android.extract.MAX_DEX", 100)
    path = apk(tmp_path / "app.apk", manifest_tree(), {"classes.dex": dex(["com.a.B"] * 20)})
    app = EXTRACT.extract([path], InputKind.APK)
    assert app.packages == ()
    assert "larger than" in app.unreadable[0]


def test_package_names_are_capped_across_dex_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sdklens.platforms.android import extract

    monkeypatch.setattr(extract, "MAX_PACKAGE_CHARS", 30)
    files = {
        "classes.dex": dex(["com.example.app.Main"]),  # 15 characters
        "classes2.dex": dex(["com.vendor.sdk.Push"]),  # 14 more: 29
        "classes3.dex": dex(["com.other.Thing"]),  # over the cap: not read
    }
    path = apk(tmp_path / "app.apk", manifest_tree(), files)
    app = EXTRACT.extract([path], InputKind.APK)
    assert [p.name for p in app.packages] == ["com.example.app", "com.vendor.sdk"]
    assert app.unreadable == (
        "classes3.dex: the app's package names add up to more than 0 MiB; not read",
    )
    assert dict(app.stats)["dex_files"] == 2


def test_base_and_split_apks(tmp_path: Path) -> None:
    base = apk(
        tmp_path / "base.apk",
        manifest_tree(permissions=["android.permission.RECORD_AUDIO"]),
        {"classes.dex": dex(["com.vendor.A"])},
    )
    split = apk(
        tmp_path / "split.apk",
        manifest_tree(split="config.arm64_v8a", permissions=["android.permission.CAMERA"]),
        {"lib/arm64-v8a/libflutter.so": b"\x7fELF"},
    )
    app = EXTRACT.extract([base, split], InputKind.APK_SET)
    assert app.identity.files == ("base.apk", "split.apk")
    assert not app.identity.partial
    # The package manager ignores <uses-permission> in split APKs.
    assert [p.name for p in app.permissions] == ["android.permission.RECORD_AUDIO"]
    lib = next(s for s in app.signals if s.kind is SignalKind.NATIVE_LIB)
    assert lib.location == "split.apk!lib/arm64-v8a/libflutter.so"
    assert FLUTTER_NOTE in app.notes
    assert app.packages[0].locations == ("base.apk!classes.dex",)


def test_split_alone_is_partial(tmp_path: Path) -> None:
    split = apk(
        tmp_path / "split.apk",
        manifest_tree(split="config.x86_64"),
        {"lib/x86_64/libfoo.so": b"\x7fELF"},
    )
    app = EXTRACT.extract([split], InputKind.APK)
    assert app.identity.partial
    assert app.identity.app_id == "com.example.app"
    assert "Only split APKs were given (config.x86_64)" in app.unreadable[0]
    assert kinds(app.signals, SignalKind.NATIVE_LIB) == ["libfoo.so"]


def test_app_bundle(tmp_path: Path) -> None:
    tree = manifest_tree(app_meta={"com.vendor.Flag": True}, permissions=["a.B"])
    path = aab(
        tmp_path / "app.aab",
        tree,
        {
            "base/dex/classes.dex": dex(["com.vendor.A"]),
            "base/dex/classes2.dex": dex(["com.vendor.b.C"]),
            "feature/dex/classes.dex": dex(["com.feature.D"]),
            "base/lib/arm64-v8a/libv.so": b"\x7fELF",
            "base/root/META-INF/com.vendor_v.version": b"2.0",
            "base/root/vendor.properties": b"version=3.0\n",
            "base/assets/index.android.bundle": b"//js",
        },
    )
    app = EXTRACT.extract([path], InputKind.AAB)
    assert {p.name: p.locations for p in app.packages} == {
        "com.vendor": ("base/dex/classes.dex",),
        "com.vendor.b": ("base/dex/classes2.dex",),
        "com.feature": ("feature/dex/classes.dex",),
    }
    assert {m.name: m.value for m in app.meta_data} == {"com.vendor.Flag": "true"}
    versions = {
        s.value: (s.location, s.detail) for s in app.signals if s.kind.value == "version_file"
    }
    assert versions == {
        "META-INF/com.vendor_v.version": ("base/root/META-INF/com.vendor_v.version", "2.0"),
        "vendor.properties": ("base/root/vendor.properties", "3.0"),
    }
    assert kinds(app.signals, SignalKind.NATIVE_LIB) == ["libv.so"]
    assert REACT_NATIVE_NOTE in app.notes
    assert app.identity.input_kind is InputKind.AAB


def test_unreadable_manifest(tmp_path: Path) -> None:
    path = tmp_path / "app.apk"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("AndroidManifest.xml", b"\x03\x00\x08\x00garbage")
    with pytest.raises(UnreadableInputError, match="unreadable manifest"):
        EXTRACT.extract([path], InputKind.APK)


def test_no_manifest(tmp_path: Path) -> None:
    path = tmp_path / "app.apk"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("classes.dex", dex(["a.b.C"]))
    with pytest.raises(UnreadableInputError, match="no AndroidManifest.xml"):
        EXTRACT.extract([path], InputKind.APK)


def test_not_a_zip(tmp_path: Path) -> None:
    path = tmp_path / "app.apk"
    path.write_bytes(b"not a zip")
    with pytest.raises(UnreadableInputError, match="cannot open app.apk"):
        EXTRACT.extract([path], InputKind.APK)


def test_two_bases_are_a_usage_error(tmp_path: Path) -> None:
    one = apk(tmp_path / "one.apk", manifest_tree())
    two = apk(tmp_path / "two.apk", manifest_tree())
    with pytest.raises(UnsupportedInputError, match="more than one base APK"):
        EXTRACT.extract([one, two], InputKind.APK_SET)


def test_shrunk_names_and_platform_app_class(tmp_path: Path) -> None:
    tree = manifest_tree(
        package="org.example.reader",
        app_class="android.app.Application",
        launcher="io.example.code.Main",
    )
    app = EXTRACT.extract([apk(tmp_path / "a.apk", tree)], InputKind.APK)
    # The launcher's namespace counts as the app's own; android.app does not.
    assert app.own_namespaces == ("io.example", "org.example")


def test_meta_data_inside_components(tmp_path: Path) -> None:
    tree = manifest_tree()
    app_el = tree.children[-1]
    app_el.children.append(
        El(
            "service",
            {"name": "com.vendor.Discovery"},
            [El("meta-data", {"name": "com.vendor.Registrar", "value": "x"})],
        )
    )
    app = EXTRACT.extract([apk(tmp_path / "a.apk", tree)], InputKind.APK)
    assert app.meta_data == (
        MetaData("com.vendor.Registrar", "x", "AndroidManifest.xml <service com.vendor.Discovery>"),
    )


@pytest.mark.parametrize(
    ("inner", "artifact"),
    [
        (
            "META-INF/com/posthog/posthog-android/verification.properties",
            "com.posthog:posthog-android",
        ),
        (
            "META-INF/io/sentry/sentry-android-replay/verification.properties",
            "io.sentry:sentry-android-replay",
        ),
        ("META-INF/x/verification.properties", None),  # no group
        ("META-INF/verification.properties", None),
        ("META-INF/a//b/verification.properties", None),
        ("com/a/b/verification.properties", None),  # not under META-INF
        ("META-INF/com/a/b/other.properties", None),
    ],
)
def test_sdk_index_artifact(inner: str, artifact: str | None) -> None:
    assert sdk_index_artifact(inner) == artifact
