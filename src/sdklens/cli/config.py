"""Scan options: from command-line flags, then a `sdklens.toml` config file, then defaults.

The config file is `--config PATH`, else `sdklens.toml` in the current folder. A config file
next to the scanned app or project is never read: whoever supplies the input would control
the registry, the filters and which other files are read. Paths in a config file (`registry`,
`source`, `gradle_deps`) are relative to the config file. docs/configuration.md describes
every key.
"""

from __future__ import annotations

import hashlib
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sdklens.core import Confidence

CONFIG_NAME = "sdklens.toml"
FORMATS = ("json", "markdown", "sarif")
EXTENSIONS = {"json": ".json", "markdown": ".md", "sarif": ".sarif"}
MIN_CONFIDENCE = ("low", "medium", "high")
# Short names users write for the registry's country lists (registry/countries.toml ids).
LIST_ALIASES = {"doj": "doj_28cfr202_601", "padfa": "padfa"}
# Short names for the US government lists that name companies (registry us_lists.toml ids).
# Default: every such list the registry has.
US_LIST_ALIASES = {
    "entity_list": "bis_entity_list",
    "fcc": "fcc_covered_list",
    "sdn": "ofac_sdn",
    "non_sdn": "ofac_non_sdn",
}
KEYS = (
    "reports",
    "formats",
    "min_confidence",
    "registry",
    "country_lists",
    "us_lists",
    "source",
    "gradle_deps",
)


class ConfigError(Exception):
    """A bad option or config file. The message is shown to the user; the exit code is 2."""


@dataclass(frozen=True, slots=True)
class Options:
    reports: tuple[str, ...]
    formats: tuple[str, ...]
    min_confidence: Confidence
    registry: Path | None  # None: the default registry
    country_lists: tuple[str, ...]  # registry list ids, aliases resolved
    config: Path | None  # the config file used, if any
    # US government list ids, aliases resolved; None: every list the registry has.
    us_lists: tuple[str, ...] | None = None
    source: Path | None = None  # the project folder to read as source (--source)
    gradle_deps: Path | None = None  # a saved `gradlew dependencies` report (--gradle-deps)
    config_sha256: str | None = None  # of the config file's bytes, for the run manifest
    # What the config file set that changes which files are read, in plain words, for stderr:
    # ("registry", path), ("source", path), ("gradle_deps", path).
    from_config: tuple[tuple[str, Path], ...] = ()
    config_found: bool = False  # True when the config was found in the current folder


def split_list(text: str) -> list[str]:
    """`origin, kids` -> ["origin", "kids"]."""
    return [part.strip() for part in text.split(",") if part.strip()]


def _inside_input(cwd: Path, inputs: Sequence[Path]) -> bool:
    """True when the current folder is a scanned folder or inside one."""
    here = cwd.resolve()
    for item in inputs:
        try:
            folder = item.resolve()
        except OSError:
            continue
        if folder.is_dir() and (here == folder or folder in here.parents):
            return True
    return False


def find_config(explicit: Path | None, cwd: Path, inputs: Sequence[Path] = ()) -> Path | None:
    """`--config`, else `sdklens.toml` in the current folder, else none. Never a file inside
    a folder being scanned: `sdklens scan .` in a project does not read the project's own
    `sdklens.toml` unless `--config` names it."""
    if explicit is not None:
        if not explicit.is_file():
            raise ConfigError(f"config file not found (or not a regular file): {explicit}")
        return explicit
    candidate = cwd / CONFIG_NAME
    if not candidate.is_file() or _inside_input(cwd, inputs):
        return None
    return candidate


def _string_list(path: Path, key: str, value: Any) -> list[str]:
    if isinstance(value, str):
        return split_list(value)
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return [v.strip() for v in value]
    raise ConfigError(f"{path}: `{key}` must be a list of strings")


MAX_CONFIG = 1 << 20  # a config file is a few lines


def read_config(path: Path) -> dict[str, Any]:
    """The config file's values, checked for unknown keys and types (not yet for values)."""
    data = _load_toml(path, _config_bytes(path))
    return _values(path, data)


def _config_bytes(path: Path) -> bytes:
    try:
        with path.open("rb") as handle:
            raw = handle.read(MAX_CONFIG + 1)
    except OSError as e:
        raise ConfigError(f"cannot read {path}: {e.strerror or e}") from e
    if len(raw) > MAX_CONFIG:
        raise ConfigError(f"{path}: larger than {MAX_CONFIG >> 10} KiB; not a config file")
    return raw


