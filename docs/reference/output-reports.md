# JSON output: the `origin` and `kids` reports

Reference for `reports.origin` and `reports.kids` in the JSON. Start with the [short guide](../output-schema.md).

## `reports.origin`

For each SDK found: the companies its ownership records name, the countries each named rule
picks from the owner chain, and which chosen country lists name them. Not legal advice;
evidence for review. It never says whether a rule applies, whether a threshold is met or
whether a company is a covered person.

| Field | Type | Meaning |
|---|---|---|
| `limits` | string | The report's limits note |
| `corrections_url` | string | Where to report a wrong or outdated fact (CORRECTIONS.md); every Markdown report ends with it |
| `min_confidence`, `hidden_below_min_confidence` | string, integer | As in `display` |
| `rule_set` | object | The rules behind `status`: `id` (`default`), `rules` (rule ids), `text` |
| `rules` | list | Every named rule: `id`, `text` (see `findings[].ownership`) |
| `country_lists` | list | The lists applied: `id`, `label` (`DOJ 28 CFR 202.601 list`, `PADFA list`), `citation`, `countries`, `note`, `source_url`, `retrieved`, `unnamed_regions` and `unnamed_region_note` (codes a list does not name separately, such as Hong Kong for PADFA, and what to say instead of "not on the list") |
| `ownership_tests` | list | The ownership test behind each list applied: `list`, `percent` (50 for the DOJ rule, 20 for PADFA), `text`, `citation`, `source_url`, `retrieved`. The Markdown shows them only when an SDK has a country on a list |
| `determination_note` | string | Percentages are not a covered-person determination; consult counsel |
| `us_lists` | list | The US government lists applied (`--us-lists`): `id`, `name`, `short_name`, `authority` (`bis`, `fcc` or `ofac`), `legal_basis`, `about` (what the list is, in plain words), `source_url`, `retrieved`, `as_of`, `note`. Added in version 3 |
| `us_lists_note` | string | What the list results mean and do not mean. Added in version 3 |
| `summary` | object | How many SDKs have each `status` (`listed`, `review` (added in version 5), `not_listed`, `parent_unknown`, `owner_unknown`), how many have `sources_disagree`, how many are `possible`, how many of the listed and review SDKs rest on weak evidence only (`listed_possible`, `review_possible`), how many have a company linked to an entry on a chosen US list (`us_lists`, added in version 3), how many have an owner recorded outside the United States (`owner_outside_us`) and how many have a recorded stake at or above a list's percentage (`stakes`) |
| `questions` | list | Questions for counsel and vendors that follow from what the scan found, never findings: `when` (`listed`, `foreign_owner`, `vendor`, `payments` or `stake`), `sdks` (ids), `names`, `text`, `citation`, `source_url`, `retrieved` |
| `stake_note` | string | How sdklens reads a stake (shares only, up through majority owners) and what it does not do (add up, place people, decide who is a covered person) |
| `sdks` | list | One item per SDK found; see below |
| `doj_context` | object or null | The DOJ rule's definition of "bulk" and its thresholds, only when the DOJ list is applied and an SDK found has a country on it under the default rules; else `null`. See below |
| `doj_not_shown` | string or null | The text shown instead of `doj_context` when the DOJ list is applied but no SDK is on it. It says this is not a finding that the DOJ rule does not apply, and names 28 CFR 202.302 |

Each `sdks[]` item:

