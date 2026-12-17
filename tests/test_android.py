from __future__ import annotations

import struct
import zipfile
from pathlib import Path

import pytest
from readytoship.android.formats import axml as axml_format

from helpers import El, aab, apk, axml, dex, manifest_tree
from sdklens.core import (
    REFERENCE,
    AppSignals,
    InputKind,
    MetaData,
    Signal,
    SignalKind,
    UnreadableInputError,
    UnsupportedInputError,
)
from sdklens.platforms.android import AndroidExtractor
from sdklens.platforms.android.extract import FLUTTER_NOTE, REACT_NATIVE_NOTE, sdk_index_artifact
from sdklens.platforms.android.manifest import shadowed_attributes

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
            "classes2.dex": dex(
                ["com.vendor.sdk.PushService", "com.vendor.sdk.net.Http"], ["com.example.app.Init"]
            ),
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
    assert components == ["com.vendor.sdk.PushService"]
    # Declared, but no code read defines them (a class the code only uses does not count).
    assert set(kinds(app.signals, SignalKind.DECLARED_COMPONENT)) == {
        "com.example.app.MainActivity",
        "com.example.app.Boot",
        "com.example.app.Init",
    }
    assert dict(app.stats)["components_without_code"] == 3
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
    # A component's <meta-data> is evidence of the SDK, but no SDK reads its settings there:
    # Android puts only the <application>'s own entries in ApplicationInfo.metaData.
    where = "AndroidManifest.xml <service com.vendor.Discovery>"
    assert Signal(SignalKind.META_DATA, "com.vendor.Registrar", where, "x") in app.signals
    assert app.meta_data == ()


def test_application_meta_data_keeps_order_duplicates_and_types(tmp_path: Path) -> None:
    tree = manifest_tree(app_meta={"flag": True})
    app_el = tree.children[-1]
    for value in (False, "TRUE ", "true", 1, "abc"):
        app_el.children.append(El("meta-data", {"name": "flag", "value": value}))
    app = EXTRACT.extract([apk(tmp_path / "a.apk", tree)], InputKind.APK)
    # In document order, so the last entry of a name is the one Android keeps. Text that
    # reads like a boolean is not one: Android stores it as text, and SDKs ask for a boolean.
    assert [m.value for m in app.meta_data] == [
        "true",
        "false",
        '"TRUE " (text, not a boolean: the SDK may not read it as true)',
        '"true" (text, not a boolean: the SDK may not read it as true)',
        "1",
        "abc",
    ]
    assert {m.location for m in app.meta_data} == {"AndroidManifest.xml <application>"}


def test_application_meta_data_is_in_the_order_android_reads_it(tmp_path: Path) -> None:
    # The base APK first, then split APKs by split name, whatever order the files come in.
    def one(name: str, split: str | None, value: bool) -> Path:
        return apk(tmp_path / name, manifest_tree(split=split, app_meta={"flag": value}))

    paths = [one("z.apk", "feature.b", True), one("base.apk", None, False)]
    paths.append(one("a.apk", "feature.a", False))
    app = EXTRACT.extract(paths, InputKind.APK_SET)
    assert [(m.value, m.location) for m in app.meta_data] == [
        ("false", "base.apk!AndroidManifest.xml <application>"),
        ("false", "a.apk!AndroidManifest.xml <application>"),
        ("true", "z.apk!AndroidManifest.xml <application>"),
    ]


# --- signs that the scan may be missing code ---------------------------------------------------


@pytest.mark.parametrize(
    ("name", "standard"),
    [
        ("classes.dex", True),
        ("classes2.dex", True),
        ("classes9.dex", True),
        ("classes10.dex", True),
        ("classes123.dex", True),
        ("classes1.dex", False),  # Android goes from classes.dex to classes2.dex
        ("classes0.dex", False),
        ("classes02.dex", False),
        ("classes_extra.dex", False),
        ("extra/classes2.dex", False),
        ("assets/plugin.dex", False),
        ("lib/arm64-v8a/hidden.dex", False),
    ],
)
def test_dex_outside_the_standard_files_is_read_and_noted(
    tmp_path: Path, name: str, standard: bool
) -> None:
    files = {"classes.dex": dex(["com.example.app.Main"])}
    files[name] = dex(["com.vendor.sdk.Push"])
    app = EXTRACT.extract([apk(tmp_path / "a.apk", manifest_tree(), files)], InputKind.APK)
    assert "com.vendor.sdk" in [p.name for p in app.packages]  # read either way
    noted = [n for n in app.notes if n.startswith("DEX code outside the files Android loads")]
    assert len(noted) == (0 if standard else 1)
    if not standard:
        assert name in noted[0]
    assert app.unreadable == ()


