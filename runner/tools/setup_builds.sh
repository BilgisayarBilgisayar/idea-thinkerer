#!/usr/bin/env bash
# Build tools for the apps the idea thinkerer makes (NEXT-PLAN 4b): Android (.apk) and Windows (.exe)
# from Ubuntu. Run once as root:  wsl -d Ubuntu-24.04 -u root -- bash /mnt/c/Projects/_claude/runner/tools/setup_builds.sh [user]
# Installs: JDK 17, Android SDK (command-line tools, platform tools, platforms 35 and 36, build tools,
# emulator + an x86_64 system image), Gradle, .NET SDK (LTS), Go. Safe to run again.
set -euo pipefail
USER_NAME="${1:-$(id -nu 1000)}"   # default: Ubuntu's first user, the one runs use
SDK=/opt/android-sdk
GRADLE_VERSION=8.14.3
CMDLINE_ZIP=commandlinetools-linux-13114758_latest.zip

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq openjdk-17-jdk-headless unzip wget curl ca-certificates golang-go \
    libpulse0 libnss3 libxcomposite1 libxcursor1 libxi6 libxtst6 libasound2t64 libgl1 >/dev/null

# Android SDK
if [ ! -x "$SDK/cmdline-tools/latest/bin/sdkmanager" ]; then
  mkdir -p "$SDK/cmdline-tools"
  cd /tmp
  wget -q "https://dl.google.com/android/repository/$CMDLINE_ZIP" -O cmdline.zip
  rm -rf cmdline-tools && unzip -q cmdline.zip
  rm -rf "$SDK/cmdline-tools/latest" && mv cmdline-tools "$SDK/cmdline-tools/latest"
fi
SM="$SDK/cmdline-tools/latest/bin/sdkmanager"
yes | "$SM" --sdk_root="$SDK" --licenses >/dev/null || true
"$SM" --sdk_root="$SDK" --install "platform-tools" "platforms;android-35" "platforms;android-36" \
    "build-tools;35.0.0" "build-tools;36.0.0" "emulator" "system-images;android-35;google_apis;x86_64" >/dev/null

# Gradle
if [ ! -x "/opt/gradle-$GRADLE_VERSION/bin/gradle" ]; then
  cd /tmp
  wget -q "https://services.gradle.org/distributions/gradle-$GRADLE_VERSION-bin.zip" -O gradle.zip
  unzip -q -o gradle.zip -d /opt
fi
ln -sf "/opt/gradle-$GRADLE_VERSION/bin/gradle" /usr/local/bin/gradle

# .NET SDK (LTS) for Windows programs: dotnet publish -r win-x64 works from Linux
if [ ! -x /opt/dotnet/dotnet ]; then
  cd /tmp
  wget -q https://dot.net/v1/dotnet-install.sh -O dotnet-install.sh
  bash dotnet-install.sh --channel LTS --install-dir /opt/dotnet >/dev/null
fi
ln -sf /opt/dotnet/dotnet /usr/local/bin/dotnet

# Everyone's environment, and the user may use the emulator's hardware acceleration
cat > /etc/profile.d/idea-thinkerer-builds.sh <<EOP
export ANDROID_HOME=$SDK
export ANDROID_SDK_ROOT=$SDK
export JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
export DOTNET_ROOT=/opt/dotnet
export DOTNET_CLI_TELEMETRY_OPTOUT=1
export PATH=\$PATH:$SDK/cmdline-tools/latest/bin:$SDK/platform-tools:$SDK/emulator
EOP
chown -R "$USER_NAME:$USER_NAME" "$SDK"
usermod -aG kvm "$USER_NAME"
echo "done"
