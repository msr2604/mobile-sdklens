from __future__ import annotations

import zipfile
from collections.abc import Sequence
from pathlib import Path

import pytest

from helpers import aab, apk, manifest_tree
from sdklens.core import (
    AppIdentity,
    AppSignals,
    ExtractorTable,
    InputKind,
    UnreadableInputError,
    UnsupportedInputError,
)
from sdklens.inputs.binary import detect, scan_app


class FakeExtractor:
    name = "fake"
    kinds = frozenset({InputKind.APK, InputKind.APK_SET})

    def __init__(self) -> None:
        self.calls: list[tuple[tuple[Path, ...], InputKind]] = []

    def extract(self, paths: Sequence[Path], kind: InputKind) -> AppSignals:
        self.calls.append((tuple(paths), kind))
        return AppSignals(AppIdentity("android", "x", None, None, kind, ()))


def test_detects_by_suffix(tmp_path: Path) -> None:
    one = apk(tmp_path / "one.apk", manifest_tree())
    bundle = aab(tmp_path / "b.aab", manifest_tree())
    assert detect([one]) == (InputKind.APK, (one,))
    assert detect([bundle]) == (InputKind.AAB, (bundle,))
    two = apk(tmp_path / "two.apk", manifest_tree(split="config.en"))
    assert detect([one, two]) == (InputKind.APK_SET, (one, two))


def test_folder_of_split_apks(tmp_path: Path) -> None:
    base = apk(tmp_path / "base.apk", manifest_tree())
    split = apk(tmp_path / "split_config.apk", manifest_tree(split="config.en"))
    (tmp_path / "notes.txt").write_text("x")
    assert detect([tmp_path]) == (InputKind.APK_SET, (base, split))
    single = tmp_path / "single"
    single.mkdir()
    only = apk(single / "app.apk", manifest_tree())
    assert detect([single]) == (InputKind.APK, (only,))


def test_unknown_suffix_is_sniffed(tmp_path: Path) -> None:
    renamed = apk(tmp_path / "download.bin", manifest_tree())
    assert detect([renamed])[0] is InputKind.APK
    bundle = aab(tmp_path / "bundle.zip", manifest_tree())
    with pytest.raises(UnsupportedInputError, match="looks like aab"):
        detect([bundle])
    other = tmp_path / "other.zip"
    with zipfile.ZipFile(other, "w") as zf:
        zf.writestr("readme.txt", "hi")
    with pytest.raises(UnsupportedInputError, match="not an app"):
        detect([other])


def test_bad_inputs(tmp_path: Path) -> None:
    cases: list[tuple[list[Path], type[Exception], str]] = [
        ([tmp_path / "missing.apk"], UnsupportedInputError, "no such file"),
        ([], UnsupportedInputError, "no app given"),
        ([_write(tmp_path / "x.apks", b"PK")], UnsupportedInputError, "apks"),
        ([_write(tmp_path / "x.apk", b"hello")], UnreadableInputError, "not a zip"),
        ([_empty_dir(tmp_path / "empty")], UnsupportedInputError, "no .apk files"),
    ]
    for paths, error, message in cases:
        with pytest.raises(error, match=message):
            detect(paths)


def test_ios_app_folder_is_detected_but_not_read_yet(tmp_path: Path) -> None:
    folder = _empty_dir(tmp_path / "My.app")
    assert detect([folder])[0] is InputKind.IOS_APP
    with pytest.raises(UnsupportedInputError, match="cannot read ios_app"):
        scan_app([folder], ExtractorTable([FakeExtractor()]))


def test_mixed_files_are_refused(tmp_path: Path) -> None:
    one = apk(tmp_path / "one.apk", manifest_tree())
    bundle = aab(tmp_path / "b.aab", manifest_tree())
    with pytest.raises(UnsupportedInputError, match="base APK and its split"):
        detect([one, bundle])


def test_scan_dispatches_to_registered_extractor(tmp_path: Path) -> None:
    fake = FakeExtractor()
    one = apk(tmp_path / "one.apk", manifest_tree())
    app, frameworks = scan_app([one], ExtractorTable([fake]))
    assert fake.calls == [((one,), InputKind.APK)]
    assert frameworks == ()  # the fake extractor hands out no files
    with pytest.raises(UnsupportedInputError, match="cannot read aab"):
        scan_app([aab(tmp_path / "b.aab", manifest_tree())], ExtractorTable([fake]))


def test_table_refuses_two_extractors_for_one_kind() -> None:
    with pytest.raises(ValueError, match="two extractors"):
        ExtractorTable([FakeExtractor(), FakeExtractor()])
    assert ExtractorTable([FakeExtractor()]).kinds == {InputKind.APK, InputKind.APK_SET}


def _write(path: Path, data: bytes) -> Path:
    path.write_bytes(data)
    return path


def _empty_dir(path: Path) -> Path:
    path.mkdir()
    return path
