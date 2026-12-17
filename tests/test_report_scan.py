"""The scan output as people and programs read it: the executive summary and next steps, the
layout and length of the Markdown, "possible" for weak-only matches, the JSON summary and
ownership view, and escaping of attacker-controlled strings (security review M5)."""

from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path

import pytest

from helpers import apk, dex, manifest_tree
from report_helpers import context, scan_result
from sdklens.cli import main
from sdklens.core import Confidence, PackageRoot
from sdklens.core.text import escape_controls, json_safe, terminal_safe
from sdklens.reports.common import code, md
from sdklens.reports.kids import KidsReport
from sdklens.reports.origin import OriginReport
from sdklens.reports.scan import render_json, render_markdown, to_dict
from sdklens.reports.scan.render import summary_lines

ESC = "\x1b"
# A security review's reproducer: Markdown, HTML, newlines
# and ANSI/OSC escapes in a native library name, a version file and manifest values.
EVIL = (
    f"x`\n\n# INJECTED HEADING\n[click](javascript:alert(1)) <img src=x onerror=alert(1)> "
    f"{ESC}]0;pwned{ESC}\\{ESC}[2J{ESC}[31mRED"
)
BIDI = "evil‮gnp.exe⁦x⁩"
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f؜‎‏‪-‮⁦-⁩]")


def _reports(result: object) -> tuple[object, ...]:
    return (
        OriginReport().build(result, context()),  # type: ignore[arg-type]
        KidsReport().build(result, context()),  # type: ignore[arg-type]
    )


def _markdown(sdks: tuple[str, ...], **kw: object) -> str:
    result = scan_result(sdks, **kw)  # type: ignore[arg-type]
    return render_markdown(result, "test", _reports(result))  # type: ignore[arg-type]


# --- escaping ------------------------------------------------------------------------------


def test_text_helpers() -> None:
    assert escape_controls(f"a\nb{ESC}[2J‮") == "a b\\u001b[2J\\u202e"
    assert md("# h [l](u) <b> a|b `c` *d* _e_") == (
        "\\# h \\[l\\](u) \\<b\\> a\\|b \\`c\\` \\*d\\* \\_e\\_"
    )
    assert code("a`b") == "``a`b``" and code("`x") == "`` `x ``"
    assert json.loads(json_safe(json.dumps("a\x9bb‮c", ensure_ascii=False))) == "a\x9bb‮c"
    assert "\x9b" not in json_safe(json.dumps("\x9b", ensure_ascii=False))
    assert terminal_safe(f"line1\n{ESC}[31mred") == "line1\n\\u001b[31mred"


@pytest.fixture
def inject_apk(tmp_path: Path) -> Path:
    files = {
        "classes.dex": dex(["com.example.app.Main"]),
        f"lib/arm64-v8a/lib{EVIL}.so": b"\x7fELF",
        f"META-INF/{EVIL}.version": f"1.0{ESC}[31m".encode(),
        f"lib/arm64-v8a/lib{BIDI}.so": b"\x7fELF",
    }
    tree = manifest_tree(
        package="com.example.app",
        app_meta={"com.evil.KEY": EVIL},
        components=[("service", "com.evil." + EVIL)],
    )
    return apk(tmp_path / "inject.apk", tree, files)


def test_injected_markdown_is_inert(inject_apk: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["scan", str(inject_apk), "--format", "markdown", "--full"]) == 0
    text = capsys.readouterr().out
    assert not CONTROL.search(text), "control or direction characters reached the output"
    assert "\\u001b" in text and "\\u202e" in text  # shown, not acted on
    lines = text.split("\n")
    assert not any(line.startswith("# INJECTED") for line in lines)
    outside_code = re.sub(r"(`+)(?!`).*?(?<!`)\1(?!`)", "", text)  # code spans are literal
    assert "[click](" not in outside_code and "<img" not in outside_code
    assert "INJECTED HEADING" in text  # the text is kept, as text
    # every code span closes on its own line: the fence is longer than any backtick run
    span = re.compile(r"(`+)(?!`).*?(?<!`)\1(?!`)")
    for line in lines:
        assert not re.findall(r"(?<![`\\])`", span.sub("", line)), line


