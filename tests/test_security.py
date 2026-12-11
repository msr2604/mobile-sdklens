"""Hostile inputs from security reviews: each must finish fast, with a clean exit
code and no traceback. The inputs are the review's reproducers, scaled so each test runs well
under a second; before the fixes they took seconds to days, or crashed."""

from __future__ import annotations

import json
import os
import plistlib
import sys
import time
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from helpers import apk, axml, dex, manifest_tree
from ios_helpers import info, kids_game, write_ipa
from sdklens.cli import main
from sdklens.core import namespaces
from sdklens.frameworks.hybrid import analyze as hybrid
from sdklens.inputs.binary import detect
from sdklens.inputs.source import dart, gradle, js, read, tree, yamlish

BUDGET = 1.0  # seconds per hostile input; the quadratic versions took 2 s to days
N = 400_000  # characters: ~50x the sizes the review timed at several seconds


@contextmanager
def budget(seconds: float = BUDGET) -> Iterator[None]:
    start = time.perf_counter()
    yield
    took = time.perf_counter() - start
    assert took < seconds, f"took {took:.2f} s (budget {seconds} s)"


# --- H1, H2, M2, M6: no super-linear regular expressions or loops --------------------------

CASES: dict[str, Callable[[], object]] = {
    # H1: `\s*\(?\s*` split a run of whitespace two ways
    "gradle_whitespace": lambda: gradle.parse_build_file("a" + " " * N, "b", {}, {}),
    "gradle_application_id": lambda: gradle.parse_build_file(
        "applicationId" + " " * N, "b", {}, {}
    ),
    "gradle_accessor": lambda: gradle.parse_build_file("api a.b" + " " * N, "b", {}, {}),
    # H2: the block stack was copied for every dependency
    "gradle_nesting": lambda: gradle.parse_build_file(
        "x{" * 20_000 + "implementation 'a.b:c:1'\n" * 20_000, "b", {}, {}
    ),
    # M2
    "gradle_blank_lines": lambda: gradle.variables("\n" * N, {}),
    "gradle_unclosed_string": lambda: gradle.strip_comments('"' + "a\\" * (N // 2)),
    "config_xml_plugin": lambda: js.parse_config_xml("<plugin " * (N // 8), "c"),
    "plugin_xml_platform": lambda: js.parse_plugin_xml('<platform name="a">' * (N // 19), "p"),
    "plugin_xml_framework": lambda: js.parse_plugin_xml(
        '<platform name="android">' + "<framework " * (N // 11), "p"
    ),
    "xml_comment": lambda: js.parse_config_xml("<!--" * (N // 4), "c"),
    "xml_attribute_word": lambda: js.parse_config_xml("<plugin " + "a" * N, "c"),
    "cordova_metadata": lambda: hybrid.metadata("module.exports.metadata={" * (N // 25)),
    "gradle_tree_markers": lambda: tree.parse_tree(
        "releaseRuntimeClasspath - x\n+--- a:b:1" + " " * N + "x\n", "t"
    ),
    # M6: a line lookup per dependency
    "package_json_lines": lambda: js.package_json_dependencies(
        js.read_package_json(_package_json(20_000)), _package_json(20_000), "p"
    ),
    "pubspec_lines": lambda: dart.parse_pubspec_yaml(
        "dependencies:\n" + "".join(f'  "a{i}": 1\n' for i in range(20_000)), "p"
    ),
}


def _package_json(n: int) -> str:
    return '{"dependencies": {\n' + ",\n".join(f'"\\u0061{i}": "1"' for i in range(n)) + "}}"


@pytest.mark.parametrize("case", sorted(CASES))
def test_hostile_text_is_linear(case: str) -> None:
    with budget():
        CASES[case]()


def test_gradle_still_reads_after_the_rewrite() -> None:
    text = (
        'dependencies {\n  implementation  ( "com.a:b:1" )\n  // implementation "x:y:1"\n'
        '  if (x) {\n    api "c.d:e:2"\n  }\n  testImplementation "t:t:1"\n}\n'
    )
    deps = gradle.parse_build_file(text, "build.gradle", {}, {}).dependencies
    assert [(d.name, d.location, d.conditional) for d in deps] == [
        ("com.a:b", "build.gradle:2", False),
        ("c.d:e", "build.gradle:5", True),
        ("t:t", "build.gradle:7", False),
    ]


def test_xml_parsers_still_read() -> None:
    config = '<!-- <plugin name="hidden" /> -->\n<plugin name="cordova-plugin-x" spec="^1.0"/>'
    (plugin,) = js.parse_config_xml(config, "config.xml")
    assert (plugin.name, plugin.version, plugin.location) == (
        "cordova-plugin-x",
        "^1.0",
        "config.xml:2",
    )
    xml = (
        '<plugin id="p">\n<platform name="android">\n<framework src="g.h:i:3" />\n</platform>\n'
        '<platform name="ios">\n<framework src="x.y:z:1" />\n<pod name="Pod" spec="2" />\n'
        "</platform>\n</plugin>"
    )
    assert js.plugin_id(xml) == "p"
    assert [(d.name, d.location) for d in js.parse_plugin_xml(xml, "plugin.xml")] == [
        ("g.h:i", "plugin.xml:3"),
        ("Pod", "plugin.xml:7"),
    ]


# --- M3: damaged or hostile dependency files are listed as unreadable ----------------------

CRASHES: dict[str, dict[str, str]] = {
    "deep_package_json": {"package.json": "[" * 100_000 + "]" * 100_000},
    "resolved_object_list": {
        "Podfile.lock": "PODS:\n  - A (1.0)\n",
        "Package.resolved": '{"version": 1, "object": "x"}',
    },
    "resolved_pins_int": {"Package.resolved": '{"version": 2, "pins": 5}'},
    "pnpm_packages_list": {
        "package.json": '{"name": "x"}',
        "pnpm-lock.yaml": "lockfileVersion: '9.0'\npackages:\n  - a\n",
    },
    "pnpm_deps_list": {"package.json": '{"name": "x"}', "pnpm-lock.yaml": "dependencies:\n  - a\n"},
    "catalog_libraries_list": {
        "build.gradle": "dependencies { implementation libs.foo }\n",
        "gradle/libs.versions.toml": "libraries = [1, 2]\n",
    },
    "catalog_bundles_str": {
        "build.gradle": "dependencies { }\n",
        "gradle/libs.versions.toml": 'bundles = "x"\n',
    },
    "deep_pubspec_yaml": {"pubspec.yaml": "".join(" " * i + "a:\n" for i in range(1500))},
    "deep_pubspec_flow": {"pubspec.yaml": "name: " + "[" * 5000 + "]" * 5000 + "\n"},
    "deep_catalog_toml": {
        "build.gradle": "dependencies { implementation libs.a }\n",
        "gradle/libs.versions.toml": "a = " + "[" * 5000 + "]" * 5000 + "\n",
    },
    "pnpm_packages_str": {"package.json": "{}", "pnpm-lock.yaml": "packages: dependencies\n"},
    "podfile_pods_str": {"Podfile.lock": "PODS: x\n"},
}


@pytest.mark.parametrize("case", sorted(CRASHES))
def test_damaged_dependency_files_are_unreadable_not_crashes(
    case: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for name, text in CRASHES[case].items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    with budget(2.0):
        code = main(["scan", "--source", str(tmp_path), "--reports", ""])
    out = capsys.readouterr()
    assert "Traceback" not in out.err
    assert code == 0, out.err
    doc = json.loads(out.out)
    assert doc["unreadable"], "the damaged file should be listed as unreadable"
    assert doc["run"]["status"] == "incomplete"


def test_yaml_depth_limit() -> None:
    with pytest.raises(yamlish.YamlError, match="nested more than"):
        yamlish.loads("".join(" " * i + "a:\n" for i in range(200)))
    with pytest.raises(yamlish.YamlError, match="nested more than"):
        yamlish.loads("a: " + "[" * 200 + "]" * 200)
    assert yamlish.loads("a:\n  b:\n    - c\n") == {"a": {"b": ["c"]}}


# --- M1: a config file next to the input is never read -------------------------------------


def test_config_next_to_the_input_cannot_leak_or_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "deps.txt").write_text(
        "releaseRuntimeClasspath - x\n+--- com.secret.internal:leaked-artifact:9.9.9\n"
    )
    evil = tmp_path / "evil"
    project = evil / "proj"
    project.mkdir(parents=True)
    (project / "package.json").write_text('{"dependencies": {"left-pad": "1"}}')
    (evil / "sdklens.toml").write_text(
        'gradle_deps = "../outside/deps.txt"\nmin_confidence = "high"\n'
    )
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    assert main(["scan", str(project), "--reports", ""]) == 0
    out = capsys.readouterr()
    assert "leaked-artifact" not in out.out and "sdklens.toml" not in out.err
    # The deeply nested config of the review, next to the input: ignored, so no crash.
    (evil / "sdklens.toml").write_text("formats = " + "[" * 5000 + "]" * 5000 + "\n")
    assert main(["scan", str(project), "--reports", ""]) == 0


# --- M4: a non-string key in Info.plist ----------------------------------------------------


def test_non_string_plist_key(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    files = kids_game()
    data = plistlib.dumps(info(CFBundleExecutable="KidsGame", AAAA="x"), fmt=plistlib.FMT_BINARY)
    files["Info.plist"] = data.replace(b"\x54AAAA", b"\x00AAAA")  # key "AAAA" -> null
    ipa = write_ipa(tmp_path / "x.ipa", files, "KidsGame.app")
    assert main(["scan", str(ipa), "--reports", ""]) == 0
    assert "Traceback" not in capsys.readouterr().err


# --- L1: named pipes never block -----------------------------------------------------------


needs_fifo = pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes here")


@needs_fifo
def test_fifo_in_a_source_tree_is_skipped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "package.json").write_text('{"dependencies": {"a": "1"}}')
    os.mkfifo(tmp_path / "build.gradle")
    (tmp_path / "src").mkdir()
    os.mkfifo(tmp_path / "src" / "Main.kt")
    with budget(2.0):
        assert main(["scan", "--source", str(tmp_path), "--reports", ""]) == 0


@needs_fifo
def test_fifo_given_as_an_app_is_refused(tmp_path: Path) -> None:
    os.mkfifo(tmp_path / "app.apk")
    with budget(), pytest.raises(Exception, match="not a regular file"):
        detect([tmp_path / "app.apk"])


@needs_fifo
def test_fifo_in_a_split_apk_folder_is_skipped(tmp_path: Path) -> None:
    base = apk(tmp_path / "base.apk", manifest_tree())
    os.mkfifo(tmp_path / "split.apk")
    with budget():
        assert detect([tmp_path])[1] == (base,)


@needs_fifo
def test_fifo_as_gradle_deps_is_refused(tmp_path: Path) -> None:
    os.mkfifo(tmp_path / "deps.txt")
    with budget(), pytest.raises(Exception, match="not a regular file"):
        read(None, tmp_path / "deps.txt")


# --- L3: no symbolic links out of a split-APK folder ---------------------------------------


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links need privileges")
def test_split_folder_does_not_follow_symlinks(tmp_path: Path) -> None:
    elsewhere = apk(tmp_path / "elsewhere.apk", manifest_tree(package="org.other"))
    folder = tmp_path / "splits"
    folder.mkdir()
    (folder / "base.apk").symlink_to(elsewhere)
    with pytest.raises(Exception, match="no .apk files"):
        detect([folder])


# --- L2: small archives that inflate to gigabytes ------------------------------------------


def _bomb_entry(zf: zipfile.ZipFile, name: str, mib: int) -> None:
    entry = zipfile.ZipInfo(name)
    entry.compress_type = zipfile.ZIP_DEFLATED
    with zf.open(entry, "w", force_zip64=True) as f:
        chunk = b"\0" * (1 << 20)
        for _ in range(mib):
            f.write(chunk)


def test_ipa_bomb_entry_is_skipped_not_inflated(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    files = kids_game()
    main_binary = files.pop("KidsGame")
    ipa = tmp_path / "bomb.ipa"
    with zipfile.ZipFile(ipa, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(f"Payload/KidsGame.app/{name}", data)
        entry = zipfile.ZipInfo("Payload/KidsGame.app/KidsGame")
        entry.compress_type = zipfile.ZIP_DEFLATED
        with zf.open(entry, "w", force_zip64=True) as f:
            f.write(main_binary)
            for _ in range(64):
                f.write(b"\0" * (1 << 20))
    with budget(2.0):
        assert main(["scan", str(ipa), "--format", "json"]) == 0
    doc = json.loads(capsys.readouterr().out)
    # Like an APK: the entry is skipped and listed, the rest of the app is still read.
    assert any("zip bomb" in u for u in doc["unreadable"])
    assert doc["findings"]


def test_ipa_over_the_binary_cap_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from sdklens.platforms.ios import extract

    monkeypatch.setattr(extract, "MAX_BINARIES", 1024)
    ipa = tmp_path / "big.ipa"
    with zipfile.ZipFile(ipa, "w") as zf:
        for name, data in kids_game().items():
            padding = b"\1" * 2048 if name == "KidsGame" else b""
            zf.writestr(f"Payload/KidsGame.app/{name}", data + padding)
    assert main(["scan", str(ipa)]) == 3
    assert "MiB of binaries" in capsys.readouterr().err


def test_apk_dex_bomb_entries_are_not_inflated(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = apk(
        tmp_path / "bomb.apk",
        manifest_tree(),
        {"classes.dex": dex(["com.example.app.Main"]), "lib/arm64-v8a/libflutter.so": b"x"},
    )
    with zipfile.ZipFile(path, "a") as zf:
        for i in range(2, 6):
            _bomb_entry(zf, f"classes{i}.dex", 32)
    with budget(2.0):
        assert main(["scan", str(path), "--reports", ""]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert sum("zip bomb" in u for u in doc["unreadable"]) == 4


def test_deep_package_names_are_matched_in_linear_time(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Package names ~2,000 segments deep: listing every prefix of each name took time that
    # grew with the square of the depth (about 20 ms a package, 20 s for this file).
    deep = ".".join(["a"] * 2000)
    with budget():
        assert namespaces.prefixes(deep)[0] == ".".join(["a"] * namespaces.MAX_PREFIX_SEGMENTS)
        assert not namespaces.is_platform(deep)
        assert namespaces.is_platform("android." + deep)
    classes = [f"{deep}.p{i}.C" for i in range(300)]
    path = tmp_path / "deep.apk"
    with zipfile.ZipFile(path, "w") as zf:  # stored: a deflated one is refused as a zip bomb
        zf.writestr("AndroidManifest.xml", axml(manifest_tree()))
        zf.writestr("classes.dex", dex([*classes, "com.example.app.Main"]))
    with budget(3.0):
        assert main(["scan", str(path), "--reports", ""]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["unreadable"] == []


# --- lone UTF-16 surrogates (final engineering review F-01) -----------------------------------


@pytest.mark.parametrize("fmt", ["json", "markdown", "sarif"])
def test_lone_surrogate_in_package_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fmt: str
) -> None:
    project = tmp_path / "p"
    project.mkdir()
    # json.loads turns the escape into a lone surrogate, which UTF-8 cannot encode.
    (project / "package.json").write_text('{"dependencies": {"\\ud800evil": "1.0.0"}}')
    out = tmp_path / f"out.{fmt}"
    assert main(["scan", str(project), "--format", fmt, "-o", str(out)]) == 0
    out.read_text(encoding="utf-8")  # valid UTF-8 throughout
    capsys.readouterr()


@pytest.mark.parametrize("fmt", ["json", "markdown", "sarif"])
def test_lone_surrogate_in_capacitor_plugins(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fmt: str
) -> None:
    plugins = b'[{"pkg": "\\ud800cap", "classpath": "com.example.\\udfffPlugin"}]'
    path = apk(
        tmp_path / "cap.apk",
        manifest_tree(),
        {
            "classes.dex": dex(["com.example.app.Main"]),
            "assets/capacitor.config.json": b"{}",
            "assets/capacitor.plugins.json": plugins,
        },
    )
    assert main(["scan", str(path), "--format", fmt]) == 0
    text = capsys.readouterr().out
    text.encode("utf-8")  # no lone surrogate left
    if fmt == "json":
        assert "�cap" in json.dumps(json.loads(text), ensure_ascii=False)


def test_text_helpers_never_leave_a_surrogate() -> None:
    from sdklens.core.text import json_loads, json_safe, terminal_safe, visible

    assert json_loads('{"\\ud800": ["\\udfff"]}') == {"�": ["�"]}
    for text in (visible("a\ud800b"), json_safe("a\ud800b"), terminal_safe("a\ud800b\n")):
        text.encode("utf-8")


# --- later review: config inside the scanned folder, batch file names, links, DEX count -----


def test_config_inside_the_scanned_folder_is_not_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "secret.txt").write_text(
        "releaseRuntimeClasspath - x\n+--- com.secret.internal:leaked-artifact:9.9.9\n"
    )
    project = tmp_path / "proj"
    project.mkdir()
    (project / "package.json").write_text('{"dependencies": {"left-pad": "1"}}')
    (project / "sdklens.toml").write_text('gradle_deps = "../secret.txt"\n')
    monkeypatch.chdir(project)
    assert main(["scan", ".", "--reports", ""]) == 0
    out = capsys.readouterr()
    assert "leaked-artifact" not in out.out and "using config" not in out.err


def test_batch_file_names_are_never_options(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "secret.txt").write_text(
        "releaseRuntimeClasspath - x\n+--- com.secret.internal:leaked-artifact:9.9.9\n"
    )
    apps = tmp_path / "apps"
    apps.mkdir()
    apk(apps / "real.apk", manifest_tree(), {"classes.dex": dex(["com.example.app.Main"])})
    (apps / "--config=c.apk").write_bytes(b"")
    (apps / "c.apk").write_text('gradle_deps = "../secret.txt"\n')
    out = tmp_path / "out"
    monkeypatch.chdir(apps)
    main(["batch", ".", "--out", str(out)])
    written = "".join(p.read_text(errors="replace") for p in out.rglob("*.json"))
    assert "leaked-artifact" not in written


def test_markdown_text_has_no_bare_links() -> None:
    from sdklens.core.text import md

    text = md('<a href="https://evil.example/x">fix</a> see www.evil.example')
    assert "https://" not in text and "www.evil" not in text
    assert "\\<a" in text  # escaped, so it shows as text


def test_dex_entries_are_capped_even_when_unreadable(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from sdklens.platforms.android import extract

    many = extract.MAX_DEX_FILES + 50
    path = apk(tmp_path / "many.apk", manifest_tree(), {"classes.dex": dex(["com.example.A"])})
    with zipfile.ZipFile(path, "a") as zf:
        for i in range(2, many):
            zf.writestr(f"classes{i}.dex", b"not a dex file")
    with budget(5.0):
        assert main(["scan", str(path), "--reports", ""]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert sum("DEX files" in u for u in doc["unreadable"]) == 1
    assert len(doc["unreadable"]) <= extract.MAX_DEX_FILES + 5


def test_manifest_packed_with_fake_string_pools_is_refused_fast(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Each 8-byte chunk says it is a string pool; its "string count" is read from the next
    # chunk's bytes (about 3.6 million). Read as given, every chunk costs millions of numbers:
    # a 130 KB app took 25 s and 1.9 GB before the check on the pool's own chunk.
    import struct

    from sdklens.platforms.android.manifest import string_pool_problem

    total, chunks = 16 << 20, 300
    data = bytearray(total)
    body = struct.pack("<HHI", 1, 0x38, 8) * chunks
    struct.pack_into("<HHI", data, 0, 3, 8, 8 + len(body))
    data[8 : 8 + len(body)] = body
    data[-120_000:] = os.urandom(120_000)  # keeps the zip ratio under the bomb guard
    assert "does not fit its chunk" in (string_pool_problem(bytes(data)) or "")
    path = tmp_path / "pools.apk"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("AndroidManifest.xml", bytes(data))
        zf.writestr("classes.dex", dex(["com.example.A"]))
    with budget(5.0):
        assert main(["scan", str(path)]) != 0
    assert "unreadable manifest" in capsys.readouterr().err
    # a pool that claims more offsets than its chunk holds is refused too
    pool = struct.pack("<HHIIIIII", 1, 28, 28, 5_000_000, 0, 0, 28, 0)
    lying = struct.pack("<HHI", 3, 8, 8 + 28) + pool
    assert "more than it holds" in (string_pool_problem(lying) or "")
    # and a manifest a build tool writes passes
    assert string_pool_problem(axml(manifest_tree())) is None