def test_many_stray_dex_files_are_counted_not_listed(tmp_path: Path) -> None:
    files = {f"assets/p{i}.dex": dex([f"com.vendor{i}.A"]) for i in range(8)}
    app = EXTRACT.extract([apk(tmp_path / "a.apk", manifest_tree(), files)], InputKind.APK)
    (note,) = app.notes
    assert (
        "assets/p0.dex, assets/p1.dex, assets/p2.dex, assets/p3.dex, assets/p4.dex and 3 more"
        in (note)
    )
    assert dict(app.stats)["dex_files"] == 8


def test_stray_dex_that_is_not_dex_is_unreadable(tmp_path: Path) -> None:
    files = {"classes.dex": dex(["com.example.app.Main"]), "assets/enc.dex": b"\x13\x37" * 80}
    app = EXTRACT.extract([apk(tmp_path / "a.apk", manifest_tree(), files)], InputKind.APK)
    assert app.unreadable == ("assets/enc.dex: not a DEX file (bad magic)",)


def test_archives_inside_the_app_are_listed_as_not_read(tmp_path: Path) -> None:
    files = {
        "classes.dex": dex(["com.example.app.Main"]),
        "assets/sdk.jar": b"PK",
        "res/raw/plugin.apk": b"PK",
        "assets/data.zip": b"PK",  # too common as plain data to be worth a line
    }
    app = EXTRACT.extract([apk(tmp_path / "a.apk", manifest_tree(), files)], InputKind.APK)
    assert app.unreadable == (
        "assets/sdk.jar, res/raw/plugin.apk: archives inside the app (.jar, .apk, or an archive "
        "named .so) can hold code that the app loads at run time. They were not read.",
    )


def test_so_files_are_judged_by_content(tmp_path: Path) -> None:
    files = {
        "classes.dex": dex(["com.example.app.Main"]),
        "lib/arm64-v8a/libreal.so": b"\x7fELF",
        "lib/arm64-v8a/libhidden.so": dex(["com.hidden.A"]),
        "lib/arm64-v8a/libzip.so": b"PK\x03\x04",
        "lib/arm64-v8a/libfake.so": b"hello",
        "lib/arm64-v8a/libempty.so": b"",
    }
    app = EXTRACT.extract([apk(tmp_path / "a.apk", manifest_tree(), files)], InputKind.APK)
    assert kinds(app.signals, SignalKind.NATIVE_LIB) == ["libreal.so"]
    assert [p.name for p in app.packages] == ["com.example.app", "com.hidden"]
    assert len(app.unreadable) == 1 and app.unreadable[0].startswith("lib/arm64-v8a/libzip.so: ")
    assert any(
        "not one: lib/arm64-v8a/libfake.so, lib/arm64-v8a/libempty.so." in n for n in app.notes
    )


def _components(count: int) -> list[tuple[str, str]]:
    return [("activity", f"com.example.app.A{i}") for i in range(count)]


def test_packed_app_is_said(tmp_path: Path) -> None:
    files = {"classes.dex": dex(["s.h.e.l.l.S"])}
    tree = manifest_tree(components=_components(9))
    app = EXTRACT.extract([apk(tmp_path / "a.apk", tree, files)], InputKind.APK)
    assert len(app.unreadable) == 1
    assert "10 of the 10 classes its manifest declares are in none of the code" in app.unreadable[0]
    assert not any("R8" in n for n in app.notes)  # not a shrinker's work


