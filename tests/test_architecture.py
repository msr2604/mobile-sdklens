"""The module boundaries, enforced. See docs/design.md, Architecture.

Each module may import only the modules listed for it:

    cli -> anything
    reports.* -> core
    platforms.* / frameworks.* / inputs.* -> core   (frameworks never import platforms;
                                                     platforms never import each other)
    core -> registry
    registry -> nothing else in sdklens

The registry's record types (`Sdk`, `Fact`, `Country`...) that findings carry are part of the
core's interface: `sdklens.core` re-exports them, and reports use them from there. That is
allowed and intended; importing `sdklens.registry` from a report is not.

Imports made at run time count too: `importlib.import_module("sdklens.x")`, `__import__`,
and `sys.modules["sdklens.x"]` with a literal name are checked like `import` statements, and
any of them with a name that is not a literal string is refused outside the command line
(it could reach any module).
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
    "api": {
        "sdklens",
        "core",
        "registry",
        "platforms.android",
        "platforms.ios",
        "frameworks.flutter",
        "frameworks.react_native",
        "inputs.binary",
        "inputs.source",
        "reports.origin",
        "reports.kids",
        "reports.scan",
    },
    "registry": {"registry"},
    "core": {"core", "registry"},
    "platforms": {"core"},
    "platforms.android": {"platforms.android", "platforms", "core"},
    "platforms.ios": {"platforms.ios", "platforms", "core"},
    "frameworks": {"core"},
    "frameworks.flutter": {"frameworks.flutter", "core"},
    "frameworks.react_native": {"frameworks.react_native", "core"},
    "inputs": {"core"},
    "inputs.binary": {"inputs.binary", "core"},
    "inputs.source": {"inputs.source", "core"},
    "reports": {"core"},
    "reports.common": {"reports.common", "core"},  # Markdown escaping and shared wording
    "reports.origin": {"reports.origin", "reports.common", "core"},
    "reports.kids": {"reports.kids", "reports.common", "core"},
    # The scan's output places the origin and kids reports and reads their typed results.
    "reports.scan": {"reports.scan", "reports.origin", "reports.kids", "reports.common", "core"},
}


def module_of(dotted: str) -> str:
    """The boundary module a dotted name belongs to: `sdklens.platforms.ios.x` -> platforms.ios."""
    parts = dotted.split(".")
    if parts[0] == "sdklens":
        parts = parts[1:]
    if not parts or parts[0].startswith("__"):
        return "sdklens"
    if parts[0] in LAYERED and len(parts) > 1 and not parts[1].startswith("_"):
        return ".".join(parts[:2])  # platforms.ios; but platforms._rts belongs to platforms
    return parts[0]


def module_of_path(path: Path) -> str:
    rel = path.relative_to(SRC).with_suffix("")
    parts = [p for p in rel.parts if p != "__init__"]
    return module_of(".".join(parts)) if parts else "sdklens"


DYNAMIC = "<dynamic import>"  # a run-time import whose module name is not a literal


def _literal(node: ast.expr) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _dynamic(node: ast.AST) -> str | None:
    """The module name of a run-time import (`importlib.import_module(x)`, `import_module(x)`,
    `__import__(x)`, `sys.modules[x]`): the name when it is a literal, DYNAMIC when it is not,
    None when the node is not such an import."""
    target: ast.expr | None = None
    if isinstance(node, ast.Call) and node.args:
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
        if name in ("import_module", "__import__"):
            target = node.args[0]
    elif isinstance(node, ast.Subscript):
        value = node.value
        if isinstance(value, ast.Attribute) and value.attr == "modules":
            target = node.slice
    if target is None:
        return None
    return _literal(target) or DYNAMIC


CORE_INSIDE = "sdklens.core."


def _deep_core(dotted: str) -> str | None:
    """`core.<module>` for an import of a module inside core (`sdklens.core.text`), else None.
    Outside core, only `sdklens.core` itself is the interface."""
    if dotted.startswith(CORE_INSIDE):
        return "core." + dotted.removeprefix(CORE_INSIDE).split(".")[0]
    return None


def imported_modules(source: str, filename: str = "<string>") -> set[str]:
    """The boundary modules a file imports, plus `core.<module>` for each import that goes
    past `sdklens.core` into one of its modules. Relative imports are refused outright."""
    found: set[str] = set()
    names: list[str] = []
    for node in ast.walk(ast.parse(source, filename)):
        dynamic = _dynamic(node)
        if dynamic == DYNAMIC:
            found.add(DYNAMIC)
        elif dynamic is not None and (dynamic == "sdklens" or dynamic.startswith("sdklens.")):
            names.append(dynamic)
        if isinstance(node, ast.ImportFrom):
            if node.level:
                raise AssertionError(f"{filename}: use absolute imports")
            if node.module and (node.module == "sdklens" or node.module.startswith("sdklens.")):
                # `from sdklens.platforms import ios` imports the ios module, so test each name.
                found |= {module_of(f"{node.module}.{alias.name}") for alias in node.names}
                found |= {deep} if (deep := _deep_core(node.module)) else set()
        elif isinstance(node, ast.Import):
            names += [a.name for a in node.names if a.name.startswith("sdklens")]
    found |= {module_of(n) for n in names if n == "sdklens" or n.startswith("sdklens.")}
    found |= {deep for n in names if (deep := _deep_core(n))}
    return found


def violations(module: str, source: str, filename: str = "<string>") -> list[str]:
    """Every import in `source` that `module` is not allowed to make."""
    allowed = ALLOWED[module]
    if "*" in allowed:
        return []
    found = imported_modules(source, filename)
    if module == "core":  # core's own modules import each other
        found = {m for m in found if not m.startswith("core.")}
    return sorted(m for m in found if m not in allowed)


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


READYTOSHIP_ADAPTER = SRC / "platforms" / "_rts.py"


def third_party(source: str, filename: str, package: str) -> list[int]:
    """Line numbers where `source` imports `package` (statically or with a literal name)."""
    lines = []
    for node in ast.walk(ast.parse(source, filename)):
        names: list[str] = []
        if isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module]
        elif isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif (dynamic := _dynamic(node)) is not None:
            names = [dynamic]
        if any(n == package or n.startswith(package + ".") for n in names):
            lines.append(getattr(node, "lineno", 0))
    return lines


def test_only_the_adapter_imports_readytoship() -> None:
    for path in sorted(SRC.rglob("*.py")):
        if path == READYTOSHIP_ADAPTER:
            continue
        found = third_party(path.read_text(encoding="utf-8"), str(path), "readytoship")
        assert not found, f"{path.relative_to(SRC)}:{found}: use sdklens.platforms._rts"
    assert third_party(READYTOSHIP_ADAPTER.read_text(encoding="utf-8"), "", "readytoship")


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
        # run-time imports
        ("platforms.android", 'import importlib\nimportlib.import_module("sdklens.platforms.ios")'),
        ("frameworks.flutter", '__import__("sdklens.platforms.android.dex")\n'),
        ("reports.kids", 'import sys\nsys.modules["sdklens.registry"]\n'),
        ("core", "import importlib\nname = 'x'\nimportlib.import_module(name)\n"),
        # past core's interface into one of its modules
        ("reports.kids", "from sdklens.core.evidence import Finding\n"),
        ("platforms.android", "import sdklens.core.text\n"),
        ("api", 'import importlib\nimportlib.import_module("sdklens.core.compare")\n'),
    ],
)
def test_checker_catches_planted_bad_import(module: str, source: str) -> None:
    assert violations(module, source), f"{module} should not be allowed: {source!r}"


@pytest.mark.parametrize(
    ("module", "source"),
    [
        ("platforms.android", "from sdklens.core import Signal\n"),
        ("platforms.android", "from sdklens.platforms.android.dex import read\n"),
        ("core", "from sdklens.registry.schema import Sdk\n"),
        ("core", "from sdklens.core.evidence import Signal\n"),
        ("reports.kids", "from sdklens.core import run\n"),
        ("cli", "from sdklens.platforms.ios import x\nfrom sdklens.reports import origin\n"),
        ("registry", "import tomllib\nfrom sdklens.registry.schema import Fact\n"),
        ("reports.kids", "from sdklens.core import CountryList, Country, Sdk\n"),
        ("core", "from importlib import resources\nresources.files('sdklens.core')\n"),
    ],
)
def test_checker_allows_good_imports(module: str, source: str) -> None:
    assert violations(module, source) == []


def test_checker_refuses_relative_imports() -> None:
    with pytest.raises(AssertionError, match="absolute imports"):
        violations("core", "from . import evidence\n")
