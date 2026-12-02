"""Scan options: from command-line flags, then a `sdklens.toml` config file, then defaults.

The config file is found with `--config PATH`, else `sdklens.toml` in the current folder, else
`sdklens.toml` next to the first scanned path. docs/configuration.md describes every key.
"""

from __future__ import annotations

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
KEYS = (
    "reports",
    "formats",
    "min_confidence",
    "registry",
    "country_lists",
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
    source: Path | None = None  # the project folder to read as source (--source)
    gradle_deps: Path | None = None  # a saved `gradlew dependencies` report (--gradle-deps)


def split_list(text: str) -> list[str]:
    """`origin, kids` -> ["origin", "kids"]."""
    return [part.strip() for part in text.split(",") if part.strip()]


def find_config(explicit: Path | None, scanned: Sequence[Path], cwd: Path) -> Path | None:
    if explicit is not None:
        if not explicit.is_file():
            raise ConfigError(f"config file not found: {explicit}")
        return explicit
    candidates = [cwd / CONFIG_NAME]
    if scanned:
        candidates.append(scanned[0].resolve().parent / CONFIG_NAME)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _string_list(path: Path, key: str, value: Any) -> list[str]:
    if isinstance(value, str):
        return split_list(value)
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return [v.strip() for v in value]
    raise ConfigError(f"{path}: `{key}` must be a list of strings")


def read_config(path: Path) -> dict[str, Any]:
    """The config file's values, checked for unknown keys and types (not yet for values)."""
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: not valid TOML: {e}") from e
    except OSError as e:
        raise ConfigError(f"cannot read {path}: {e.strerror or e}") from e
    unknown = sorted(set(data) - set(KEYS))
    if unknown:
        raise ConfigError(
            f"{path}: unknown key(s) {', '.join(unknown)}; known keys: {', '.join(KEYS)}"
        )
    out: dict[str, Any] = {}
    for key in ("reports", "formats", "country_lists"):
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


def resolve(
    flags: Mapping[str, Any],
    report_names: Sequence[str],
    scanned: Sequence[Path],
    cwd: Path,
) -> Options:
    """Flags (None when not given) win over the config file, which wins over defaults."""
    config_path = find_config(flags.get("config"), scanned, cwd)
    config = read_config(config_path) if config_path else {}

    def pick(key: str, default: Any) -> tuple[Any, str]:
        if flags.get(key) is not None:
            return flags[key], "--" + key.replace("_", "-")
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
    registry, _ = pick("registry", None)
    source, _ = pick("source", None)
    gradle_deps, _ = pick("gradle_deps", None)
    return Options(
        reports=tuple(reports),
        formats=tuple(formats),
        min_confidence=Confidence(level),
        registry=registry,
        country_lists=tuple(dict.fromkeys(LIST_ALIASES.get(x, x) for x in lists)),
        config=config_path,
        source=source,
        gradle_deps=gradle_deps,
    )