def test_normal_app_is_not_called_packed(tmp_path: Path) -> None:
    tree = manifest_tree(components=_components(9))
    most_missing = {"classes.dex": dex(["com.example.app.A1", "com.example.app.A2"])}
    app = EXTRACT.extract([apk(tmp_path / "a.apk", tree, most_missing)], InputKind.APK)
    assert app.unreadable == ()
    few = manifest_tree(components=_components(2))  # too few declared classes to judge
    app = EXTRACT.extract(
        [apk(tmp_path / "b.apk", few, {"classes.dex": dex(["a.b"])})], InputKind.APK
    )
    assert app.unreadable == ()


def test_component_code_in_another_split_is_found(tmp_path: Path) -> None:
    """A base manifest declares the components of its feature splits too."""
    base = apk(
        tmp_path / "base.apk",
        manifest_tree(components=[("service", "com.vendor.sdk.PushService")]),
        {"classes.dex": dex(["com.example.app.MainActivity"])},
    )
    feature = apk(
        tmp_path / "split_feature.apk",
        manifest_tree(split="feature"),
        {"classes.dex": dex(["com.vendor.sdk.PushService"])},
    )
    app = EXTRACT.extract([base, feature], InputKind.APK_SET)
    assert "com.vendor.sdk.PushService" in kinds(app.signals, SignalKind.MANIFEST_COMPONENT)
    assert kinds(app.signals, SignalKind.DECLARED_COMPONENT) == []


def test_app_bundle_code_outside_the_dex_folder(tmp_path: Path) -> None:
    files = {
        "base/dex/classes.dex": dex(["com.example.app.Main"]),
        "base/dex/classes2.dex": dex(["com.vendor.sdk.Push"]),
        "base/assets/plugin.dex": dex(["com.hidden.A"]),
        "feature/root/lib.jar": b"PK",
    }
    app = EXTRACT.extract([aab(tmp_path / "app.aab", manifest_tree(), files)], InputKind.AAB)
    assert [p.name for p in app.packages] == ["com.example.app", "com.hidden", "com.vendor.sdk"]
    assert any("base/assets/plugin.dex. It was read like the rest" in n for n in app.notes)
    assert len(app.unreadable) == 1 and app.unreadable[0].startswith("feature/root/lib.jar: ")


def test_packer_file_is_listed_as_code_not_read(tmp_path: Path) -> None:
    files = {
        "classes.dex": dex(["com.example.app.Main"]),
        "assets/libjiagu.so": b"\x7fELF",
        "lib/arm64-v8a/libsecexe.so": b"\x7fELF",
        "lib/arm64-v8a/libsecmain.so": b"\x7fELF",
    }
    app = EXTRACT.extract([apk(tmp_path / "a.apk", manifest_tree(), files)], InputKind.APK)
    assert len(app.unreadable) == 2  # one line per packer
    assert app.unreadable[0].startswith(
        'lib/arm64-v8a/libsecexe.so: a file name that APKiD\'s packer rules list for "Bangcle".'
    )
    assert app.unreadable[1].startswith("assets/libjiagu.so: a file name that APKiD's packer")
    assert "that code was not read" in app.unreadable[1]


