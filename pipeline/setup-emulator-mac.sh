#!/bin/bash
# One-time setup of a virtual Android phone on a Mac. Takes 10-20 minutes (downloads about 3 GB).
set -e
command -v brew >/dev/null || { echo "Install Homebrew first: https://brew.sh"; exit 1; }
brew install openjdk@17
brew install --cask android-commandlinetools android-platform-tools
export JAVA_HOME="$(brew --prefix openjdk@17)/libexec/openjdk.jdk/Contents/Home"
export ANDROID_HOME="$(brew --prefix)/share/android-commandlinetools"
if [ "$(uname -m)" = "arm64" ]; then ABI=arm64-v8a; else ABI=x86_64; fi
IMAGE="system-images;android-35;google_apis_playstore;$ABI"
yes | sdkmanager --licenses >/dev/null
sdkmanager "platform-tools" "emulator" "$IMAGE"
echo no | avdmanager create avd -n pocket -k "$IMAGE" -d pixel_7 --force
# a phone-sized screen with Google Play, enough storage for apps
CFG="$HOME/.android/avd/pocket.avd/config.ini"
{ echo "hw.keyboard=yes"; echo "disk.dataPartition.size=8G"; } >> "$CFG"
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
cat <<MSG

Done. Add these two lines to ~/.zshrc so the tools are always found:
  export ANDROID_HOME="$ANDROID_HOME"
  export PATH="\$ANDROID_HOME/emulator:\$ANDROID_HOME/platform-tools:\$PATH"

Start the phone:   emulator -avd pocket
Then, by hand, once: sign in to Google Play, install the apps the videos use
(Google, ChatGPT / Gemini / Claude), sign in to them, and finish their welcome screens.
MSG
