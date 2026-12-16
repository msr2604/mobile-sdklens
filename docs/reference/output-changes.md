# JSON output: changes by schema version

What changed in each `schema_version`. The current fields are in [every field](output-fields.md).

## Changes in schema version 6

Version 6 writes each piece of ownership data once. The registry's record is in
`findings[].ownership`; the origin report's judgement is in `reports.origin`.

- `findings[].ownership.country_rules`: removed. Read `reports.origin.sdks[].rules`, which has
  the same rules with country names, chosen lists and a status.
- `reports.origin.sdks[].entities`: removed. Read `findings[].ownership.entities`, which gained
  `gleif_exception`.
- `findings[].evidence[].kind`: new value `tracking_domain` (an iOS privacy manifest's tracking
  domain that the registry lists as a vendor's).
- `findings[].evidence[].kind`: new value `declared_component` (Android: a manifest component whose
  class is in none of the code read). Like a `<meta-data>` key, it is now a set-up clue: an SDK
  known only from such lines is `low` with `set_up_only` `true`, where it was `medium`.
- `findings[].same_name_as_app` and `stats.components_without_code`, `stats.looks_packed`: added.
- `reports.origin.sdks[].us_lists[].entry.note` can be null.
- `summary.coverage_note`: also set for an iOS App Store build (any encrypted binary).
- `reports.origin.sdks[].stakes`: each stake now has `holder`, `holder_type`, `held`,
  `equity_percent`, `votes_percent`, `countries`, `through`, `listed_holder` and
  `majority_votes`; `percent` is removed. Only the share owned is compared with a test (votes
  were counted before), and a stake is shown when it gives a majority of the votes.
- `reports.origin.sdks[].review[].reason`: new value `stake`.
- `tool`: added `data_license` and `data_credit`, so a copied report keeps the registry's credit.
- The layout is now a JSON Schema file:
  [`output.schema.json`](../../src/sdklens/reports/scan/data/output.schema.json).

## Changes in schema version 5

Version 5 changes what the origin report's `status` means. Programs that read
`reports.origin` must handle the new value.

- `reports.origin.sdks[].status`: new value `review`. A country on a chosen list is in the
  SDK's records, but not as a confirmed, undisputed country of the owner or its parents.
  `listed` now needs a confirmed owner and a listed country from a fact no other source
  disputes; in version 4 a disputed fact could set `listed`, and a listed parent country was
  dropped when no confirmed fact named the owner.
- `reports.origin.sdks[]`: added `review` (why the status is `review`). `lists` is now filled
  only when `status` is `listed` or `review`; in version 4 it could be filled with
  `owner_unknown`.
- `reports.origin.sdks[].rules[]`: `status` can be `review`; each `countries[]` item gained
  `disputed`.
- `reports.origin.sdks[].entities[]` and `owner_chain[]`: added `gleif_exception`. A value
  such as `No consolidating parent reported (GLEIF: NON_CONSOLIDATING)` is not a company: it
  no longer has a chain role, and `findings[].ownership.ultimate_parents` no longer lists it.
- `reports.origin.summary` (and `summary.owner_status`): added `review`.
- `reports.kids`: added `other_sdks` and `other_sdks_note` (registry SDKs found that are not
  ad, analytics or attribution SDKs, such as push or crash SDKs; version 4 left them out of
  the report), `summary.other_sdks`, `summary.child_directed_settings` and
  `summary.child_directed_checked`, and the rule `coppa_definitions`. The rules are now shown
  whenever any registry SDK is found.
- Setting texts: `not_found` no longer states that the SDK's default applies as a fact (the
  app may set it in code); `found_in_source` says sdklens does not judge the value.
- Detection: more cases give `low` (`possible`) instead of `medium`; see "Confidence".
- SARIF: new rules `sdklens/origin/country-list-review` and `sdklens/scan/coverage`;
  `sdklens/kids/setting-differs` is a warning only for a child-directed setting; each rule's
  default level now matches its results.

## Changes in schema version 4

Version 4 adds Info.plist clues for iOS apps: what an app is *set up for*, readable even in
App Store (FairPlay-encrypted) builds. No field was renamed or removed.

