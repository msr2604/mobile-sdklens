## What and why

<!-- One or two sentences. Link the issue if there is one: "Fixes #123". -->

## Kind of change

- [ ] Bug fix
- [ ] New feature or behaviour change
- [ ] Registry: new SDK or new signals
- [ ] Registry: ownership facts or settings
- [ ] Docs only

## Checklist

- [ ] `ruff check src tests && ruff format --check src tests`, `mypy src tests` and `pytest` pass
- [ ] `sdklens registry validate` passes
- [ ] Tests added or updated (synthetic inputs only, no real apps)
- [ ] No new import across module boundaries (see CONTRIBUTING.md, Architecture)
- [ ] `CHANGELOG.md` updated under `Unreleased`, if a user would notice the change
- [ ] Commits are signed off (`git commit -s`)

## For registry changes

- [ ] Every new or changed fact has a primary source link, a source type, and the date it was read
- [ ] Statements say what the source says; no labels, motives or allegations
- [ ] Confidence follows the rules in CONTRIBUTING.md
- [ ] Signals were checked against the vendor's published artifact (link below)
- [ ] For facts naming a listed country, and high-confidence owner/parent/country changes: I opened each source and it says what the fact says (a second reviewer is the goal; say below if there was one)

Sources:

<!-- One link per fact or signal. -->
