"""An SDK's owner facts as an entity view, and the named rules that pick countries from it.

The facts stay as the registry gives them. This module only groups them by company (entity),
says which facts may count toward a report's status, and names the countries each rule picks.

**Entities.** Facts are grouped by `entity_id`. Facts without one are joined to an entity by
name: a role fact (`owner`, `parent`...) by its `value`, a country, LEI or percentage fact by
its `scope` (the company it is about). Names match when, ignoring case, spaces and
punctuation, one is the other or starts with it (at least 6 characters), or when a company
name in brackets matches (`北京百度网讯科技有限公司 (Beijing Baidu Netcom ...)`). Two facts with
different `entity_id`s are never joined. A country fact with neither `entity_id` nor `scope`
is about the owner when there is exactly one owner entity.

**Which facts count.** Only current facts (no `valid_to`) whose confidence is not `low` and
whose source is not `news` count: they alone set a status. News, low-confidence and historical
facts are shown apart ("reported, not confirmed", "history"). An entity is in the owner chain
only through counting `owner`, `parent` or `ultimate_parent` facts; `data_controller` and
`publisher` facts never put a company in the chain. A `parent` or `ultimate_parent` fact whose
value is a GLEIF reporting exception (`... (GLEIF: NON_CONSOLIDATING)`) names no company: it is
kept as a fact and shown, but it is not an entity in the chain.

**Rules.** Each rule names one chain level and one kind of country fact:

| Rule | Countries from |
|---|---|
| `owner_incorporation` | `country_incorporation` facts about owner entities |
| `owner_hq` | `country_hq` facts about owner entities |
| `parent_incorporation` | `country_incorporation` facts about parent entities |
| `parent_hq` | `country_hq` facts about parent entities |
| `ultimate_parent_incorporation` | `country_incorporation` facts about ultimate parents |
| `ultimate_parent_hq` | `country_hq` facts about ultimate parents |

The default rule set is all six: a report's status says a country is on a list when any rule
in the set picks one. Every rule's result is kept, so a reader (or a study) can see how the
answer changes with the rule (a sensitivity view).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sdklens.registry.schema import (
    COUNTRY_FIELDS,
    ControlType,
    Fact,
    FactConfidence,
    FactField,
    Hosting,
    Sdk,
    SourceType,
)

__all__ = [
    "CHAIN_ROLES",
    "COUNTRY_RULES",
    "DEFAULT_RULES",
    "CountryRule",
    "Entity",
    "Fact",
    "Ownership",
    "RuleResult",
    "VieControl",
    "counts",
    "gleif_exception",
    "ownership",
]

CHAIN_ROLES: tuple[FactField, ...] = (
    FactField.OWNER,
    FactField.PARENT,
    FactField.ULTIMATE_PARENT,
)
ROLE_FIELDS: frozenset[FactField] = frozenset(
    {*CHAIN_ROLES, FactField.DATA_CONTROLLER, FactField.PUBLISHER}
)

# Rule states
COUNTRIES = "countries"  # the rule picked one or more countries
NO_ENTITY = "no_entity"  # no counting fact puts a company at this level
NO_COUNTRY = "no_country"  # companies at this level, but no counting country fact for them


@dataclass(frozen=True, slots=True)
class CountryRule:
    id: str
    level: FactField  # owner, parent or ultimate_parent
    field: FactField  # country_incorporation or country_hq
    text: str  # for people


COUNTRY_RULES: tuple[CountryRule, ...] = (
    CountryRule(
        "owner_incorporation",
        FactField.OWNER,
        FactField.COUNTRY_INCORPORATION,
        "owner's country of incorporation",
    ),
    CountryRule("owner_hq", FactField.OWNER, FactField.COUNTRY_HQ, "owner's headquarters country"),
    CountryRule(
        "parent_incorporation",
        FactField.PARENT,
        FactField.COUNTRY_INCORPORATION,
        "parent's country of incorporation",
    ),
    CountryRule(
        "parent_hq", FactField.PARENT, FactField.COUNTRY_HQ, "parent's headquarters country"
    ),
    CountryRule(
        "ultimate_parent_incorporation",
        FactField.ULTIMATE_PARENT,
        FactField.COUNTRY_INCORPORATION,
        "ultimate parent's country of incorporation",
    ),
    CountryRule(
        "ultimate_parent_hq",
        FactField.ULTIMATE_PARENT,
        FactField.COUNTRY_HQ,
        "ultimate parent's headquarters country",
    ),
)
DEFAULT_RULES: tuple[str, ...] = tuple(r.id for r in COUNTRY_RULES)


def counts(fact: Fact) -> bool:
    """True when the fact may set a status: current, not low confidence, not news."""
    return (
        not fact.historical
        and fact.confidence is not FactConfidence.LOW
        and fact.source_type is not SourceType.NEWS
    )


_GLEIF_EXCEPTION = re.compile(r"\(GLEIF: ([A-Z_]+)\)")


def gleif_exception(value: str) -> str | None:
    """The GLEIF reporting-exception code when a parent value names no company
    (`No consolidating parent reported (GLEIF: NON_CONSOLIDATING)`), else None."""
    found = _GLEIF_EXCEPTION.search(value)
    return found.group(1) if found else None


def _in_chain(fact: Fact) -> bool:
    """A counting owner, parent or ultimate-parent fact that names a company."""
    return fact.field in CHAIN_ROLES and counts(fact) and gleif_exception(fact.value) is None


@dataclass(frozen=True, slots=True)
class Entity:
    """One company, with every fact about it."""

    key: str  # the entity_id, or "name:<normalised name>" when the registry gives none
    entity_id: str | None
    name: str  # the first role value naming it, else the first scope
    roles: tuple[str, ...]  # chain roles from counting facts: owner, parent, ultimate_parent
    other_roles: tuple[str, ...]  # data_controller, publisher, or roles only from other facts
    facts: tuple[Fact, ...]  # registry order


@dataclass(frozen=True, slots=True)
class RuleResult:
    rule: CountryRule
    entities: tuple[str, ...]  # keys of the entities at the rule's level
    countries: tuple[str, ...]  # country codes from counting facts, first-seen order
    facts: tuple[Fact, ...]  # the counting country facts behind them
    state: str  # COUNTRIES, NO_ENTITY or NO_COUNTRY


@dataclass(frozen=True, slots=True)
class VieControl:
    """A current parent fact saying a parent controls the owner entity by contracts."""

    parent: str
    scope: str  # the entity the contracts cover (an owner entity)
    fact: Fact


@dataclass(frozen=True, slots=True)
class Ownership:
    owners: tuple[str, ...]  # values of current counting owner facts, no repeats
    ultimate_parents: tuple[str, ...]  # values of current counting ultimate_parent facts
    countries: tuple[str, ...]  # every current country fact's code, any entity or confidence
    sources_disagree: bool  # some fact names another fact (conflicts_with) that disagrees
    disputed: frozenset[str]  # ids of facts on either side of a disagreement
    facts: tuple[Fact, ...]  # every fact, history included, in registry order
    entities: tuple[Entity, ...] = ()
    fact_entity: tuple[str | None, ...] = ()  # the entity key of each fact in `facts`
    rules: tuple[RuleResult, ...] = ()
    vie: tuple[VieControl, ...] = ()
    hosting_caveat: bool = False  # the SDK can send data to a server the app maker runs

    def entity(self, key: str | None) -> Entity | None:
        for item in self.entities:
            if item.key == key:
                return item
        return None

    def entity_of(self, fact: Fact) -> Entity | None:
        for candidate, key in zip(self.facts, self.fact_entity, strict=True):
            if candidate is fact:
                return self.entity(key)
        return None

    def rule(self, rule_id: str) -> RuleResult:
        for item in self.rules:
            if item.rule.id == rule_id:
                return item
        raise KeyError(rule_id)

    def level_entities(self, level: FactField) -> tuple[str, ...]:
        return next((r.entities for r in self.rules if r.rule.level is level), ())


# --- names ---------------------------------------------------------------------------------

_COMPANY = re.compile(
    r"(?i)\b(ltd|limited|inc|llc|corp|corporation|co|company|gmbh|plc|pte|s\.?a|b\.?v|ag|"
    r"group|holdings?|technolog(y|ies))\b|有限|公司|集团"
)
_BRACKETS = re.compile(r"[(（]([^()（）]+)[)）]")
MIN_PREFIX = 6


def _norm(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.casefold())


def aliases(text: str) -> frozenset[str]:
    """Normalised names for matching: the whole text, the part before a bracket, and any
    bracketed part that looks like a company name (not `(Delaware)` or `(operating entity)`)."""
    out = {_norm(text), _norm(_BRACKETS.sub("", text))}
    out |= {_norm(m) for m in _BRACKETS.findall(text) if _COMPANY.search(m)}
    return frozenset(a for a in out if len(a) >= 3)


def same_name(a: frozenset[str], b: frozenset[str]) -> bool:
    for x in a:
        for y in b:
            if x == y:
                return True
            short, long = (x, y) if len(x) <= len(y) else (y, x)
            if len(short) >= MIN_PREFIX and long.startswith(short):
                return True
    return False


# --- grouping ------------------------------------------------------------------------------


class _Groups:
    """Union-find over fact indexes, never joining two different entity_ids."""

    def __init__(self, facts: tuple[Fact, ...]) -> None:
        self.parent = list(range(len(facts)))
        self.eid: list[str | None] = [f.entity_id for f in facts]

    def find(self, i: int) -> int:
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def join(self, i: int, j: int) -> None:
        a, b = self.find(i), self.find(j)
        if a == b:
            return
        if self.eid[a] and self.eid[b] and self.eid[a] != self.eid[b]:
            return
        self.parent[b] = a
        self.eid[a] = self.eid[a] or self.eid[b]


def _subject(fact: Fact) -> str | None:
    """The name a fact is about: a role fact's value, any other fact's scope."""
    return fact.value if fact.field in ROLE_FIELDS else fact.scope


def _group(facts: tuple[Fact, ...]) -> tuple[str | None, ...]:
    groups = _Groups(facts)
    names = [aliases(s) if (s := _subject(f)) else frozenset() for f in facts]
    for i, a in enumerate(facts):
        for j in range(i + 1, len(facts)):
            b = facts[j]
            if (a.entity_id and a.entity_id == b.entity_id) or (
                names[i] and names[j] and same_name(names[i], names[j])
            ):
                groups.join(i, j)
    owner_roots = {groups.find(i) for i, f in enumerate(facts) if f.field is FactField.OWNER}
    keys: list[str | None] = []
    for i, f in enumerate(facts):
        root = groups.find(i)
        if not names[i] and f.entity_id is None and f.field not in ROLE_FIELDS:
            # a fact about no named company: the owner's, when there is one owner entity
            root = next(iter(owner_roots)) if len(owner_roots) == 1 else -1
        if root < 0:
            keys.append(None)
            continue
        eid = groups.eid[root]
        first = next(k for k in range(len(facts)) if groups.find(k) == root)
        label = _subject(facts[first]) or ""
        keys.append(eid or f"name:{_norm(label) or root}")
    return tuple(keys)


def _entities(facts: tuple[Fact, ...], keys: tuple[str | None, ...]) -> tuple[Entity, ...]:
    order = list(dict.fromkeys(k for k in keys if k is not None))
    out = []
    for key in order:
        mine = tuple(f for f, k in zip(facts, keys, strict=True) if k == key)
        role_facts = [f for f in mine if f.field in ROLE_FIELDS]
        roles = [f.field.value for f in role_facts if _in_chain(f)]
        others = [
            f.field.value
            for f in role_facts
            if f.field.value not in roles and gleif_exception(f.value) is None
        ]
        named = [f.value for f in role_facts] + [f.scope for f in mine if f.scope]
        out.append(
            Entity(
                key=key,
                entity_id=next((f.entity_id for f in mine if f.entity_id), None),
                name=named[0] if named else key,
                roles=tuple(dict.fromkeys(roles)),
                other_roles=tuple(dict.fromkeys(others)),
                facts=mine,
            )
        )
    return tuple(out)


def _rules(facts: tuple[Fact, ...], keys: tuple[str | None, ...]) -> tuple[RuleResult, ...]:
    pairs = list(zip(facts, keys, strict=True))
    out = []
    for rule in COUNTRY_RULES:
        level = tuple(
            dict.fromkeys(k for f, k in pairs if k and f.field is rule.level and _in_chain(f))
        )
        hits = tuple(f for f, k in pairs if k in level and f.field is rule.field and counts(f))
        codes = tuple(dict.fromkeys(f.value for f in hits))
        state = COUNTRIES if codes else (NO_COUNTRY if level else NO_ENTITY)
        out.append(RuleResult(rule, level, codes, hits, state))
    return tuple(out)


def _vie(
    facts: tuple[Fact, ...], keys: tuple[str | None, ...], entities: tuple[Entity, ...]
) -> tuple[VieControl, ...]:
    owners = [e for e in entities if FactField.OWNER.value in e.roles]
    owner_names: list[frozenset[str]] = [
        frozenset().union(*(aliases(n) for n in _names(e))) for e in owners
    ]  # every name each owner entity goes by
    out: list[VieControl] = []
    for fact in facts:
        if (
            fact.field not in (FactField.PARENT, FactField.ULTIMATE_PARENT)
            or fact.control_type is not ControlType.CONTRACTUAL_VIE
            or not counts(fact)
            or not fact.scope
        ):
            continue
        scope = aliases(fact.scope)
        seen = {(v.parent, v.scope) for v in out}
        if (fact.value, fact.scope) not in seen and any(
            same_name(scope, names) for names in owner_names
        ):
            out.append(VieControl(fact.value, fact.scope, fact))
    return tuple(out)


def _names(entity: Entity) -> list[str]:
    return [n for f in entity.facts if (n := _subject(f))]


def ownership(sdk: Sdk) -> Ownership:
    facts = sdk.facts
    keys = _group(facts)
    entities = _entities(facts, keys)
    current = [f for f in facts if counts(f)]
    disputed: set[str] = set()
    for fact in facts:
        if fact.conflicts_with:
            disputed.update(fact.conflicts_with)
            if fact.id is not None:
                disputed.add(fact.id)
    modes = sdk.hosting.modes if sdk.hosting else ()
    return Ownership(
        owners=tuple(dict.fromkeys(f.value for f in current if f.field is FactField.OWNER)),
        ultimate_parents=tuple(
            dict.fromkeys(
                f.value
                for f in current
                if f.field is FactField.ULTIMATE_PARENT and gleif_exception(f.value) is None
            )
        ),
        countries=tuple(
            dict.fromkeys(f.value for f in facts if f.field in COUNTRY_FIELDS and not f.historical)
        ),
        sources_disagree=bool(disputed),
        disputed=frozenset(disputed),
        facts=facts,
        entities=entities,
        fact_entity=keys,
        rules=_rules(facts, keys),
        vie=_vie(facts, keys, entities),
        hosting_caveat=Hosting.SELF_HOSTABLE in modes or Hosting.ON_DEVICE in modes,
    )
