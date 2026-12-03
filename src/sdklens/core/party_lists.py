"""US government lists that name companies (the Commerce Entity List, the FCC Covered List and
OFAC's lists), applied to an SDK's ownership records.

There is no name matching here, ever. The registry holds hand-reviewed links
(`PartyListLink`), each with its own sources and a statement of why a registry company (by its
`entity_id`) is the party a list entry names. This module only looks up those links for the
companies in an SDK's records.

A company counts when a current, counting fact (sdklens.core.ownership.counts) gives it a role
in this SDK: owner, parent or ultimate parent, or named as data controller or publisher. A
company that is only mentioned (in a scope, a percentage or an LEI fact) does not count. These
results are kept apart from the country-list status: they never change it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from sdklens.core.ownership import Entity, Fact, Ownership, counts
from sdklens.registry.schema import FactField, PartyList, PartyListEntry, PartyListLink

# Most senior first: a match is described by the first role its company has.
ROLES: tuple[FactField, ...] = (
    FactField.OWNER,
    FactField.PARENT,
    FactField.ULTIMATE_PARENT,
    FactField.DATA_CONTROLLER,
    FactField.PUBLISHER,
)


@dataclass(frozen=True, slots=True)
class PartyListMatch:
    """A company in an SDK's records that a reviewed link ties to a list entry."""

    entity_key: str
    entity_name: str  # as the registry names it
    entity_id: str
    roles: tuple[str, ...]  # its roles in this SDK, most senior first
    entry: PartyListEntry
    lists: tuple[str, ...]  # ids of the chosen lists the entry is on
    link: PartyListLink
    # The current counting facts that give the company its most senior role here: their scope
    # (a region, or the company a parent fact is about) and dates go with the match.
    role_facts: tuple[Fact, ...] = ()

    @property
    def role(self) -> str:
        return self.roles[0]


def roles_of(entity: Entity) -> tuple[str, ...]:
    """The roles current counting facts give a company, most senior first."""
    found = {f.field for f in entity.facts if f.field in ROLES and counts(f)}
    return tuple(r.value for r in ROLES if r in found)


def party_list_matches(
    owned: Ownership,
    chosen: Sequence[PartyList],
    entries: Sequence[PartyListEntry],
    links: Sequence[PartyListLink],
) -> tuple[PartyListMatch, ...]:
    """Every (company, entry) pair where a link ties a company with a role in this SDK to an
    entry on a chosen list. Owner first, then parents, in registry order."""
    chosen_ids = [c.id for c in chosen]
    by_id = {e.id: e for e in entries}
    out: list[PartyListMatch] = []
    for entity in owned.entities:
        if entity.entity_id is None:
            continue
        roles = roles_of(entity)
        if not roles:
            continue
        for link in links:
            entry = by_id.get(link.entry)
            if entry is None or entity.entity_id not in link.entity_ids:
                continue
            on = tuple(i for i in chosen_ids if i in entry.lists)
            if on:
                senior = tuple(f for f in entity.facts if f.field.value == roles[0] and counts(f))
                out.append(
                    PartyListMatch(
                        entity.key, entity.name, entity.entity_id, roles, entry, on, link, senior
                    )
                )
    rank = {r.value: i for i, r in enumerate(ROLES)}
    return tuple(sorted(out, key=lambda m: rank[m.role]))  # stable: registry order kept
