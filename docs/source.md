# Reading an app's source

`sdklens scan --source DIR` reads a project's dependency files and searches its code for known
settings. It never builds, installs or runs anything, and never executes or imports a file from
the project. With an app as well, it compares the two:

```
sdklens scan app.apk --source ~/code/my-app            # app and source, compared
sdklens scan --source ~/code/my-app                    # the source alone
sdklens scan ~/code/my-app                             # same: a project folder is read as source
sdklens scan app.apk --source ~/code/my-app --gradle-deps deps.txt   # with the exact Gradle tree
```

The JSON fields (`source`, `comparison`, settings with status `in_source`) are in
[output-schema.md](output-schema.md). To build the app from source yourself, safely, see
[source-builds.md](source-builds.md).

## What is read

| Ecosystem | Files | Exact? |
|---|---|---|
| Gradle | `gradle.lockfile` (per project; also `buildscript-gradle.lockfile` and legacy `gradle/dependency-locks/<configuration>.lockfile`) | yes: resolved versions per configuration |
| Gradle | a saved `./gradlew :app:dependencies` report (`--gradle-deps FILE`) | yes: the full resolved tree |
| Gradle | `gradle/*.versions.toml` (version catalogs: libraries, versions, bundles, `version.ref`) | declared |
| Gradle | `build.gradle`, `build.gradle.kts`, `gradle.properties` | declared, best effort (below) |
| CocoaPods | `Podfile.lock` (PODS, DEPENDENCIES) | yes |
| Swift Package Manager | `Package.resolved` (versions 1, 2 and 3, also inside `.xcodeproj` / `.xcworkspace`) | yes |
| Carthage | `Cartfile.resolved` | yes |
| Flutter / Dart | `pubspec.lock` (`direct main`, `direct dev`, `transitive`); `pubspec.yaml` | lock: yes |
| npm | `package-lock.json` / `npm-shrinkwrap.json` (lock file versions 1-3), `yarn.lock` (classic and berry), `pnpm-lock.yaml` (5, 6, 9); `package.json` | lock: yes |
| Cordova / Capacitor | `package.json` (and its `cordova.plugins`), `config.xml` `<plugin>`, plugins' `plugin.xml` (`<framework>` Maven entries, `<pod>` entries) | declared |

Folders that are never read: `node_modules`, `build`, `Pods`, `.gradle`, `.git`, `.dart_tool`,
`DerivedData`, `.build`, `Carthage` and similar caches. Every file has a size cap (64 MB for lock
files, 4 MB for build files, 1 MB for source files); the walk stops after 200,000 entries and
searches at most 20,000 source files. A file that cannot be read is listed under
`source.unreadable` and the rest go on: partial checkouts (no `node_modules`, missing
submodules) are fine.

YAML files are read by a small reader for the subset these files use (no PyYAML); XML files by
patterns, so a hostile file cannot expand entities.

### What ships and what does not

Each dependency has a `scope`. Only `runtime` and `transitive` ones are expected in the app:

- Gradle: `implementation`, `api`, `runtimeOnly` and their flavour or `release` forms ship.
  `test*`, `androidTest*` (tests), `debug*` (debug builds), `compileOnly`, `kapt`, `ksp`,
  `annotationProcessor`, `classpath` and anything in `buildscript { }` or a `buildSrc` /
  `build-logic` folder (build tools), and `platform(...)` BOMs do not. A flavour-prefixed
  configuration (`fdroidImplementation`) records the flavour; a declaration inside an `if` block
  is marked `conditional`.
- Kotlin Multiplatform: `commonMain` and `androidMain` dependencies are Android ones, `ios*Main`
  ones are iOS ones, `jvmMain`, `desktopMain`, `jsMain`... are `other_platform`, `*Test` are tests.
- Lock files and Gradle reports: `*RuntimeClasspath` configurations ship, except test and debug
  ones.
- pub: `direct dev` does not ship. npm: `devDependencies` and lock entries marked `dev` do not.
- Cordova: a plugin kept in the repository ships only if `package.json` or `config.xml` installs
  it.

### Gradle build files are read best effort

Build files are programs; sdklens reads them with patterns and does not run Gradle. It
understands string notation (`"g:a:v"`, `'g:a:v@aar'`), map notation
(`group: "g", name: "a", version: "v"`), version catalog accessors (`libs.x.y`,
`libs.bundles.z`), `platform(...)`, `$var` and `${var}` versions set by simple assignments
(`ext`, `val`, `def`, `extra`, `gradle.properties`), source set blocks and `if` blocks. It cannot
see dependencies added by convention plugins, loops, functions or included builds it does not
find, and it does not resolve transitive dependencies. Settings of other modules are not
followed: every build file in the folder is read, so a module the app does not include still
counts.

**The accurate path** is Gradle's own report. Run it yourself, in a sandbox (build scripts run
arbitrary code; see [source-builds.md](source-builds.md)), and give the saved text:

```
./gradlew :app:dependencies --configuration releaseRuntimeClasspath > deps.txt
sdklens scan app.apk --source . --gradle-deps deps.txt
```

Without `--configuration`, the report lists every configuration; sdklens uses the release
runtime classpaths (`releaseRuntimeClasspath`, `fdroidReleaseRuntimeClasspath`...) for what
ships, and skips constraints `(c)`; `a -> b` gives the version chosen; `(*)` and `(n)` are
understood. A dependency lock file (`./gradlew dependencies --write-locks`) is just as exact.

## Matching the registry

Registry SDKs list their package names in `lockfile_names` (`maven:group:artifact`,
`pod:Name`, `spm:identity`, `pub:name`, `npm:name`). A dependency matches on the exact name,
ignoring its version. `maven:group:*` names every artifact of a group. CocoaPods subspecs match
their pod; Swift package identities and Carthage repository names match `spm:` names without
regard to case. See [registry/README.md](../registry/README.md).

## The comparison

When an app and its source are both given:

- **In both**: declared and found. The two are read independently, so the finding becomes
  `high` confidence, with the source's evidence added.
- **Only in the source**: declared, not found in the app. The build may have removed it (a
  flavour, a patch, as F-Droid does), it may be only for tests, debug, build tools or the other
  platform, the shrinker may have renamed it, or sdklens missed it. `source_ships` and `hints`
  say which declarations would ship.
- **Only in the app**: found, not declared. Usually a transitive dependency (build files list
  direct ones only; give `--gradle-deps`), a library file kept in the project (listed in
  `source.vendored`), or one added by a build plugin.
- **Version differences**: both versions known and different.

## Settings made in code

For registry settings whose `where` starts with `code:` (for example AdMob's
`setTagForChildDirectedTreatment`, Crashlytics' `setCrashlyticsCollectionEnabled`), sdklens searches
`.kt`, `.java`, `.swift`, `.m`, `.mm`, `.dart`, `.js`, `.jsx`, `.ts` and `.tsx` files for the key
as a whole word. This is a token search, not a parser:

- a hit counts only when the same file names the SDK (its package prefix, framework, pod, pub or
  npm name: in practice, its import), so the same word in unrelated code is ignored;
- lines that start as comments are skipped, but code that never runs is not recognised;
- the value is reported when it is a literal (`true`, `1`, `"x"`, a constant such as
  `RequestConfiguration.TAG_FOR_CHILD_DIRECTED_TREATMENT_TRUE`, or `called` for a call with no
  argument); computed values are reported as found, without a value.

Such settings get status `in_source` with `file:line` (the kids report: `found_in_source`)
instead of "not visible in a built app". sdklens does not judge whether the value is the safer
one: compare it with the documented child-directed value (`safe_value` in the registry) and the vendor's `doc_url`.
