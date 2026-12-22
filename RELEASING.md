# Releasing sdklens

For maintainers. A release is a version tag; [release.yml](.github/workflows/release.yml)
checks, builds and publishes it. Nobody is asked before the upload, and a version on PyPI
cannot be replaced, so be sure before you push the tag.

## Once, before the first release

1. **PyPI.** Sign in to pypi.org and add a pending trusted publisher for the project
   `sdklens`: owner `msr2604`, repository `mobile-sdklens`, workflow `release.yml`,
   environment `pypi`.
2. **GitHub.** Settings > Environments: create `pypi`. To approve each publish by hand, add
   yourself there as a required reviewer.
3. **Zenodo.** Sign in to zenodo.org with GitHub and turn on the `mobile-sdklens` repository.
   Each GitHub release then gets a DOI; `.zenodo.json` gives the title, author and licence.
   The repository must be public for this.

## Each release

1. Pick the version (`0.x.0` for new features or output changes, `0.x.y` for fixes).
2. Set it in `src/sdklens/__init__.py` and in `CITATION.cff` (`version`), and set
   `date-released` in `CITATION.cff` to the release day.
3. In `CHANGELOG.md`, rename `Unreleased` to `[0.x.0] - YYYY-MM-DD` and add an empty
   `Unreleased` above it.
4. Rebuild the examples (`python docs/examples/make_examples.py`) so their footers show the new
   version, and run every check in [CONTRIBUTING.md](CONTRIBUTING.md#checks).
5. Merge that as one pull request ("Release 0.x.0").
6. Tag the merge commit and push the tag: `git tag -a v0.x.0 -m "sdklens 0.x.0"`, then
   `git push origin v0.x.0`. The upload to PyPI follows on its own. It stops if the
   tagged commit is not on `main`, if lint, types, tests or the registry check fail, or if the
   tag does not match the package version.
7. On GitHub, make a release from the tag with the changelog section as its notes. Zenodo
   mints the DOI from it.
8. After the first DOI: add it to `CITATION.cff` (`doi`) and to the README's citing line.

## Registry dataset DOI

The registry is cited apart from the tool. Once a year, or after a large registry change,
upload `src/sdklens/registry/data/` as a Zenodo dataset (CC-BY-4.0) with the registry version
(for example 2026.12.10) and its content hash, and add that DOI to the `references` entry in
`CITATION.cff`.