def _load_toml(path: Path, raw: bytes) -> dict[str, Any]:
    try:
        return tomllib.loads(raw.decode("utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: not valid TOML: {e}") from e
    except UnicodeDecodeError as e:
        raise ConfigError(f"{path}: not UTF-8 text") from e
    except RecursionError:
        raise ConfigError(f"{path}: nested too deeply to be a config file") from None
    except ValueError as e:
        raise ConfigError(f"{path}: not valid TOML: {e}") from e


def _values(path: Path, data: dict[str, Any]) -> dict[str, Any]:
    unknown = sorted(set(data) - set(KEYS))
    if unknown:
        raise ConfigError(
            f"{path}: unknown key(s) {', '.join(unknown)}; known keys: {', '.join(KEYS)}"
        )
    out: dict[str, Any] = {}
    for key in ("reports", "formats", "country_lists", "us_lists"):
        if key in data:
            out[key] = _string_list(path, key, data[key])
    if "min_confidence" in data:
        if not isinstance(data["min_confidence"], str):
            raise ConfigError(f"{path}: `min_confidence` must be a string")
        out["min_confidence"] = data["min_confidence"]
    for key in ("registry", "source", "gradle_deps"):
        if key in data:
            if not isinstance(data[key], str):
                raise ConfigError(f"{path}: `{key}` must be a path string")
            out[key] = (path.parent / data[key]).resolve()
    return out


def _check(where: str, key: str, values: Sequence[str], allowed: Sequence[str]) -> None:
    bad = [v for v in values if v not in allowed]
    if bad:
        raise ConfigError(
            f"{where}: unknown {key} {', '.join(bad)}; choose from {', '.join(allowed)}"
        )


def config_registry(config_flag: Path | None, cwd: Path) -> Path | None:
    """The registry folder a config file sets (the one `resolve` would use), if any."""
    path = find_config(config_flag, cwd)
    if path is None:
        return None
    value = _values(path, _load_toml(path, _config_bytes(path))).get("registry")
    return value if isinstance(value, Path) else None


def resolve(
    flags: Mapping[str, Any],
    report_names: Sequence[str],
    cwd: Path,
    inputs: Sequence[Path] = (),
) -> Options:
    """Flags (None when not given) win over the config file, which wins over defaults.
    `inputs` are the paths being scanned (see `find_config`)."""
    config_path = find_config(flags.get("config"), cwd, inputs)
    config: dict[str, Any] = {}
    digest = None
    if config_path is not None:
        raw = _config_bytes(config_path)
        digest = hashlib.sha256(raw).hexdigest()
        config = _values(config_path, _load_toml(config_path, raw))

    # The flag a user types, where its name differs from the option's key.
    flag_names = {"formats": "--format"}

    def pick(key: str, default: Any) -> tuple[Any, str]:
        if flags.get(key) is not None:
            return flags[key], flag_names.get(key, "--" + key.replace("_", "-"))
        if key in config:
            return config[key], str(config_path)
        return default, "default"

    reports, where = pick("reports", list(report_names))
    reports = list(dict.fromkeys(reports))
    _check(where, "report", reports, report_names)
    formats, where = pick("formats", ["json"])
    formats = list(dict.fromkeys(formats))
    if not formats:
        raise ConfigError(f"{where}: give at least one format")
    _check(where, "format", formats, FORMATS)
    level, where = pick("min_confidence", "low")
    _check(where, "min_confidence", [level], MIN_CONFIDENCE)
    lists, _ = pick("country_lists", list(LIST_ALIASES))
    us_lists, _ = pick("us_lists", None)
    registry, _ = pick("registry", None)
    source, _ = pick("source", None)
    gradle_deps, _ = pick("gradle_deps", None)
    from_config = tuple(
        (key, config[key])
        for key in ("registry", "source", "gradle_deps")
        if key in config and flags.get(key) is None
    )
    return Options(
        reports=tuple(reports),
        formats=tuple(formats),
        min_confidence=Confidence(level),
        registry=registry,
        country_lists=tuple(dict.fromkeys(LIST_ALIASES.get(x, x) for x in lists)),
        us_lists=None
        if us_lists is None
        else tuple(dict.fromkeys(US_LIST_ALIASES.get(x, x) for x in us_lists)),
        config=config_path,
        source=source,
        gradle_deps=gradle_deps,
        config_sha256=digest,
        from_config=from_config,
        config_found=config_path is not None and flags.get("config") is None,
    )