def test_version_file_cap_is_said(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from sdklens.platforms.android import extract

    monkeypatch.setattr(extract, "MAX_VERSION_FILES", 3)
    files = {f"a{i}.properties": b"" for i in range(5)}
    files["classes.dex"] = dex(["com.example.app.Main"])
    app = EXTRACT.extract([apk(tmp_path / "a.apk", manifest_tree(), files)], InputKind.APK)
    assert len(kinds(app.signals, SignalKind.VERSION_FILE)) == 3
    assert app.unreadable == (
        "More than 3 library version files; the other 2 were not read, so SDKs named only "
        "there are missed.",
    )


def _split_set(tmp_path: Path, base_attrs: dict[str, str | bool | int], *splits: str) -> AppSignals:
    """A base APK whose <manifest> has `base_attrs`, plus one split APK per `splits` entry,
    each with that android:splitTypes value."""
    tree = manifest_tree()
    tree.attrs.update(base_attrs)
    paths = [apk(tmp_path / "base.apk", tree, {"classes.dex": dex(["com.example.app.Main"])})]
    for i, types in enumerate(splits):
        split = manifest_tree(split=f"config.s{i}")
        split.attrs["splitTypes"] = types
        paths.append(apk(tmp_path / f"split{i}.apk", split))
    kind = InputKind.APK_SET if splits else InputKind.APK
    return EXTRACT.extract(paths, kind)


def test_base_apk_without_its_required_splits(tmp_path: Path) -> None:
    alone = "The base APK says it needs its split APKs, and none were given."
    app = _split_set(tmp_path, {"isSplitRequired": True})
    assert len(app.unreadable) == 1 and app.unreadable[0].startswith(alone)
    app = _split_set(tmp_path, {"requiredSplitTypes": "base__abi,base__density"})
    assert len(app.unreadable) == 1 and app.unreadable[0].startswith(alone)
    assert _split_set(tmp_path, {"isSplitRequired": False}).unreadable == ()
    # Google Play's bundletool marks the base with a <meta-data> entry as well.
    tree = manifest_tree(app_meta={"com.android.vending.splits.required": True})
    path = apk(tmp_path / "play.apk", tree, {"classes.dex": dex(["com.example.app.Main"])})
    app = EXTRACT.extract([path], InputKind.APK)
    assert len(app.unreadable) == 1 and app.unreadable[0].startswith(alone)


def test_split_set_missing_a_required_kind(tmp_path: Path) -> None:
    need: dict[str, str | bool | int] = {
        "isSplitRequired": True,
        "requiredSplitTypes": "base__abi,base__density",
    }
    assert _split_set(tmp_path, need, "base__abi", "base__density").unreadable == ()
    assert _split_set(tmp_path, need, "base__abi,base__density").unreadable == ()
    app = _split_set(tmp_path, need, "base__density")
    assert app.unreadable == (
        "The base APK needs split APKs of these kinds, and none was given: base__abi. What "
        "they hold (native libraries, resources or code) was not read.",
    )


def _add_plain_twin(data: bytes, twin: bytes, name: bytes) -> bytes:
    """Renames the attribute `twin` to `name` (same length) and adds a resource map that ends
    at the first `name`: elements then have `name` twice, once with a resource id (as
    android:name has) and once without (a plain name="...")."""
    assert len(twin) == len(name)
    renamed = data.replace(
        bytes([len(twin)] * 2) + twin + b"\0", bytes([len(name)] * 2) + name + b"\0"
    )
    assert renamed != data
    first = axml_format.read_string_pool(renamed, 8).index(name.decode())
    pool_end = 8 + struct.unpack_from("<I", renamed, 12)[0]
    ids = [0x01010003] * (first + 1)
    resource_map = struct.pack(f"<HHI{len(ids)}I", 0x0180, 8, 8 + 4 * len(ids), *ids)
    out = bytearray(renamed[:pool_end] + resource_map + renamed[pool_end:])
    struct.pack_into("<I", out, 4, len(out))
    return bytes(out)


def test_plain_attribute_next_to_the_android_one_is_flagged(tmp_path: Path) -> None:
    tree = manifest_tree(components=[("service", "com.vendor.sdk.PushService")])
    service = tree.children[-1].children[-1]
    service.attrs["nbme"] = "com.example.app.SyncService"  # becomes a second `name`
    plain = axml(tree)
    assert shadowed_attributes(plain) == []
    crafted = _add_plain_twin(plain, b"nbme", b"name")
    assert shadowed_attributes(crafted) == ["name"]
    # Never an error on damaged bytes: the manifest parser has the say on those.
    for cut in range(0, len(crafted), 7):
        shadowed_attributes(crafted[:cut])
    path = tmp_path / "a.apk"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("AndroidManifest.xml", crafted)
        zf.writestr("classes.dex", dex(["com.example.app.Main"]))
    app = EXTRACT.extract([path], InputKind.APK)
    assert len(app.unreadable) == 1
    assert app.unreadable[0].startswith(
        "AndroidManifest.xml: some elements have an attribute twice, with and without the "
        "android: prefix (name). Android reads only the android: one"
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


def test_a_skipped_dex_is_not_called_packed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("sdklens.platforms.android.extract.MAX_DEX", 100)
    tree = manifest_tree(components=_components(9))
    big = {"classes.dex": dex([f"com.example.app.A{i}" for i in range(1, 11)])}
    app = EXTRACT.extract([apk(tmp_path / "a.apk", tree, big)], InputKind.APK)
    assert any("not read" in u for u in app.unreadable)
    assert not any("packed" in u for u in app.unreadable)
