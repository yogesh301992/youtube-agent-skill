#!/bin/bash
# Pocket AI Tricks - everything in one go, for a Linux server (Ubuntu / Debian, x86_64).
#   curl -fsSL https://raw.githubusercontent.com/yogesh301992/youtube-agent-skill/claude/practical-knuth-sup17d/pipeline/install-linux.sh | bash
# Safe to run again. Needs sudo for system packages. The virtual phone needs KVM (checked below).
set -e
BRANCH="claude/practical-knuth-sup17d"
REPO="https://github.com/yogesh301992/youtube-agent-skill.git"
DIR="$HOME/youtube-agent-skill"
SDK="$HOME/android-sdk"
say() { printf '\n\033[1;31m==>\033[0m \033[1m%s\033[0m\n' "$1"; }

main() {
command -v apt-get >/dev/null || { echo "This installer is for Ubuntu/Debian (apt). Tell Claude your distro."; exit 1; }
ARCH="$(uname -m)"

say "1/7 Checking virtualization (KVM) for the virtual phone"
EMU=yes
if [ ! -e /dev/kvm ]; then
  EMU=no
  cat <<'MSG'
  No /dev/kvm on this server, so the virtual Android phone cannot run here.
  Most cloud VMs don't offer it; dedicated (bare-metal) servers, and some providers with
  "nested virtualization" switched on, do. Everything else (building, captions, uploading)
  will still be installed. Recording would then run on your Mac instead (install-mac.sh).
MSG
elif [ "$ARCH" != "x86_64" ]; then
  echo "  KVM found, but this is $ARCH. The emulator is best supported on x86_64; it will try anyway."
else
  echo "  KVM found."
fi

say "2/7 System packages (asks for your sudo password)"
sudo apt-get update -qq
sudo apt-get install -y -qq git curl unzip python3 python3-venv python3-pip ffmpeg fonts-dejavu-core
if [ "$EMU" = yes ]; then
  sudo apt-get install -y -qq openjdk-17-jdk-headless libpulse0 libgl1 libnss3 libxcomposite1 \
    libxcursor1 libxdamage1 libxi6 libxtst6 libxkbfile1 libxrandr2 libdrm2 libgbm1
  sudo apt-get install -y -qq libasound2t64 2>/dev/null || sudo apt-get install -y -qq libasound2 || true
  getent group kvm >/dev/null && sudo usermod -aG kvm "$USER" || true
fi

say "3/7 Your pipeline (into $DIR)"
if [ -d "$DIR/.git" ]; then
  git -C "$DIR" fetch -q origin "$BRANCH" && git -C "$DIR" checkout -q "$BRANCH" && git -C "$DIR" pull -q --ff-only origin "$BRANCH"
else
  git clone -q -b "$BRANCH" "$REPO" "$DIR"
fi
cd "$DIR/pipeline"
mkdir -p "$HOME/inbox"

say "4/7 Python packages"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt
[ -f config.json ] || cp config.example.json config.json

if [ "$EMU" = yes ]; then
  say "5/7 Android SDK and the virtual phone (downloads about 3 GB the first time)"
  export ANDROID_HOME="$SDK" ANDROID_SDK_ROOT="$SDK"
  if [ ! -x "$SDK/cmdline-tools/latest/bin/sdkmanager" ]; then
    ZIP=$(curl -fsSL https://dl.google.com/android/repository/repository2-3.xml \
          | grep -o 'commandlinetools-linux-[0-9]*_latest.zip' | sort -t- -k3 -n | tail -1)
    ZIP=${ZIP:-commandlinetools-linux-11076708_latest.zip}
    tmp=$(mktemp -d)
    curl -fsSL "https://dl.google.com/android/repository/$ZIP" -o "$tmp/t.zip"
    unzip -q "$tmp/t.zip" -d "$tmp"
    mkdir -p "$SDK/cmdline-tools" && rm -rf "$SDK/cmdline-tools/latest"
    mv "$tmp/cmdline-tools" "$SDK/cmdline-tools/latest" && rm -rf "$tmp"
  fi
  export PATH="$SDK/cmdline-tools/latest/bin:$SDK/emulator:$SDK/platform-tools:$PATH"
  if [ "$ARCH" = "x86_64" ]; then ABI=x86_64; else ABI=arm64-v8a; fi
  IMAGE="system-images;android-35;google_apis_playstore;$ABI"
  yes | sdkmanager --licenses >/dev/null 2>&1 || true
  sdkmanager "platform-tools" "emulator" "$IMAGE"
  if [ ! -d "$HOME/.android/avd/pocket.avd" ]; then
    echo no | avdmanager create avd -n pocket -k "$IMAGE" -d pixel_7
    printf 'hw.keyboard=yes\ndisk.dataPartition.size=8G\nhw.audioInput=no\n' >> "$HOME/.android/avd/pocket.avd/config.ini"
  fi
else
  say "5/7 Skipping the virtual phone (no KVM)"
fi

say "6/7 Shell shortcuts"
if ! grep -q 'pocket-ai-pipeline' "$HOME/.bashrc" 2>/dev/null; then
  cat >> "$HOME/.bashrc" <<RC

# pocket-ai-pipeline
export ANDROID_HOME="$SDK" ANDROID_SDK_ROOT="$SDK"
export PATH="\$ANDROID_HOME/cmdline-tools/latest/bin:\$ANDROID_HOME/emulator:\$ANDROID_HOME/platform-tools:\$PATH"
# start the virtual phone with no window (the server has no screen), wait until it has booted
pocket-phone() {
  pgrep -f "avd pocket" >/dev/null && { echo "already running"; return; }
  nohup emulator -avd pocket -no-window -no-audio -no-boot-anim -gpu swiftshader_indirect >"\$HOME/emulator.log" 2>&1 &
  echo "starting..."; adb wait-for-device
  until [ "\$(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = 1 ]; do sleep 3; done
  echo "phone ready"
}
pocket-stop() { adb emu kill; }
alias pocket='cd "$DIR/pipeline" && source .venv/bin/activate'
RC
fi

say "7/7 Checking everything"
.venv/bin/python pipe.py check

IP=$(hostname -I 2>/dev/null | awk '{print $1}')
ME="${USER:-$(whoami)}"
cat <<DONE

Installed. From your Mac:

  1. Work in VS Code on the server: install the "Remote - SSH" extension, connect to
     $ME@${IP:-your-server}, open the folder $DIR/pipeline.
     Claude Code works the same there (install it in the remote window if VS Code asks).

DONE
if [ "$EMU" = yes ]; then cat <<DONE
  2. See the virtual phone, for the one-time sign-ins (Google Play, the Google app, ChatGPT):
       On the server:  pocket-phone
       On the Mac:     brew install scrcpy android-platform-tools && adb kill-server
                       ssh -CN -L5037:localhost:5037 -L27183:localhost:27183 $ME@${IP:-your-server} &
                       scrcpy --force-adb-forward
     A window with the phone opens on your Mac. Sign in, install the apps, then close it.
DONE
fi
cat <<DONE

  3. Photos and voice memos: AirDrop them to the Mac, then drag them into the "inbox" folder
     in VS Code's file list ($HOME/inbox), and run  /make-week ~/inbox

DONE
[ "$EMU" = yes ] && echo "Log out and back in once (so the kvm group applies), then run: pocket-phone"
}

# everything is inside main so that, when piped from curl, the whole script is read before it runs
main "$@"
