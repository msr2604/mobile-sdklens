# 🏢 How we state ownership

The rules every ownership fact follows, and how facts are reviewed. Back to the [registry overview](README.md).

## How we state ownership

- **Facts, not labels.** Each fact is one sentence anyone can check against its source
  ("registered in X per [filing]"). We do not call a company "foreign-controlled", "risky" or
  similar, and we do not repeat a source's implications about a company's motives. A registered
  address is not proof of control.
- **Percentages as the source gives them.** Say what the number is: share of equity, or of
  voting power (`equity_percent`, `votes_percent`). If no source states a percentage, there is
  no `ownership_percent` fact.
- **Say how control works.** Control by shares is `equity`; control by contracts (a variable
  interest entity, or VIE) is `contractual_vie`. Scope a VIE fact to the entity the contracts
  cover; a VIE elsewhere in a group says nothing about an SDK operator held by shares.
- **Say who and where.** When the operating company depends on the customer's region, record
  each company with a `scope`, in the field the rule in "Owners, publishers and regional
  companies" gives it.
- **Sources disagree: show both.** Keep each side as its own fact with its own source, and link
  them with `conflicts_with`. Reports then say "sources disagree" instead of picking one. Do not
  link facts that agree on two different things: a company that states a head office in one
  place and a principal place of business in another has two offices, not a dispute. Say so in
  the notes.
- **Both sides of a dispute.** When news reports something the vendor denies, record the
  vendor's own statement as its own fact, scope each fact to the entity it is about, and give
  each its `as_of` date. News and low-confidence facts are "reported, not confirmed".
- **Court and agency complaints.** A complaint states allegations, not findings. A complaint
  against someone else (for example an app maker that used the SDK) is never an ownership source
  for the SDK's vendor: at most mention it in a `note`, worded "As alleged in the FTC's complaint
  against {defendant}, …". A complaint against the company itself may back an ownership fact
  only when it states the ownership and no filing by the company does; rate it `government` /
  medium.
- **A brand is not a company.** When a source names only a brand ("X is a ByteDance platform")
  and no legal entity, the statement says so, the fact is `medium` at most, and its `scope` is
  the brand. A passing mention (a biography, a press release about a launch) with no chain of
  companies to the SDK's owner is `low`: reported, not confirmed.
- **Two addresses: offices or a dispute?** An address the company itself gives in a current
  filing or a current LEI record is an office. Record each as its own `country_hq` fact and say
  "two offices, not a dispute" in the note. Use `conflicts_with` only when two sources make
  claims about the same thing at the same date that cannot both be true. A government or court
  saying where a company is run from, when the company has not said so itself, is such a claim
  (ByteDance): both sides are kept, and the status is "review".
- **What is not a headquarters.** Two kinds of address say where papers are served, not where a
  company is run: a registered-agent or PO box address, and the "principal place of business in
  Hong Kong" that a foreign company names because it is registered or listed there. Do not record
  the second as `country_hq`, even when GLEIF gives it as the headquarters address; mention it in
  the note. The same rule holds for every company (Tencent, Kuaishou, Mobvista).
- **A copyright line is a medium owner fact.** A copyright line naming a legal company, in the
  SDK's own licence file, notice file or official SDK documentation, supports an `owner` fact at
  `medium`, never `high`. Words added to the name ("a Tencent company") name a brand, not a chain
  of companies: a parent from them is `medium` at most (see "A brand is not a company"). The same
  rule holds for every SDK (MMKV, Onfido, Datadog).
- **A listed company with no parent.** A company that files its own annual report as a listed
  registrant (an SEC Form 10-K or 20-F, or a stock exchange annual report) and names no parent
  company is its own top company: an `ultimate_parent` fact naming the company itself, sourced to
  that report. People who control it by votes (founders) do not change this: there is no company
  above it.
- **"No parent" needs a source that says so.** GLEIF lets a company give a reason for naming no
  parent. `NATURAL_PERSONS` (people control it, with no company in between) and
  `NO_KNOWN_PERSON` (nobody controls it) support an `ultimate_parent` fact naming the company
  itself. `NON_CONSOLIDATING`, `NO_LEI` and `NON_PUBLIC` do not: write
  `No consolidating parent reported (GLEIF: NON_CONSOLIDATING)`, and the status stays "parent not
  recorded" until a filing settles it (see "A listed company with no parent").
- **Same owner, same parents.** Two SDKs with the same owner company carry the same parent facts;
  the validator checks this.
- **Dated.** Every fact has the day it was read. Former owners stay, with `valid_to`, so the
  history is visible and never shown as current.
- **Corrections.** If a fact is wrong or out of date, see [CORRECTIONS.md](../CORRECTIONS.md).
  We reply with the sources we checked and change the fact if they support it.

Do not copy data from share-alike or non-commercial datasets.

## Review

**How the facts were gathered.** The maintainer collected the facts with the help of AI
research tools. Each fact was read from the source it cites on the `retrieved` date and written
as one checkable statement. The validator checks form (a source link, a date, the kind of
source a confidence level needs, LEI check digits, the same countries for one company in
every file); it cannot check that a source supports a statement.

**Review status today: no fact has been checked by a second person.** Each fact may record
who checked it against its source (`reviewed_by`) and when (`reviewed`); at present the field
is empty on every fact. Treat a fact as a sourced lead: open its link before you rely on it,
and tell us if it is wrong ([CORRECTIONS.md](../CORRECTIONS.md)).

**Goal: a two-person rule.** A fact that names a country on a list in `countries.toml`, every
high-confidence fact and every US-list link should be checked by two people, neither of them
its author. Write names in `reviewed_by` only after the check; never fill it in advance.
Reviews older than 12 months count as missing.
