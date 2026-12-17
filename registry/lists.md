# 🌍 Country lists and US government lists

The format of `countries.toml` and `us_lists.toml`. Back to the [registry overview](README.md).

## countries.toml

`[[country]]` entries give a two-letter ISO 3166-1 code and a name. Add a country here before a
fact uses it. Being listed here says nothing about any legal list.

`[[list]]` entries are legal lists of countries. Each has an `id`, `name`, `countries` (codes),
a `note`, a `citation` (the legal reference), and the same `source_url`, `source_type`,
`retrieved` and `confidence` fields as a fact. The DOJ list (28 CFR 202.601) and the PADFA list
are kept apart because they differ.

## us_lists.toml

US government lists that name companies: the Commerce Entity List (15 CFR Part 744,
Supplement No. 4), the FCC Covered List (47 CFR 1.50002), the OFAC SDN List and OFAC's non-SDN
lists (31 CFR Chapter V), and the Defense Department's Section 1260H list. They are kept apart from the country lists in `countries.toml`, and
reports show them in their own section; they never change an SDK's owner-country status.

The file holds three kinds of table:

- `[[list]]`: one per list. `id`, `name`, `short_name` (used in report sentences),
  `authority` (`bis`, `fcc`, `ofac` or `dod`), `legal_basis`, `about` (what the list is, in plain
  words), `source_url`, `source_type`, `retrieved`, and optional `as_of` (the list version read)
  and `note`.
- `[[entry]]`: one listed party, **only when a link points at it**; never copy a whole list.
  `id`, `lists` (one or more list ids from the same publisher), `listed_name` (exactly as
  published), `source_url` (where the entry's text was read: eCFR, the OFAC record, the FCC
  notice) and `retrieved`. Optional: `aliases`, `addresses`, `identifiers` (registration
  numbers, tax IDs, LEIs the entry gives), `listed_under` (the country heading), `as_of`,
  `listed_on` (a listing date the source gives) and `note`. An Entity List entry needs at least
  one `[[entry.citation]]` with `kind = "federal_register"`, `cite` (`84 FR 22961`, the rule's
  first page; the eCFR table cites the page of the entry, which may be later: say so in `note`), `date`, `document` (the FR document number, `2019-10616`) and a
  federalregister.gov or govinfo.gov `url`. An FCC entry needs a `fcc_public_notice` citation
  (`DA 26-870`). An OFAC entry needs `record_id` (OFAC's record number) and `programs` (its
  programme tags, `RUSSIA-EO14024`).
- `[[link]]`: the hand-written statement that registry companies are the listed party.
  `entry`, `entity_ids` (every registry `entity_id` used for that company), `basis`,
  `statement`, `source_urls` and `retrieved`.

### How to add a list link

1. Find the company in the registry and its `entity_id` (add one to its facts if they have
   none). Only owners, parents, ultimate parents, data controllers and publishers are checked.
2. Find the listed party in the list's own primary source: the current eCFR Supplement No. 4
   and the Federal Register rule that added it; the FCC's Covered List or its latest public
   notice; OFAC's [Sanctions List Search](https://sanctionssearch.ofac.treas.gov/) record or its
   published files.
3. Show they are the same company, with sources for both sides, and pick the `basis`:
   - `identifier`: the entry gives a registration number, tax ID or LEI that the company's own
     record (GLEIF or a filing) also gives. The strongest basis;
   - `name_and_address`: the listed name and a listed street address match the company's
     published name and registered address;
   - `name_and_city`: the listed name is the company's full legal name and the list gives only a
     city, which matches the company's published address;
   - `company_statement`: the list gives only names, the listed name is the company's full legal
     name, and the company itself says in a filing or in court that it is the listed party;
   - `name_and_group`: the list gives only names but states a parent and its subsidiary (copy it to
     the entry's `group`), and the companies' own filings give the same names and relation;
   - `same_name_as_linked_entry`: the list gives only names, and the listed name is letter for
     letter (case aside) the name of another US list entry linked to the same company by
     `identifier`. The validator checks that such an entry and link exist.
   When a listed company disputes its listing, say so in the entry's `company_response`.
4. **Never link on a similar name.** If the address or identifier differs, or the entry could
   be a parent, subsidiary or namesake, do not link; say so in a `note` on the SDK fact if it
   helps readers. A wrong link claims that a company is on a government list: that is worse
   than a missing one.
5. Write the `statement` as checkable facts: what the entry says, what the company's source
   says, and why they match. Then run `sdklens registry validate`.

The validator errors on: a missing required field or unknown key; an entry no link points at;
a link with no `statement` or `source_urls`, or to an `entity_id` no SDK fact uses; a list id
that is not defined; an entry on lists of different publishers; a malformed Federal Register
cite or document number, FCC notice number or OFAC record number or programme tag; a missing
citation, record number or programme tag; a link whose `basis` compares something the entry
does not give (`identifier` needs the entry's `identifiers`, `name_and_address` and
`name_and_city` its `addresses`); dates after `retrieved`. It warns when a list, entry
or link was read more than 12 months ago.
