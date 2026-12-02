"""A short view of an SDK's owner facts, for the reports. The facts themselves stay as the
registry gives them: this only picks out the current owners, parents and countries, and says
when sources disagree."""

from __future__ import annotations

from dataclasses import dataclass

from sdklens.registry.schema import COUNTRY_FIELDS, Fact, FactField, Sdk

__all__ = ["Fact", "Ownership", "ownership"]


@dataclass(frozen=True, slots=True)
class Ownership:
    owners: tuple[str, ...]  # values of current owner facts, first-seen order, no repeats
    ultimate_parents: tuple[str, ...]
    countries: tuple[str, ...]  # codes from current country_incorporation / country_hq facts
    sources_disagree: bool  # some fact names another fact that disagrees with it
    disputed: frozenset[str]  # ids of facts on either side of a disagreement
    facts: tuple[Fact, ...]  # every fact, history included, in registry order


def _distinct(values: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(values))


def ownership(sdk: Sdk) -> Ownership:
    current = [f for f in sdk.facts if not f.historical]
    disputed: set[str] = set()
    for fact in sdk.facts:
        if fact.conflicts_with:
            disputed.update(fact.conflicts_with)
            if fact.id is not None:
                disputed.add(fact.id)
    return Ownership(
        owners=_distinct([f.value for f in current if f.field is FactField.OWNER]),
        ultimate_parents=_distinct(
            [f.value for f in current if f.field is FactField.ULTIMATE_PARENT]
        ),
        countries=_distinct([f.value for f in current if f.field in COUNTRY_FIELDS]),
        sources_disagree=bool(disputed),
        disputed=frozenset(disputed),
        facts=sdk.facts,
    )
