"""The documentation stays true and short: links resolve, numbers match the registry, and the
pages people read first keep to a word budget."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from sdklens.frameworks.react_native.hermes import SUPPORTED_VERSIONS
from sdklens.registry import load

ROOT = Path(__file__).resolve().parents[1]
_LINK = re.compile(r"(?<!!)\[[^\]]*\]\(<?([^)<>\s]+)>?\)")
_FENCE = re.compile(r"(?ms)^```.*?^```")
_HEADING = re.compile(r"(?m)^#{1,6} +(.+?) *$")

# Hand-written pages a newcomer reads, and the most words each may have. Reference pages,
# generated examples and the changelog are not listed. Raise a number only on purpose.
BUDGETS = {
    "README.md": 650,
    "docs/index.md": 450,
    "docs/quickstart.md": 300,
    "docs/read-a-report.md": 600,
    "docs/for-developers.md": 350,
    "docs/for-compliance.md": 500,
    "docs/for-researchers.md": 350,
    "docs/limits.md": 400,
    "docs/glossary.md": 550,
    "docs/batch.md": 450,
    "docs/output-schema.md": 450,
    "docs/accuracy.md": 500,
    "docs/why.md": 1050,
    "docs/how-it-works.md": 1000,
    "docs/faq.md": 1450,
    "docs/design.md": 950,
    "registry/README.md": 500,
}


def _pages() -> list[Path]:
    listed = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", "*.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split("\n")
    return [ROOT / name for name in listed if name and (ROOT / name).is_file()]


def _anchors(text: str) -> set[str]:
    """Heading anchors as GitHub makes them: lower case, punctuation and emoji dropped, spaces
    to hyphens."""
    out = set()
    for title in _HEADING.findall(_FENCE.sub("", text)):
        title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title).replace("`", "")
        slug = re.sub(r"[^\w\- ]", "", title.lower(), flags=re.UNICODE).replace(" ", "-")
        out.add(slug)
    return out


def test_relative_links_and_anchors_resolve() -> None:
    broken = []
    for page in _pages():
        text = _FENCE.sub("", page.read_text(encoding="utf-8"))
        for target in _LINK.findall(text):
            if re.match(r"[a-z][a-z0-9+.-]*:", target):  # https:, mailto:
                continue
            path, _, anchor = target.partition("#")
            dest = (page.parent / path).resolve() if path else page
            if not dest.exists():
                broken.append(f"{page.relative_to(ROOT)}: {target} (no such file)")
            elif (
                anchor
                and dest.suffix == ".md"
                and anchor not in _anchors(dest.read_text(encoding="utf-8"))
            ):
                broken.append(f"{page.relative_to(ROOT)}: {target} (no such heading)")
    assert not broken, "\n".join(broken)


def test_sdk_counts_in_the_docs_match_the_registry() -> None:
    size = len(load().sdks)
    wrong = []
    for name in ("README.md", "docs/limits.md", "docs/for-researchers.md", "docs/roadmap.md",
                 "docs/how-it-works.md"):  # fmt: skip
        for count in re.findall(r"\b(\d{3}) SDKs\b", (ROOT / name).read_text(encoding="utf-8")):
            if int(count) != size:
                wrong.append(f"{name}: says {count} SDKs, the registry has {size}")
    assert not wrong, "\n".join(wrong)


def test_hermes_versions_in_the_docs_match_the_reader() -> None:
    text = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
    assert f"versions {min(SUPPORTED_VERSIONS)} to {max(SUPPORTED_VERSIONS)}" in text


@pytest.mark.parametrize("name", sorted(BUDGETS))
def test_first_pages_stay_short(name: str) -> None:
    words = len((ROOT / name).read_text(encoding="utf-8").split())
    assert words <= BUDGETS[name], f"{name} has {words} words; the budget is {BUDGETS[name]}"
