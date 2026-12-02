from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from sdklens import __version__
from sdklens.cli import main


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"sdklens {__version__}"


def test_scan_is_not_implemented(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["scan", "app.apk"]) == 2
    assert "not implemented yet (phase 1)" in capsys.readouterr().err


def test_registry_validate_passes_on_repo_registry(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["registry", "validate"]) == 0
    assert "0 error(s)" in capsys.readouterr().out


def test_registry_validate_fails_on_bad_registry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["registry", "validate", "--registry", str(tmp_path)]) == 1
    assert "error" in capsys.readouterr().err


def test_python_dash_m_registry() -> None:
    done = subprocess.run(
        [sys.executable, "-m", "sdklens.registry", "validate"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