| Field | Type | Meaning |
|---|---|---|
| `sdk_id`, `name`, `category`, `confidence`, `detection` | string | As in `findings` |
| `set_up_only` | boolean | As in `findings`. The ownership facts are about the SDK's vendor; the app is only set up for it. Added in version 4 |
| `status` | string | Under the default rules, from counting facts only, the first that applies: `listed` when a confirmed owner is recorded and a rule picks a country on a chosen list from a fact no other source disputes; `review` (added in version 5) when a counting country fact in the SDK's records names a listed country but could not set `listed` (see `review`); `owner_unknown` when there is no owner or no owner country; `parent_unknown` when the owner's countries are on no list but no parent, or no parent country, is recorded (a parent may exist); `not_listed` otherwise. `not_listed` describes the recorded facts only: it is not a finding that the SDK or its owner is outside any rule |
| `status_text`, `status_short` | string | The status in plain words |
| `rule_set` | list of strings | The rules behind `status` |
| `lists` | list of strings | Ids of the chosen lists behind the status: for `listed`, the lists naming the undisputed countries the rules picked; for `review`, the lists naming the countries to review; empty for every other status |
| `review` | list | Only with status `review`: one item per listed country fact that could not set `listed`: `reason`, `text` (the reason in plain words), `country`, `name`, `entity` (the company it is recorded for) and `lists`. `reason` is `sources_disagree` (another source disputes the fact), `owner_not_confirmed` (recorded for a parent, but no counting fact names the owner), `outside_owner_chain` (recorded for a company that no counting fact makes owner or parent, such as a publisher or data controller), `stake` (the company holds, directly or through companies it owns a majority of, a recorded share of the owner chain at or above the list's ownership test; added in version 6) or `unnamed_region` (the country is not on a chosen list, but that list does not name the region separately: Hong Kong or Macau under PADFA; `lists` then names that list). Added in version 5 |
| `owner_known` | boolean | `false` when the registry marks the owner as unknown |
| `sources_disagree` | boolean | Some facts are linked by `conflicts_with`; both sides are listed |
| `owner_outside_us` | boolean | A recorded country of the owner (incorporation or headquarters) is not the United States |
| `stakes` | list | Current stakes in a company of the owner chain whose share reaches a chosen list's ownership test, or that give a majority of the votes: `holder`, `holder_type` (`company` or `person`), `held`, `equity_percent` and `votes_percent` (either can be null), `value` and `scope` as the source states them, `countries` (the holder's recorded countries), `through` (companies that own a majority of the holder, nearest first, each `holder`, `holder_type`, `equity_percent`, `countries`), `at_or_above` (list ids whose test the share reaches; votes never count), `listed_holder` (each `list`, `holder`, `country`: a holder here or above recorded in a country on that list), `majority_votes`, `source`. Never added up. A `listed_holder` adds a `stake` reason to `review`; it never sets `listed` |
| `vie` | list | Each `parent` that controls the owner company by contracts (VIE), with the `scope` the contracts cover; only from current counting parent facts whose scope is an owner company |
| `hosting` | object or null | The registry's hosting entry (`modes`, `statement`, `source_url`, `retrieved`) and `caveat`, set when the SDK is self-hostable or on-device: "This SDK can send data to a server the app maker runs; the owner's country may not say where data goes." |
| `rules` | list | One item per named rule: `rule`, `text`, `entities` (company names), `countries` (each `code`, `name`, `lists` and, since version 5, `disputed`: every fact giving this country at this level is disputed by another source) and `status`: `listed`, `review` (a listed country, but only from disputed facts; added in version 5), `not_listed`, `no_entity` or `no_country`. This is the sensitivity view: how the answer changes with the rule |
| `owner_chain` | list | Current counting `owner`, `parent`, `ultimate_parent` and `ownership_percent` facts, in that order, grouped when several sources state the same: `role`, `value`, `scope`, `entity`, `entity_id`, `gleif_exception` (as in `findings[].ownership.entities`; added in version 5), `control_type`, `note`, `disputed`, `sources` (each `url`, `source_type`, `retrieved`, `as_of`, `confidence`, `stale`) |
| `countries` | list | Current counting country facts (fact layout below), each with `name` and `lists` |
| `reported` | list | Current facts that do not count (news or low confidence): shown as reported, not confirmed |
| `other_entities` | list | Current `data_controller` and `publisher` facts: shown apart, never ownership |
| `historical` | list | Facts with a `valid_to`: never counted as current |
| `us_lists` | list | Companies in this SDK's records that a reviewed registry link ties to an entry on a chosen US government list; see below. Never changes `status`. Added in version 3 |

