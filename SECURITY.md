# 🔐 Security policy

## Supported versions

sdklens is before 1.0. Security fixes go into the latest release only.

| Version | Supported |
|---|---|
| latest 0.x release | yes |
| older releases | no |
| `main` branch | fixes land here first |

## Reporting a vulnerability

Please report security problems privately. Do not open a public issue.

Open a [private security advisory](https://github.com/msr2604/mobile-sdklens/security/advisories/new)
on this repository (GitHub's private vulnerability reporting). Only the maintainers can see it.

Include the sdklens version, your operating system and Python version, the command you ran,
and a way to reproduce the problem. If it needs an input file, send a small **synthetic** file
that triggers it, not someone else's app.

We aim to acknowledge reports within 5 business days and to agree a disclosure date with you.
We credit reporters in the advisory unless you ask us not to.

## Scope

sdklens reads untrusted input. The most important part of its attack surface is the code that
parses it:

- archives: APK, AAB, IPA and zip files (size bombs, path traversal, malformed entries);
- binary formats: DEX, Android binary and protobuf XML, Mach-O, Hermes bytecode, Dart
  snapshots, property lists;
- source files: lock files, build files and version catalogs read by `--source`;
- `sdklens.toml` config files and the registry TOML files.

In scope: a crafted input that makes sdklens write outside its output path, execute code, read
files it was not given, hang, or use unbounded memory or disk; and anything in the GitHub Action
(`action.yml`) or the release workflow that could leak tokens or run untrusted code.

The same private form also takes private registry corrections (title starting "Correction:",
see [CORRECTIONS.md](CORRECTIONS.md)) and conduct reports (title starting "Conduct:").

Out of scope: wrong or missing findings (please open a
[detection problem](https://github.com/msr2604/mobile-sdklens/issues/new?template=detection.yml)
issue), and wrong registry facts (see [CORRECTIONS.md](CORRECTIONS.md)).

## Handling apps safely

- sdklens never runs, installs or builds the app or project it scans. If you build an app from
  source in order to scan it, build scripts can run any code: use a container or a disposable
  machine ([docs/source-builds.md](docs/source-builds.md)).
- Scan untrusted apps in a disposable environment with limited privileges, like any other
  untrusted file.
- Do not upload other people's apps to issues, pull requests or advisories.

## Config files in CI

A `sdklens.toml` config file can replace the registry and point sdklens at other files
([docs/configuration.md](docs/configuration.md)), so whoever can change it can change the
results. sdklens never reads a config file next to the scanned app or inside a scanned
folder, but it does read `sdklens.toml` in the folder it is run from otherwise.

- The GitHub Action reads no config file from the workspace unless the workflow names one with
  the `config` input ([docs/github-action.md](docs/github-action.md)). On a pull request the
  workspace holds the pull request's files.
- If you run `sdklens scan` yourself in a checkout you do not trust, pass `--config` with a file
  you control. An empty file means no settings.
