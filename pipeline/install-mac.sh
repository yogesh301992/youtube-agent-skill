#!/bin/bash
# Pocket AI Tricks - everything in one go, for a Mac (Apple Silicon or Intel).
#   curl -fsSL https://raw.githubusercontent.com/yogesh301992/youtube-agent-skill/claude/practical-knuth-sup17d/pipeline/install-mac.sh | bash
# Safe to run again: it skips what is already installed. Takes 20-40 minutes the first time.
set -e
BRANCH="claude/practical-knuth-sup17d"
REPO="https://github.com/yogesh301992/youtube-agent-skill.git"
DIR="$HOME/youtube-agent-skill"
say() { printf '\n\033[1;31m==>\033[0m \033[1m%s\033[0m\n' "$1"; }

main() {

[ "$(uname)" = "Darwin" ] || { echo "This installer is for macOS."; exit 1; }

say "1/7 Homebrew (the Mac app installer) - it may ask for your Mac password"
if ! command -v brew >/dev/null; then
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" </dev/tty
fi
if [ -x /opt/homebrew/bin/brew ]; then eval "$(/opt/homebrew/bin/brew shellenv)"; else eval "$(/usr/local/bin/brew shellenv)"; fi
grep -q 'brew shellenv' "$HOME/.zprofile" 2>/dev/null || echo "eval \"\$($(command -v brew) shellenv)\"" >> "$HOME/.zprofile"

say "2/7 Tools: git, Python, ffmpeg, Java, Android tools, VS Code"
brew install git python ffmpeg openjdk@17
brew install --cask android-commandlinetools android-platform-tools
[ -d "/Applications/Visual Studio Code.app" ] || brew install --cask visual-studio-code

say "3/7 Your pipeline (into $DIR)"
if [ -d "$DIR/.git" ]; then
  git -C "$DIR" fetch -q origin "$BRANCH" && git -C "$DIR" checkout -q "$BRANCH" && git -C "$DIR" pull -q --ff-only origin "$BRANCH"
else
  git clone -q -b "$BRANCH" "$REPO" "$DIR"
fi
cd "$DIR/pipeline"

say "4/7 Python packages"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt
[ -f config.json ] || cp config.example.json config.json

say "5/7 Virtual Android phone (downloads about 3 GB the first time)"
export JAVA_HOME="$(brew --prefix openjdk@17)/libexec/openjdk.jdk/Contents/Home"
export ANDROID_HOME="$(brew --prefix)/share/android-commandlinetools"
export PATH="$ANDROID_HOME/emulator:$ANDROID_HOME/platform-tools:$PATH"
if [ "$(uname -m)" = "arm64" ]; then ABI=arm64-v8a; else ABI=x86_64; fi
IMAGE="system-images;android-35;google_apis_playstore;$ABI"
yes | sdkmanager --licenses >/dev/null 2>&1 || true
sdkmanager "platform-tools" "emulator" "$IMAGE"
if [ ! -d "$HOME/.android/avd/pocket.avd" ]; then
  echo no | avdmanager create avd -n pocket -k "$IMAGE" -d pixel_7
  printf 'hw.keyboard=yes\ndisk.dataPartition.size=8G\n' >> "$HOME/.android/avd/pocket.avd/config.ini"
fi
if ! grep -q 'pocket-ai-pipeline' "$HOME/.zshrc" 2>/dev/null; then
  cat >> "$HOME/.zshrc" <<RC

# pocket-ai-pipeline
export JAVA_HOME="$JAVA_HOME"
export ANDROID_HOME="$ANDROID_HOME"
export PATH="\$ANDROID_HOME/emulator:\$ANDROID_HOME/platform-tools:\$PATH"
alias pocket-phone='emulator -avd pocket >/dev/null 2>&1 &'
RC
fi

say "6/7 Claude Code for VS Code"
CODE="/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"
"$CODE" --install-extension anthropic.claude-code --force >/dev/null 2>&1 \
  && echo "installed" || echo "could not install it automatically: in VS Code, open Extensions and install 'Claude Code'"

say "7/7 Checking everything"
.venv/bin/python pipe.py check

say "Starting the virtual phone and VS Code"
pgrep -f "avd pocket" >/dev/null || (nohup emulator -avd pocket >/dev/null 2>&1 &)
"$CODE" "$DIR/pipeline" >/dev/null 2>&1 || open -a "Visual Studio Code" "$DIR/pipeline"

cat <<'DONE'

All installed. Three things only you can do, once:

  1. In the phone window (it takes a minute or two to start): sign in to Google Play,
     install the Google app and ChatGPT (or Gemini), open each one, sign in, finish the welcome screens.
  2. In VS Code: click the Claude Code icon and sign in.
  3. Take a photo of a foreign-language menu on your iPhone, AirDrop it to the Mac and save it as
     ~/youtube-agent-skill/pipeline/assets/menu-french.jpg

Then type this in Claude Code:   /record-video s1-menu-translate

Next time, start the phone with:   pocket-phone
DONE
}

# everything is inside main so that, when piped from curl, the whole script is read before it runs
main "$@"
