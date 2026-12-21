"""CycloneDX 1.6 JSON output: a software bill of materials (SBOM) for one app.

Built from the JSON output, so it shows exactly what the JSON shows. The app is
`metadata.component`, with the SHA-256 of each scanned file. Each SDK found is a `library`
component. Its `manufacturer` is the owner company the registry records, with the country of
its headquarters (else of incorporation) when one is recorded. The parent companies, the
origin status, any US list entry and the detection confidence are `properties` named
`sdklens:*`.

An SBOM lists what was found, not everything inside the app: SDKs that are not in the registry
are not components, and a component's owner is the registry's sourced fact, not the vendor's
own declaration. The `sdklens:coverage` property on the app says when the scan was incomplete.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

SPEC_VERSION = "1.6"
SCHEMA = "http://cyclonedx.org/schema/bom-1.6.schema.json"
INFORMATION_URI = "https://github.com/msr2604/mobile-sdklens"
# CycloneDX identity confidence is 0..1; these stand for sdklens's three levels.
CONFIDENCE = {"low": 0.3, "medium": 0.6, "high": 0.9}
COUNTRY_RULES = ("owner_hq", "owner_incorporation")


def _prop(name: str, value: Any) -> dict[str, str] | None:
    if value in (None, "", [], ()):
        return None
    if isinstance(value, (list, tuple)):
        value = ", ".join(str(v) for v in value)
    return {"name": f"sdklens:{name}", "value": str(value)}


def _props(*pairs: tuple[str, Any]) -> list[dict[str, str]]:
    return [p for p in (_prop(n, v) for n, v in pairs) if p is not None]


def _owner_country(origin: dict[str, Any] | None) -> str | None:
    """The owner's headquarters country, else its country of incorporation, when exactly one
    is recorded (two disputed countries are left to the properties)."""
    if not origin:
        return None
    rules = {r.get("rule"): r for r in origin.get("rules", [])}
    for name in COUNTRY_RULES:
        codes = [c.get("code") for c in (rules.get(name) or {}).get("countries", [])]
        codes = [c for c in codes if c]
        if len(codes) == 1:
            return str(codes[0])
    return None


def _component(finding: dict[str, Any], origin: dict[str, Any] | None) -> dict[str, Any]:
    ownership = finding.get("ownership") or {}
    owners = ownership.get("owners") or []
    component: dict[str, Any] = {
        "type": "library",
        "bom-ref": f"sdklens:{finding['sdk_id']}",
        "name": finding["name"],
    }
    if finding.get("version"):
        component["version"] = str(finding["version"])
    if len(owners) == 1:
        manufacturer: dict[str, Any] = {"name": owners[0]}
        country = _owner_country(origin)
        if country:
            manufacturer["address"] = {"country": country}
        component["manufacturer"] = manufacturer
    component["evidence"] = {
        "identity": [
            {
                "field": "name",
                "confidence": CONFIDENCE.get(finding.get("confidence", ""), 0.0),
                "methods": [
                    {
                        "technique": "binary-analysis",
                        "confidence": CONFIDENCE.get(finding.get("confidence", ""), 0.0),
                        "value": str(ev.get("value", "")),
                    }
                    for ev in (finding.get("evidence") or [])[:5]
                ]
                or [{"technique": "other", "confidence": 0.0}],
            }
        ]
    }
    us_lists = [
        f"{m.get('entity')}: {', '.join(m.get('lists') or [])}"
        for m in (origin or {}).get("us_lists") or []
    ]
    component["properties"] = _props(
        ("sdk_id", finding["sdk_id"]),
        ("category", finding.get("category")),
        ("confidence", finding.get("confidence")),
        ("detection", finding.get("detection")),
        ("owners", owners if len(owners) != 1 else None),
        ("ultimate_parents", ownership.get("ultimate_parents")),
        ("countries", ownership.get("countries")),
        ("sources_disagree", "true" if ownership.get("sources_disagree") else None),
        ("origin_status", (origin or {}).get("status")),
        ("origin_status_text", (origin or {}).get("status_short")),
        ("us_lists", [x for x in us_lists if x]),
    )
    return component


def render_cyclonedx(document: dict[str, Any]) -> str:
    """The CycloneDX 1.6 JSON text for one scan, from its sdklens JSON document."""
    app = document.get("app") or {}
    run = document.get("run") or {}
    tool = document.get("tool") or {}
    origin_by_id = {
        s["sdk_id"]: s
        for s in ((document.get("reports") or {}).get("origin") or {}).get("sdks", [])
    }
    inputs = run.get("inputs") or []
    hashes = [{"alg": "SHA-256", "content": i["sha256"]} for i in inputs if i.get("sha256")]
    app_component: dict[str, Any] = {
        "type": "application",
        "bom-ref": "app",
        "name": app.get("id") or (app.get("files") or ["app"])[0],
    }
    if app.get("version_name"):
        app_component["version"] = str(app["version_name"])
    if hashes:
        app_component["hashes"] = hashes
    summary = document.get("summary") or {}
    app_component["properties"] = _props(
        ("platform", app.get("platform")),
        ("input_kind", app.get("input_kind")),
        ("files", [i.get("name") for i in inputs]),
        (
            "coverage",
            "incomplete" if app.get("partial") or run.get("status") != "complete" else None,
        ),
        ("sdks_found", summary.get("sdks") if isinstance(summary, dict) else None),
    )
    components = [
        _component(f, origin_by_id.get(f["sdk_id"])) for f in document.get("findings") or []
    ]
    bom: dict[str, Any] = {
        "$schema": SCHEMA,
        "bomFormat": "CycloneDX",
        "specVersion": SPEC_VERSION,
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "version": 1,
        "metadata": {
            "timestamp": run.get("started_at"),
            "tools": {
                "components": [
                    {
                        "type": "application",
                        "name": "sdklens",
                        "version": str(tool.get("version", "")),
                        "externalReferences": [{"type": "website", "url": INFORMATION_URI}],
                    }
                ]
            },
            "component": app_component,
            "properties": _props(
                ("registry_version", run.get("registry_version")),
                ("registry_content_hash", run.get("registry_content_hash")),
                ("note", "Owners and countries are sourced registry facts, not legal advice."),
            ),
        },
        "components": components,
        "dependencies": [
            {"ref": "app", "dependsOn": [c["bom-ref"] for c in components]},
        ],
    }
    if not bom["metadata"]["timestamp"]:
        del bom["metadata"]["timestamp"]
    return json.dumps(bom, indent=2, ensure_ascii=False) + "\n"