The fact layout used by `countries`, `reported`, `other_entities` and `historical`: `id` (the
registry's fact id, or `null`), `field`, `value` (for a country fact, the code), `statement`
(the registry's sentence for the fact), `scope`, `entity` (the company name it belongs to),
`entity_id`, `control_type`, `valid_from`, `valid_to`, `valid_to_approx`, `disputed`, `note`,
`source` (`url`, `source_type`, `retrieved`, `as_of`, `confidence`, and `stale`: `true` when the
source was last read more than 12 months before the scan); country facts add `name` and
`lists`. The Markdown prints each country fact under its company with its own source (and its
statement where sources disagree), and marks stale sources.

`doj_context`: `sdks` (the SDKs on the DOJ list that bring it in), `intro` (what the rule
regulates: certain covered data transactions by U.S. persons, 202.210, 202.301, 202.401),
`counting` (the rule's definition of "bulk": per covered data transaction, or aggregated across
covered data transactions involving the same U.S. person and the same foreign person or
covered person, over the preceding 12 months, 202.205), `cannot_know` (sdklens cannot see
transactions, counterparties or volumes; consult counsel), `citation`, `source_url`,
`retrieved`; `categories` (each `id`, `label`, `more_than`, `counted` (`U.S. devices` or `U.S.
persons`), `app_can_reach`, `reach` (the `data_reach` categories behind it: `category`,
`label`, `attributed_to`), `note`, `definition`, `definition_url`); and `other` (combined data
202.205(g), government-related data 202.222, 'omic data, and the kinds of transactions: `id`,
`text`, `citation`, `source_url`, `retrieved`). The covered personal identifiers row always
notes that networked SDKs typically receive IP addresses and device identifiers, which are
listed identifiers (202.234). The thresholds and texts are data, in
`src/sdklens/reports/origin/data/doj_rule.toml`.

### US government lists (`reports.origin.sdks[].us_lists[]`)

Added in version 3. A company counts when a current counting fact names it as the SDK's
owner, parent, ultimate parent, data controller or publisher, and a link in the registry's
`us_lists.toml` ties its `entity_id` to a list entry. Names are never matched. Each item:

| Field | Type | Meaning |
|---|---|---|
| `entity`, `entity_id` | string | The company, as the registry names it, and its registry id |
| `role` | string | Its most senior role in this SDK: `owner`, `parent`, `ultimate_parent`, `data_controller` or `publisher`; `roles` lists all |
| `lists` | list of strings | The chosen lists the entry is on |
| `role_scope` | string or null | When every fact giving the role is scoped, the scope: a region for an owner ("Chinese-mainland accounts"), or the company a parent fact is about. `null` when the role is unscoped |
| `role_sources` | list | The facts the role rests on: `source_url`, `retrieved`, `as_of`, `old` (true when `as_of`, or `retrieved` if there is none, is more than 12 months before the scan) |
| `text` | string | One neutral sentence: "The owner's parent, X, as parent of Z, appears on the OFAC SDN List as 'Y' (OFAC record 1; programs ...)." (the scope clause only when `role_scope` is set) |
| `entry` | object | The entry as published: `id`, `listed_name`, `aliases`, `addresses`, `identifiers`, `listed_under`, `citations` (each `kind` (`federal_register` or `fcc_public_notice`), `cite` (`84 FR 22961`), `date`, `document` (FR document number), `url`), `record_id` and `programs` (OFAC), `listed_on`, `note`, `source` (`url`, `retrieved`, `as_of`, `stale`) |
| `link` | object | Why the registry treats them as the same company: `basis` (`identifier`, `name_and_address` or `name_and_city`), `basis_text`, `statement`, `source_urls`, `retrieved`, `stale` |

## `reports.kids`

Ad, analytics, attribution and tracking SDKs and their settings that matter for children's
data: child-directed or COPPA settings, and general data-collection switches (told apart by
`purpose`). Every other registry SDK found (push, crash, login and so on) is listed apart in
`other_sdks`, because it is also another company's code in the app; sdklens does not see what
any SDK collects. The report does not decide whether an app is directed to children, who is a
"third party" under COPPA, or whether a rule applies. With `--min-confidence`, a report that lists no SDK says how many were hidden instead
of "none found".

| Field | Type | Meaning |
|---|---|---|
| `scope_note`, `limits` | string | What the report does and does not do |
| `min_confidence`, `hidden_below_min_confidence` | string, integer | As in `display` |
| `summary` | object | `sdks` (how many are listed), `sdks_possible`, `sdks_set_up_only` (added in version 4), `sdks_without_documented_settings` (SDKs for which the registry lists no settings: unknown, not zero), `settings` (settings listed), `checked` (read in the build: at or differing from the documented value), `not_visible` (`set_in_code`, `server_side`, `unresolved`, `not_checked`), a count per setting `status`, and, since version 5, `other_sdks` (how many are in `other_sdks`), `other_settings_checked` and `other_settings_differ` (settings of those other SDKs, kept out of the counts before), `child_directed_settings` (settings whose `purpose` is child-directed, in the registry for the SDKs listed) and `child_directed_checked` (how many of those were read in the build) |
| `sdks` | list | SDKs whose registry category is `ads`, `analytics` or `attribution`, or whose own privacy manifest says `NSPrivacyTracking` is true: `sdk_id`, `name`, `category`, `confidence`, `detection`, `set_up_only` (added in version 4), `reasons`, `documented_settings` (`false` when the registry lists none), `settings`, `privacy_manifests` (`location`, `tracking`, `tracking_domains`, `error`) |
| `other_sdks`, `other_sdks_note` | list, string | Every other registry SDK found, in the same layout as `sdks`, and the note shown with them: sdklens does not see what they collect; check each vendor's documentation. Added in version 5 |
| `age_signals` | list | `sdk_id`, `name`, `found`, `kind`, `below_min_confidence`, as in the top-level `age_signals` |
| `data_reach` | list | Data-reach categories that matter for children (location, contacts, camera, microphone, advertising ID): `category`, `label`, `attributed_to`, `basis` |
| `rules` | list | The rule text cited: `id`, `text`, `citation`, `source_url`, `retrieved` (from `src/sdklens/reports/kids/data/coppa.toml`): who COPPA binds (16 CFR 312.3), separate consent for disclosure to third parties (312.5(a)(2); compliance by 2026-04-22), the internal-operations exception (312.5(c)(7)) and, since version 5, the rule's definitions (`coppa_definitions`, 312.2). The Markdown shows them when `sdks` or `other_sdks` lists an SDK |
| `rules_not_shown` | string or null | The one line shown instead of the rules when neither list has an SDK |

Each setting has the fields of `settings[]` except `sdk_id`.
