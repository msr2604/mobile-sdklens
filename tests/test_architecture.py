"""The module boundaries, enforced. See REQUIREMENTS.md section 9.

Each module may import only the modules listed for it:

    cli -> anything
    reports.* -> core
    platforms.* / frameworks.* / inputs.* -> core   (frameworks never import platforms;
                                                     platforms never import each other)
    core -> registry
    registry -> nothing else in sdklens
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).parent.parent / "src" / "sdklens"

# Packages whose subpackages are separate modules (platforms.android, reports.kids, ...).
LAYERED = {"platforms", "frameworks", "inputs", "reports"}

# module -> sdklens modules it may import ("sdklens" is the root package, for __version__)
ALLOWED: dict[str, set[str]] = {
    "sdklens": {"cli"},
    "cli": {"*"},
    "registry": {"registry"},
    "core": {"core", "registry"},
    "platforms": {"core"},
    "platforms.android": {"platforms.android", "core"},
    "platforms.ios": {"platforms.ios", "core"},
    "frameworks": {"core"},
    "frameworks.flutter": {"frameworks.flutter", "core"},
    "frameworks.react_native": {"frameworks.react_native", "core"},
    "frameworks.hybrid": {"frameworks.hybrid", "core"},
    "inputs": {"core"},
    "inputs.binary": {"inputs.binary", "core"},
    "inputs.source": {"inputs.source", "core"},
    "reports": {"core"},
    "reports.origin": {"reports.origin", "core"},
    "reports.kids": {"reports.kids", "core"},
    "reports.scan": {"reports.scan", "core"},
}


def module_of(dotted: str) -> str:
    """The boundary module a dotted name belongs to: `sdklens.platforms.ios.x` -> platforms.ios."""
    parts = dotted.split(".")
    if parts[0] == "sdklens":
        parts = parts[1:]
    if not parts or parts[0].startswith("__"):
        return "sdklens"
    if parts[0] in LAYERED and len(parts) > 1:
        return ".".join(parts[:2])
    return parts[0]


def module_of_path(path: Path) -> str:
    rel = path.relative_to(SRC).with_suffix("")
    parts = [p for p in rel.parts if p != "__init__"]
    return module_of(".".join(parts)) if parts else "sdklens"


def imported_modules(source: str, filename: str = "<string>") -> set[str]:
    """The boundary modules a file imports. Relative imports are refused outright."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source, filename)):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                raise AssertionError(f"{filename}: use absolute imports")
            if node.module and (node.module == "sdklens" or node.module.startswith("sdklens.")):
                # `from sdklens.platforms import ios` imports the ios module, so test each name.
                found |= {module_of(f"{node.module}.{alias.name}") for alias in node.names}
        elif isinstance(node, ast.Import):
            found |= {
                module_of(a.name)
                for a in node.names
                if a.name == "sdklens" or a.name.startswith("sdklens.")
            }
    return found


def violations(module: str, source: str, filename: str = "<string>") -> list[str]:
    """Every import in `source` that `module` is not allowed to make."""
    allowed = ALLOWED[module]
    if "*" in allowed:
        return []
    return sorted(m for m in imported_modules(source, filename) if m not in allowed)


@pytest.mark.parametrize("path", sorted(SRC.rglob("*.py")), ids=lambda p: str(p.relative_to(SRC)))
def test_imports_stay_inside_allowed_modules(path: Path) -> None:
    module = module_of_path(path)
    assert module in ALLOWED, f"{path.relative_to(SRC)}: module {module} has no boundary rule"
    bad = violations(module, path.read_text(encoding="utf-8"), str(path))
    assert not bad, f"{path.relative_to(SRC)} ({module}) imports {bad}"


def test_every_layered_package_on_disk_has_a_rule() -> None:
    for layer in LAYERED:
        for child in (SRC / layer).iterdir():
            if child.is_dir() and (child / "__init__.py").exists():
                assert f"{layer}.{child.name}" in ALLOWED


# The checker itself must catch bad imports, or the test above could pass on anything.


@pytest.mark.parametrize(
    ("module", "source"),
    [
        ("platforms.android", "from sdklens.platforms.ios import loader\n"),
        ("platforms.android", "from sdklens.platforms import ios\n"),
        ("platforms.ios", "import sdklens.platforms.android.dex\n"),
        ("frameworks.flutter", "from sdklens.platforms.android import Dex\n"),
        ("frameworks.react_native", "from sdklens.frameworks.flutter import x\n"),
        ("inputs.binary", "from sdklens.platforms.android import open_apk\n"),
        ("reports.kids", "from sdklens.registry import load\n"),
        ("reports.origin", "from sdklens.reports.kids import build\n"),
        ("core", "from sdklens.reports.origin import render\n"),
        ("core", "from sdklens.cli import main\n"),
        ("registry", "from sdklens.core import Signal\n"),
        ("registry", "def f() -> None:\n    import sdklens.core.evidence\n"),
    ],
)
def test_checker_catches_planted_bad_import(module: str, source: str) -> None:
    assert violations(module, source), f"{module} should not be allowed: {source!r}"


@pytest.mark.parametrize(
    ("module", "source"),
    [
        ("platforms.android", "from sdklens.core import Signal\n"),
        ("platforms.android", "from sdklens.platforms.android.dex import read\n"),
        ("reports.kids", "from sdklens.core.evidence import Finding\n"),
        ("core", "from sdklens.registry.schema import Sdk\n"),
        ("cli", "from sdklens.platforms.ios import x\nfrom sdklens.reports import origin\n"),
        ("registry", "import tomllib\nfrom sdklens.registry.schema import Fact\n"),
    ],
)
def test_checker_allows_good_imports(module: str, source: str) -> None:
    assert violations(module, source) == []


def test_checker_refuses_relative_imports() -> None:
    with pytest.raises(AssertionError, match="absolute imports"):
        violations("core", "from . import evidence\n")
