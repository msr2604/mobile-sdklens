# A disposable image for building an Android app from source, so sdklens can scan the result.
# Recipe and security notes: docs/source-builds.md. Nothing in sdklens builds or runs this.
#
#   docker build -t sdklens-android-build contrib/android-build
#
# Pin the base image by digest for a reproducible image (docker pull, then use the digest).
FROM eclipse-temurin:17-jdk-jammy

# Android command-line tools. Check the version and SHA-256 against
# https://developer.android.com/studio#command-line-tools-only before you build; the build
# fails if the download does not match.
ARG CMDLINE_TOOLS_VERSION=11076708
ARG CMDLINE_TOOLS_SHA256=2d2d50857e4eb553af5a6dc3ad507a17adf43d115264b1afc116f95c92e5e258
# Match the app's compileSdk and build tools (see its build.gradle).
ARG ANDROID_PLATFORM=android-35
ARG ANDROID_BUILD_TOOLS=35.0.0

ENV ANDROID_HOME=/opt/android-sdk \
    ANDROID_SDK_ROOT=/opt/android-sdk \
    GRADLE_USER_HOME=/home/builder/.gradle
ENV PATH=${PATH}:${ANDROID_HOME}/cmdline-tools/latest/bin:${ANDROID_HOME}/platform-tools

RUN apt-get update \
    && apt-get install -y --no-install-recommends unzip ca-certificates curl git \
    && rm -rf /var/lib/apt/lists/*

RUN set -eux; \
    mkdir -p "${ANDROID_HOME}/cmdline-tools"; \
    curl -fsSL -o /tmp/tools.zip \
      "https://dl.google.com/android/repository/commandlinetools-linux-${CMDLINE_TOOLS_VERSION}_latest.zip"; \
    echo "${CMDLINE_TOOLS_SHA256}  /tmp/tools.zip" | sha256sum -c -; \
    unzip -q /tmp/tools.zip -d "${ANDROID_HOME}/cmdline-tools"; \
    mv "${ANDROID_HOME}/cmdline-tools/cmdline-tools" "${ANDROID_HOME}/cmdline-tools/latest"; \
    rm /tmp/tools.zip; \
    yes | sdkmanager --licenses > /dev/null; \
    sdkmanager "platforms;${ANDROID_PLATFORM}" "build-tools;${ANDROID_BUILD_TOOLS}" "platform-tools"

# Build as an unprivileged user. The project is mounted at /work; the Gradle cache lives in a
# named volume at /home/builder/.gradle so the offline build step can reuse what was fetched.
RUN useradd --create-home --uid 1000 builder \
    && chown -R builder:builder "${ANDROID_HOME}"
USER builder
WORKDIR /work

# No default command: each step in docs/source-builds.md names its own.