- New evidence kinds `plist_key`, `url_scheme`, `query_scheme` and `skadnetwork_id`
  (configuration clues; see "Info.plist clues" below).
- `findings[]`, `reports.origin.sdks[]` and `reports.kids.sdks[]`: added `set_up_only`.
- Added `ad_networks` (top level): ad networks whose SKAdNetwork ID the app lists. They are
  not findings.
- `summary`: added `set_up_only` and `ad_networks`; `reports.kids.summary` added
  `sdks_set_up_only`.
- `stats` (iOS): added `info_plist_keys`, `url_schemes`, `query_schemes`, `skadnetwork_ids`.
- SARIF: a `sdklens/kids/setting-differs` result for a `set_up_only` SDK is a note, not a
  warning; every result's `properties` gained `set_up_only`.

## Changes in schema version 3

Version 3 adds the US government lists that name companies; no field was renamed or removed.

- `reports.origin`: added `us_lists` (the US lists applied) and `us_lists_note`; `summary`
  gained `us_lists` (so `summary.owner_status` has it too); each `sdks[]` item gained
  `us_lists` (the reviewed list matches for its companies). See "US government lists" below.
- SARIF: new rule `sdklens/origin/us-government-list`.

## Changes in schema version 2 (sdklens 0.1.0)

Version 2 renames and removes fields, so it is a new version. Changes from version 1:

- Added `summary` (top level): counts and next steps.
- `findings[]`: added `detection` (`found` or `possible`) and `hosting`.
- `findings[].ownership`: added `hosting_caveat`, `entities` and `country_rules`; each fact
  gained `entity_id`, `entity_key`, `as_of`, `valid_to_approx` and `counts`. `owners` and
  `ultimate_parents` now list only facts that count (current, not low confidence, not news).
- `settings[]`: `safe_value` renamed `documented_value`; `status` values renamed (`safe` to
  `at_documented_value`, `not_safe` to `differs_from_documented_value`, `not_set` to
  `not_found`, `not_visible` to `set_in_code`, `in_source` to `found_in_source`) and
  `server_side` added; added `status_text`, `note`, `purpose` and `default_value`.
- `reports.origin`: rebuilt on the entity view. `summary` gained `parent_unknown`, `possible`
  and a separate `sources_disagree` count (no longer a status); `sdks[]` gained
  `detection`, `status_text`, `status_short`, `rule_set`, `rules`, `entities`, `vie` (replaces
  `contractual_control`), `hosting`, `reported` and `other_entities`; `countries[]` and
  `historical[]` items use the fact layout below (`value` holds the country code; `code` is
  gone). `doj_context` is `null` unless an SDK found has a country on the DOJ list; its
  `categories[]` lost `applies_if`, and it gained `sdks`, `intro`, `counting`, `cannot_know`
  (replacing `note` and `window`). Added `rule_set`, `rules`, `determination_note` and
  `doj_not_shown`. `country_lists[]` take their `citation` and `note` from the report's own
  checked data, and gained `unnamed_regions` and `unnamed_region_note`.
- `reports.kids`: setting statuses as in `settings[]` (`found_safe` and `found_unsafe` are
  gone); `safe_value` renamed `documented_value`; `summary` gained `sdks_possible`,
  `sdks_without_documented_settings`, `settings`, `checked` and `not_visible`; `sdks[]` gained
  `detection` and `documented_settings`; added `rules_not_shown`; `age_signals[]` use `sdk_id`
  (was `id`) and carry `below_min_confidence`.
- `reports.origin`: added `corrections_url`; fact items gained `id` and `statement`; every
  `source` gained `stale`.
- `app.id` is `null` for a scan of a saved Gradle report alone (`--gradle-deps` without an app
  or project folder).
- `run.inputs[]`: a folder now has a `size` and a tree hash in `sha256`.
- The evidence kind `privacy_manifest`, reserved in version 1 and never emitted, is removed.
- SARIF: new rule ids (see "SARIF"), fewer results, `partialFingerprints`.
