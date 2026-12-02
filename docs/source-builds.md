# Building an app from source, then scanning it

sdklens does not build apps. It reads finished apps, and it reads source without running it
([source.md](source.md)). When you need the finished app and only have the source, build it
yourself with the recipe below, then scan the output. This page is a documented, reproducible
recipe; nothing here runs automatically.

> **Security: build scripts run arbitrary code.** A Gradle build (`build.gradle`,
> `build.gradle.kts`, `settings.gradle`, plugins, the Gradle wrapper), `npm install` scripts,
> CocoaPods `Podfile`s and Xcode build phases can run any command with your user's rights. Build
> untrusted source **only in a disposable container or VM**: no home folder, no SSH keys, no
> cloud credentials, no signing keys, no Docker socket mounted. Throw the container away
> afterwards.

## Android, in a container

Needs Docker (or Podman, with the same commands). The image is in
[`contrib/android-build/Dockerfile`](../contrib/android-build/Dockerfile): a JDK, the Android
command-line tools (checked against a SHA-256), one platform and build-tools version, and an
unprivileged `builder` user. Set `ANDROID_PLATFORM` and `ANDROID_BUILD_TOOLS` to the app's
`compileSdk` and build tools.

The build runs in two steps. The first fetches dependencies with the network on; the second
builds with **no network at all** (`--network none`, Gradle `--offline`), from the cache the
first step filled. The first step still runs the project's build scripts (Gradle must evaluate
them to know what to fetch), so it is just as untrusted: it runs in the same throwaway
container, with nothing mounted but a copy of the source and the cache volume.

```sh
# 0. Build the image once (pin the base image by digest for a reproducible image).
docker build -t sdklens-android-build \
  --build-arg ANDROID_PLATFORM=android-35 --build-arg ANDROID_BUILD_TOOLS=35.0.0 \
  contrib/android-build

# 1. A throwaway copy of the source, owned by the container's user (uid 1000).
git clone --depth 1 --branch v1.2.3 https://example.com/app.git work
#    Check the Gradle wrapper before you run it: compare gradle/wrapper/gradle-wrapper.jar's
#    SHA-256 with the published checksum for its Gradle version (https://gradle.org/release-checksums/).
docker volume create sdklens-gradle-cache

# 2. Fetch: resolve and download dependencies (network on), and save the exact dependency
#    tree for sdklens. --no-daemon so nothing keeps running.
docker run --rm --cap-drop ALL --security-opt no-new-privileges \
  -v "$PWD/work:/work" -v sdklens-gradle-cache:/home/builder/.gradle \
  sdklens-android-build \
  sh -c './gradlew --no-daemon :app:dependencies --configuration releaseRuntimeClasspath > deps.txt \
         && ./gradlew --no-daemon :app:assembleRelease --dry-run'

# 3. Build with no network, from the cache only.
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges \
  -v "$PWD/work:/work" -v sdklens-gradle-cache:/home/builder/.gradle \
  sdklens-android-build \
  ./gradlew --no-daemon --offline :app:assembleRelease

# 4. Scan the output, and compare it with the source and the resolved tree.
sdklens scan work/app/build/outputs/apk/release/*.apk \
  --source work --gradle-deps work/deps.txt --format markdown -o report.md

# 5. Clean up.
docker volume rm sdklens-gradle-cache && rm -rf work
```

Notes:

- If step 3 fails because something was not fetched in step 2 (some plugins download tools only
  while building), run step 3 once with the network on in a fresh throwaway container, then run
  it again with `--network none` to confirm the build is offline-clean.
- Flavours: build the variant you want to check (`:app:assembleFdroidRelease`) and save that
  variant's classpath (`--configuration fdroidReleaseRuntimeClasspath`).
- A release build without signing keys gives `app-release-unsigned.apk`; sdklens scans it as it
  is. Never mount real signing keys into the container.
- Flutter and React Native apps need their own toolchain (Flutter SDK, Node.js) in the image,
  and `flutter pub get` / `npm ci` in the fetch step. The same two-step rule applies.

## iOS: macOS and Xcode only

iOS apps can only be built on macOS with Xcode, so there is no container recipe. Use a
disposable macOS VM (for example a fresh virtual machine or a CI runner you throw away), never
your own account, for untrusted source.

```sh
# Dependencies first (CocoaPods runs the Podfile, which is Ruby code).
pod install                       # or: xcodebuild -resolvePackageDependencies -workspace ...

# An archive without code signing.
xcodebuild archive \
  -workspace App.xcworkspace -scheme App -configuration Release \
  -destination 'generic/platform=iOS' -archivePath build/App.xcarchive \
  CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY=""

# Scan the .app inside the archive, and compare it with the source.
sdklens scan build/App.xcarchive/Products/Applications/App.app --source . --format markdown
```

An app built this way is not encrypted by the App Store, so every binary is readable. It is
also not the build users got: settings in a CI pipeline, or a different commit, can make it
differ. The comparison with the source shows such differences.