def test_injected_json_and_sarif_are_escaped(
    inject_apk: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for fmt in ("json", "sarif"):
        assert main(["scan", str(inject_apk), "--format", fmt]) == 0
        raw = capsys.readouterr().out
        assert not CONTROL.search(raw.replace("\n", ""))
        json.loads(raw)  # still valid
    assert main(["scan", str(inject_apk), "--format", "json"]) == 0
    doc = json.loads(capsys.readouterr().out)
    names = [n["name"] for n in doc["unmatched"]["native_libraries"]]
    assert any(BIDI in n for n in names)  # the JSON keeps the exact value


# --- summary, layout, length ---------------------------------------------------------------


def test_executive_summary_and_next_steps() -> None:
    text = _markdown(
        ("jpush", "chartboost", "google_mobile_ads", "sentry"),
        permissions=["android.permission.ACCESS_FINE_LOCATION"],
    )
    summary = text[text.index("## Summary") : text.index("## SDKs")]
    bullets = [line for line in summary.split("\n") if line.startswith("- **")]
    assert 3 <= len(bullets) <= 6
    assert "- **SDKs:** 4 from the registry: 4 found, 0 possible" in summary
    assert "By category: ads 2, crash 1, push 1" in summary
    assert "1 with a country on a chosen list" in summary
    assert "2 parent not recorded" in summary
    assert "sources disagree for 1" in summary
    assert "(unknown, not zero)" not in summary  # AdMob has documented settings
    assert "- **Unreadable parts:** none." in summary
    steps = re.findall(r"^\d+\. (.*)$", summary, re.M)
    assert any(s.startswith("Review the ownership records of JPush") for s in steps)
    assert any("network traffic test" in s for s in steps)
    assert any("vendor contracts" in s for s in steps)
    assert any(s.startswith("Check which server Sentry SDK") for s in steps)
    assert text.index("## Summary") < text.index("## SDKs") < text.index("## Details")


def test_two_sdk_report_is_short_and_has_no_duplicate_sections() -> None:
    text = _markdown(
        ("google_mobile_ads", "sentry"),
        permissions=["android.permission.ACCESS_FINE_LOCATION"],
    )
    assert len(text.splitlines()) <= 132, len(text.splitlines())
    for once in ("## What the app can reach", "Age-signal APIs", "**Fact confidence**"):
        assert text.count(once) <= 1
    assert '"Bulk" means more than' not in text  # no SDK on the DOJ list
    assert "the DOJ thresholds are not shown here" in text
    assert "not a finding that the DOJ rule does not apply" in text and "202.302" in text
    assert text.startswith("# sdklens scan: com.example.app\n\n> **Not legal advice; evidence")
    assert text.count("Not legal advice") == 1


def test_short_report_names_the_sdks_first_and_leaves_the_rule_text_out() -> None:
    result = scan_result(
        ("jpush", "sentry", "google_mobile_ads", "mintegral"),
        permissions=["android.permission.ACCESS_FINE_LOCATION"],
    )
    reports = _reports(result)
    short = render_markdown(result, "test", reports, full=False)  # type: ignore[arg-type]
    full = render_markdown(result, "test", reports)  # type: ignore[arg-type]
    assert len(short.split()) < len(full.split()) / 3
    head = short.split("## What to do next")[0]
    # the first screen names every SDK under a plain status line
    assert "## In short" in head and "**4 SDKs** from other companies found." in head
    assert "🔴 **A country in the owner's or a parent's records is on a chosen list:**" in head
    assert "JPush" in head and "Mintegral" in head and "Sentry" in head and "Google" in head
    assert "(not a clearance)" in head and "not a legal answer" in head
    assert "📊 **Recorded ownership stake to check:**" in head
    # cards only for the SDKs that need a look; the rule text stays in the full report
    cards = short.split("## SDKs to look at")[1].split("## What the app can reach")[0]
    assert "### JPush" in cards and "### Mintegral" in cards and "### Google" not in cards
    assert "## Questions to ask" in short and "28 CFR 202.211(a)" in short
    for only_full in ('"Bulk" means more than', "## Country lists and rules", "- Evidence:"):
        assert only_full in full and only_full not in short
    assert "run the scan with `--full`" in short
    # every report, short or full, opens with the same plain lines
    assert "## In short" in full


def test_short_report_keeps_weak_and_on_device_sdks_out_of_the_red_line() -> None:
    result = scan_result(("jpush", "umeng", "tencent_mmkv"), confidence={"umeng": Confidence.LOW})
    roots = (
        PackageRoot("com.unknown", 900, 3, ("classes.dex",)),
        PackageRoot("org.apache", 800, 3, ("classes.dex",)),  # open source: not in this line
        PackageRoot("com.tiny", 5, 1, ("classes.dex",)),
    )
    result = dataclasses.replace(
        result, unmatched_roots=roots, stats=(("classes", 1000), ("renamed_classes", 400))
    )
    text = render_markdown(result, "test", _reports(result), full=False)  # type: ignore[arg-type]
    (red,) = [line for line in text.splitlines() if line.startswith("- 🔴")]
    assert "JPush" in red and "Umeng" not in red and "MMKV" not in red
    assert any(line.startswith("- ⚪") and "Umeng" in line for line in text.splitlines())
    assert any(line.startswith("- 📱") and "MMKV" in line for line in text.splitlines())
    (largest,) = [line for line in text.splitlines() if line.startswith("- 🧩")]
    assert "`com.unknown` (900)" in largest and "apache" not in largest and "tiny" not in largest
    assert "40% of the code has no readable names" in text


def test_short_report_without_findings_still_says_what_it_cannot_show() -> None:
    result = scan_result(())
    text = render_markdown(result, "test", _reports(result), full=False)  # type: ignore[arg-type]
    assert "**0 SDKs** from other companies found." in text
    assert "SDKs that are not in the registry are not named" in text
    assert "## SDKs to look at" not in text


def test_no_verdict_words_in_the_report_text() -> None:
    text = _markdown(("google_mobile_ads", "sentry", "firebase_analytics"))
    own = re.sub(r"\(<https://[^>]*>\)", "", text)
    assert not re.search(r"\b(unsafe|violation|safe|safer)\b", own, re.I), re.findall(
        r".{30}\b(?:unsafe|violation|safe|safer)\b.{30}", own, re.I
    )


def test_weak_only_findings_are_possible_everywhere() -> None:
    result = scan_result(("jpush",), confidence={"jpush": Confidence.LOW})
    reports = _reports(result)
    text = render_markdown(result, "test", reports)  # type: ignore[arg-type]
    assert "| possible (low) |" in text
    assert "0 found, 1 possible (weak evidence only)" in text
    assert "Detection: **possible**" in text
    doc = to_dict(result, "test", reports)  # type: ignore[arg-type]
    assert doc["findings"][0]["detection"] == "possible"
    assert doc["summary"]["possible"] == 1 and doc["summary"]["found"] == 0


def test_json_summary_and_ownership_view() -> None:
    result = scan_result(("sentry", "jpush"))
    doc = json.loads(render_json(result, "test", _reports(result)))  # type: ignore[arg-type]
    assert doc["schema_version"] == 6
    summary = doc["summary"]
    assert summary["sdks"] == 2 and summary["by_category"] == {"crash": 1, "push": 1}
    assert summary["owner_status"]["listed"] == 1
    assert summary["next_steps"]
    sentry = next(f for f in doc["findings"] if f["sdk_id"] == "sentry")
    owned = sentry["ownership"]
    assert sentry["hosting"] == ["vendor_cloud", "self_hostable"]
    assert owned["hosting_caveat"] is True
    assert [e["name"] for e in owned["entities"]] == ["Functional Software, Inc."]
    assert owned["entities"][0]["gleif_exception"] is None
    assert "country_rules" not in owned  # the origin report's rules carry them
    fact = owned["facts"][0]
    assert {"entity_id", "entity_key", "as_of", "valid_to_approx", "counts"} <= set(fact)
    setting = next(s for s in doc["settings"] if s["key"] == "io.sentry.auto-init")
    assert setting["documented_value"] == "false" and "safe_value" not in setting
    assert "may still start the SDK" in setting["note"]


def test_footer_names_versions_and_hash(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = apk(tmp_path / "a.apk", manifest_tree(), {"classes.dex": dex(["com.example.app.A"])})
    assert main(["scan", str(path), "--format", "markdown"]) == 0
    lines = capsys.readouterr().out.rstrip().split("\n")
    assert "CORRECTIONS.md" in lines[-1] and "registry-correction.yml" in lines[-1]
    last = lines[-3]
    assert re.match(
        r"sdklens \d+\.\d+\.\d+; registry \S+ \(sha256 [0-9a-f]{12}, \d+ SDKs\); scanned "
        r"\d{4}-\d\d-\d\dT",
        last,
    ), last
    assert "not affiliated with or endorsed by any SDK vendor" in last


def test_coverage_is_in_the_summary() -> None:
    result = scan_result(("sentry",))
    shrunk = dataclasses.replace(result, stats=(("classes", 1000), ("renamed_classes", 760)))
    text = render_markdown(shrunk, "test", _reports(shrunk))  # type: ignore[arg-type]
    summary = text[text.index("## Summary") : text.index("### Next steps")]
    assert "Coverage: 76% of classes (760 of 1000)" in summary
    assert to_dict(shrunk, "test")["summary"]["coverage_note"].startswith("76% of classes")


# --- final legal and engineering review fixes -------------------------------------------------


def test_only_child_directed_settings_are_called_child_directed() -> None:
    from sdklens.core import SettingStatus

    result = scan_result(
        ["firebase_analytics", "google_mobile_ads"],
        settings={
            "firebase_analytics_collection_enabled": SettingStatus.SAFE,
            "setAgeRestrictedTreatment": SettingStatus.NOT_SAFE,
        },
    )
    settings = {s["key"]: s for s in to_dict(result, "test")["settings"]}
    firebase = settings["firebase_analytics_collection_enabled"]
    assert firebase["purpose"] == "privacy"
    assert "child" not in firebase["status_text"]
    assert "more protective value per the vendor's docs" in firebase["status_text"]
    admob = settings["setAgeRestrictedTreatment"]
    assert admob["purpose"] == "child_directed"
    assert "the vendor documents for child-directed use" in admob["status_text"]


def test_not_found_setting_states_the_default_when_recorded() -> None:
    from sdklens.core import SettingStatus
    from sdklens.core.result import SettingResult
    from sdklens.registry.schema import Platform, Setting
    from sdklens.reports.common.wording import setting_text

    setting = Setting("Auto log", Platform.ANDROID, "manifest meta-data", "k", "false", "https://x")
    plain = SettingResult("s", setting, SettingStatus.NOT_SET, None, None)
    # never "the default applies" as a fact: the app may set the value in code
    assert setting_text(plain) == (
        "not found in the build; unless the app sets it in code, the SDK's default applies "
        "(default not recorded)"
    )
    known = dataclasses.replace(plain, setting=dataclasses.replace(setting, default_value="true"))
    assert setting_text(known) == (
        "not found in the build; unless the app sets it in code, the SDK's default applies (true)"
    )


def test_owner_cell_puts_each_country_with_its_own_company() -> None:
    result = scan_result(["pangle"])
    reports = [OriginReport().build(result, context())]
    text = render_markdown(result, "test", reports)
    row = next(line for line in text.splitlines() if line.startswith("| Pangle"))
    # the CN entity's country is never shown next to the Singapore company's name
    assert "Bytedance Pte. Ltd. (SG)" in row and "(CN, SG)" not in row


def test_kids_next_steps_name_sdks_without_documented_settings() -> None:
    result = scan_result(["appsflyer", "unity_ads", "firebase_analytics"])
    reports = [KidsReport().build(result, context())]
    steps = to_dict(result, "test", reports)["summary"]["next_steps"]
    step = next(s for s in steps if "registry records none" in s)
    assert "AppsFlyer" in step and "Unity Ads" in step


def test_next_steps_name_every_sdk_up_to_ten() -> None:
    ids = ["mytarget", "vk_sdk", "yandex_appmetrica", "yandex_mobile_ads"]
    result = scan_result(ids)
    reports = [OriginReport().build(result, context())]
    steps = to_dict(result, "test", reports)["summary"]["next_steps"]
    step = next(s for s in steps if s.startswith("Review the ownership records"))
    assert "more" not in step.split("(which company")[0]


def test_sarif_artifact_uris_are_percent_encoded() -> None:
    from sdklens.reports.scan.sarif import uri

    assert uri("sp dir/my app#1.apk") == "sp%20dir/my%20app%231.apk"


# --- SARIF: an empty result list is not a clean bill -----------------------------------------


def _sarif_run(result: object, reports: tuple[object, ...] = (), **kw: object) -> dict[str, object]:
    from sdklens.reports.scan import to_sarif

    doc = to_sarif(result, "test", reports, ["a.apk"], **kw)  # type: ignore[arg-type]
    run: dict[str, object] = doc["runs"][0]
    return run


def _coverage(run: dict[str, object]) -> list[dict[str, object]]:
    results: list[dict[str, object]] = run["results"]  # type: ignore[assignment]
    return [r for r in results if r["ruleId"] == "sdklens/scan/coverage"]


def test_sarif_has_no_coverage_result_when_the_scan_recorded_nothing() -> None:
    run = _sarif_run(scan_result([]))
    assert run["results"] == []
    assert run["tool"]["driver"]["rules"] == []  # type: ignore[index]


def test_sarif_says_when_parts_could_not_be_read() -> None:
    result = dataclasses.replace(
        scan_result([]), unreadable=("Payload/App.app/App: encrypted (FairPlay)",)
    )
    run = _sarif_run(result)
    (note,) = _coverage(run)
    assert note["level"] == "note"
    text = note["message"]["text"]  # type: ignore[index]
    assert text.startswith("This scan is incomplete. 1 part(s) could not be read")
    assert "Payload/App.app/App: encrypted (FairPlay)" in text
    assert "do not show that the app has no third-party SDKs" in text
    assert note["properties"] == {
        "report": "scan",
        "incomplete": True,
        "unreadable": 1,
        "hidden_below_min_confidence": 0,
        "notes": 0,
    }
    # shown by code scanning: a rule, a location and a fingerprint, like any other result
    (rule,) = run["tool"]["driver"]["rules"]  # type: ignore[index]
    assert rule["id"] == "sdklens/scan/coverage" and rule["helpUri"]
    assert note["ruleIndex"] == 0 and note["locations"] and note["partialFingerprints"]


def test_sarif_says_when_min_confidence_hid_sdks() -> None:
    result = scan_result([])
    # the count the chosen reports recorded...
    hidden = context(min_confidence=Confidence.HIGH, hidden=["jpush", "huawei_hms_core"])
    run = _sarif_run(result, (KidsReport().build(result, hidden),))
    (note,) = _coverage(run)
    assert (
        "2 SDK(s) found below the chosen --min-confidence are hidden"
        in (
            note["message"]["text"]  # type: ignore[index]
        )
    )
    assert note["properties"]["hidden_below_min_confidence"] == 2  # type: ignore[index]
    # ...or the ids given, when no report was chosen
    (note,) = _coverage(_sarif_run(result, hidden=["jpush"]))
    assert note["message"]["text"].startswith("This scan may have missed SDKs.")  # type: ignore[index]
    assert note["properties"]["incomplete"] is False  # type: ignore[index]


def test_sarif_quotes_whatever_notes_the_scan_made() -> None:
    notes = ("A new kind of note about this scan.", "x [click](https://evil.example) \x1b[31m")
    run = _sarif_run(dataclasses.replace(scan_result(["jpush"]), notes=notes))
    (note,) = _coverage(run)
    text = note["message"]["text"]  # type: ignore[index]
    assert "Notes from the scan (2): A new kind of note about this scan." in text
    assert "[click](" not in text and "\\[click\\](https://evil.example)" in text
    assert not CONTROL.search(text)
    many = tuple(f"note {i}" for i in range(8))
    (note,) = _coverage(_sarif_run(dataclasses.replace(scan_result([]), notes=many)))
    assert "note 4 | and 3 more" in note["message"]["text"]  # type: ignore[index]
    assert note["properties"]["notes"] == 8  # type: ignore[index]


def test_sarif_rule_default_level_matches_its_results() -> None:
    from sdklens.core import NOTE, WARNING, ReportOutput, SarifResult, SarifRule

    rules = (SarifRule("x/warned", "Warned", "A rule."), SarifRule("x/noted", "Noted", "A rule."))
    results = (
        SarifResult("x/warned", NOTE, "one", {"sdk_id": "a"}),
        SarifResult("x/warned", WARNING, "two", {"sdk_id": "b"}),
        SarifResult("x/noted", NOTE, "three", {"sdk_id": "a"}),
    )
    run = _sarif_run(scan_result([]), (ReportOutput("x", {}, (), rules, results),))
    levels = {
        r["id"]: r["defaultConfiguration"]["level"]
        for r in run["tool"]["driver"]["rules"]  # type: ignore[index]
    }
    assert levels == {"x/warned": "warning", "x/noted": "note"}


def test_packed_app_says_so_on_the_first_line_and_list_links_stay_for_possible_sdks() -> None:
    result = scan_result(("tencent_bugly",), confidence={"tencent_bugly": Confidence.LOW})
    result = dataclasses.replace(result, stats=(("classes", 10), ("looks_packed", 1)))
    text = render_markdown(result, "test", _reports(result), full=False)  # type: ignore[arg-type]
    lines = text.splitlines()
    first = lines[lines.index("## In short") + 2]
    assert first.startswith("- 🔐") and "packed" in first
    (us_line,) = [line for line in lines if line.startswith("- 🏛️")]
    assert "Bugly" in us_line and "(possible only)" in us_line
    terminal = summary_lines(result, _reports(result))  # type: ignore[arg-type]
    assert "looks packed" in terminal[0]
