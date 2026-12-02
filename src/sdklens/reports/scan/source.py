"""The `source` and `comparison` parts of the scan output (`--source`, `--gradle-deps`).
docs/output-schema.md describes every field."""

from __future__ import annotations

from collections import Counter
from typing import Any

from sdklens.core import ScanResult, Signal
from sdklens.core.compare import EXPLANATIONS, SOURCE_LIMITS
from sdklens.core.source import ComparedSdk, Comparison, Dependency, Presence, SourceResult
from sdklens.core.text import cell, code, md

MARKDOWN_ROWS = 40


def _signal(signal: Signal) -> dict[str, Any]:
    return {
        "kind": signal.kind.value,
        "value": signal.value,
        "location": signal.location,
        "detail": signal.detail,
    }


def _dependency(dep: Dependency) -> dict[str, Any]:
    return {
        "ecosystem": dep.ecosystem.value,
        "name": dep.name,
        "version": dep.version,
        "location": dep.location,
        "how": dep.how,
        "scope": dep.scope.value,
        "ships": dep.ships,
        "locked": dep.locked,
        "configuration": dep.configuration,
        "direct": dep.direct,
        "flavor": dep.flavor,
        "platform": dep.platform,
        "conditional": dep.conditional,
    }


def dependency_counts(source: SourceResult) -> dict[str, int]:
    """Distinct package names per ecosystem."""
    unique = {(d.ecosystem.value, d.name) for d in source.signals.dependencies}
    return dict(sorted(Counter(e for e, _ in unique).items()))


def source_dict(source: SourceResult | None) -> dict[str, Any] | None:
    if source is None:
        return None
    signals = source.signals
    return {
        "root": signals.root,
        "app_id": signals.app_id,
        "version_name": signals.version_name,
        "platform": signals.platform,
        "files": [{"path": f.path, "kind": f.kind, "entries": f.entries} for f in signals.files],
        "dependency_counts": dependency_counts(source),
        "dependencies": [_dependency(d) for d in signals.dependencies],
        "sdks": [
            {
                "sdk_id": item.sdk_id,
                "name": item.sdk.name,
                "category": item.sdk.category,
                "version": item.version,
                "version_source": item.version_source,
                "ships": item.ships,
                "platforms": list(item.platforms),
                "hints": list(item.hints),
                "evidence": [_signal(s) for s in item.evidence],
            }
            for item in source.sdks
        ],
        "code_settings": [
            {"sdk_id": h.sdk_id, "key": h.key, "location": h.location, "value": h.value}
            for h in signals.code_hits
        ],
        "vendored": list(signals.vendored),
        "unreadable": list(signals.unreadable),
        "notes": list(signals.notes),
        "stats": dict(signals.stats),
        "limits": SOURCE_LIMITS,
    }


def _compared(item: ComparedSdk) -> dict[str, Any]:
    return {
        "sdk_id": item.sdk_id,
        "name": item.name,
        "category": item.category,
        "presence": item.presence.value,
        "build_version": item.build_version,
        "source_version": item.source_version,
        "version_mismatch": item.version_mismatch,
        "source_ships": item.source_ships,
        "hints": list(item.hints),
    }


def comparison_dict(comparison: Comparison | None) -> dict[str, Any] | None:
    if comparison is None:
        return None
    only_source = comparison.where(Presence.ONLY_IN_SOURCE)
    return {
        "summary": {
            "both": len(comparison.where(Presence.BOTH)),
            "only_in_source": len(only_source),
            "only_in_source_expected_in_build": sum(1 for c in only_source if c.source_ships),
            "only_in_build": len(comparison.where(Presence.ONLY_IN_BUILD)),
            "version_mismatches": len(comparison.version_mismatches),
        },
        "explanations": dict(EXPLANATIONS),
        "sdks": [_compared(c) for c in comparison.sdks],
    }


# --- Markdown -------------------------------------------------------------------------------


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    """A table of already-escaped cells."""
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(cell(c) for c in row) + " |" for row in rows]
    return lines + [""]


def _comparison_markdown(comparison: Comparison) -> list[str]:
    out = ["## Source compared with the app", ""]
    sections = (
        (Presence.BOTH, "In both"),
        (Presence.ONLY_IN_SOURCE, "Only in the source: declared, not found in the app"),
        (Presence.ONLY_IN_BUILD, "Only in the app: found, not declared in the source"),
    )
    for presence, title in sections:
        items = comparison.where(presence)
        out += [f"### {title} ({len(items)})", "", EXPLANATIONS[presence.value], ""]
        if not items:
            out += ["None.", ""]
            continue
        rows: list[list[str]] = []
        for c in items:
            ships = {True: "yes", False: "no", None: "-"}[c.source_ships]
            rows.append(
                [
                    f"{md(c.name)} ({code(c.sdk_id)})",
                    md(c.build_version or "-"),
                    md(c.source_version or "-"),
                    ships,
                    md("; ".join(c.hints) or "-"),
                ]
            )
        out += _table(
            ["SDK", "Version in app", "Version in source", "Declared to ship", "Why, maybe"], rows
        )
    mismatches = comparison.version_mismatches
    if mismatches:
        out += ["### Version differences", "", EXPLANATIONS["version_mismatch"], ""]
        out += [
            f"- {md(c.name)}: app {md(c.build_version)}, source {md(c.source_version)}"
            for c in mismatches
        ] + [""]
    return out


def source_markdown(result: ScanResult) -> list[str]:
    source = result.source
    if source is None:
        return []
    signals = source.signals
    out = ["## Source", "", f"> {SOURCE_LIMITS}", ""]
    counts = dependency_counts(source)
    out.append(
        f"- Read {len(signals.files)} dependency file(s) in {code(signals.root)}: "
        + (", ".join(f"{n} {e}" for e, n in counts.items()) or "no dependencies")
        + " (distinct package names)"
    )
    kinds = Counter(f.kind for f in signals.files)
    out.append(
        "- Files: " + (", ".join(f"{md(k)} x{n}" for k, n in sorted(kinds.items())) or "none")
    )
    if signals.vendored:
        out.append(
            f"- Library files kept in the project: {len(signals.vendored)} (for example "
            + ", ".join(code(v) for v in signals.vendored[:3])
            + ")"
        )
    out.append("")
    if source.sdks:
        out += ["### SDKs the source declares", ""]
        out += _table(
            ["SDK", "Version", "Ships", "Platforms", "Declared in", "Notes"],
            [
                [
                    f"{md(s.sdk.name)} ({code(s.sdk_id)})",
                    md(s.version or "-"),
                    "yes" if s.ships else "no",
                    md(", ".join(s.platforms)),
                    md(", ".join(dict.fromkeys(e.location for e in s.evidence[:3]))),
                    md("; ".join(s.hints) or "-"),
                ]
                for s in source.sdks[:MARKDOWN_ROWS]
            ],
        )
    else:
        out += ["No SDK from the registry is declared in the files read.", ""]
    if signals.code_hits:
        out += ["### Settings calls found in the code", ""]
        out += [
            f"- {code(h.key)} ({md(h.sdk_id)}) in {code(h.location)}"
            + (f": value {code(h.value)}" if h.value else ": value not a literal")
            for h in signals.code_hits[:MARKDOWN_ROWS]
        ] + [""]
    if result.comparison is not None:
        out += _comparison_markdown(result.comparison)
    return out
