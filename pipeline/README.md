# Video pipeline

Claude Code in VS Code writes each video. One command then turns your phone recordings into a
finished video with your voice, captions and a thumbnail, and uploads it to YouTube as **private**.
You watch it and press Publish.

```
/new-video        Claude writes the script + shot list
   you            record the screen (and your voice) on your phone, copy the files over
/make-video s4-…  voice → captions → final.mp4 (+ thumbnail)
   you            watch final.mp4
/upload-video s4-…   uploads as private → you press Publish in Studio
```

## Mac: one command does all of it

Paste this into Terminal (Spotlight → "Terminal"). It installs everything, downloads this folder
to `~/youtube-agent-skill`, sets up the virtual Android phone, and opens VS Code. It takes 20–40
minutes the first time and is safe to run again.

```bash
curl -fsSL https://raw.githubusercontent.com/yogesh301992/youtube-agent-skill/claude/practical-knuth-sup17d/pipeline/install-mac.sh | bash
```

The rest of this page is the same thing step by step, plus Windows.

## Linux server: one command

On an Ubuntu or Debian server (x86_64):

```bash
curl -fsSL https://raw.githubusercontent.com/yogesh301992/youtube-agent-skill/claude/practical-knuth-sup17d/pipeline/install-linux.sh | bash
```

It installs the pipeline into `~/youtube-agent-skill` and, if the server has KVM (`ls /dev/kvm`),
an Android emulator that runs with no window. Work on it from your Mac with VS Code's **Remote -
SSH** extension, so Claude Code runs on the server. Use `pocket-phone` to start the virtual phone
and `pocket-stop` to stop it. To see the phone once for the sign-ins, use scrcpy over SSH (the
installer prints the exact commands). Drag AirDropped memos and photos into `~/inbox` in VS Code,
then run `/make-week ~/inbox`.

No KVM (most cloud VMs): everything except recording works on the server, and the recording runs
on the Mac.

## One-time setup (about 30 minutes)

### 1. Install the tools

**Windows** (PowerShell):
```powershell
winget install Git.Git Python.Python.3.12 Gyan.FFmpeg Microsoft.VisualStudioCode
```
**Mac** (Terminal, needs [Homebrew](https://brew.sh)):
```bash
brew install git python ffmpeg
brew install --cask visual-studio-code
```
Close and reopen the terminal afterwards so the new commands are found.

### 2. Get this folder and install Claude Code

```bash
git clone -b claude/practical-knuth-sup17d https://github.com/yogesh301992/youtube-agent-skill.git
cd youtube-agent-skill/pipeline
python3 -m venv .venv          # a private Python for the pipeline
.venv/bin/pip install -r requirements.txt
```

In VS Code: Extensions → search **Claude Code** → Install → sign in.
Then **File → Open Folder → `youtube-agent-skill/pipeline`**. Claude reads `CLAUDE.md` there and
gets the `/new-video`, `/record-video`, `/make-video`, `/upload-video` and `/plan-week` commands.

### 3. Check it

```bash
.venv/bin/python pipe.py check
```
(On Windows the path is `.venv\Scripts\python`.)

### 4. Choose the voice

Copy `config.example.json` to `config.json` and set `voice_mode`:

| voice_mode | you record | needs |
|---|---|---|
| `own` (default) | your voice, reading the script | nothing |
| `changer` | your voice, then it's swapped to another voice/accent | ElevenLabs paid plan |
| `tts` | nothing; the voice is generated from the script | ElevenLabs paid plan |

For `changer` or `tts`: in ElevenLabs, pick a voice and copy its **voice ID** into
`elevenlabs_voice_id`. Create an API key (Profile → API keys) and save it as an environment
variable, never in a file you share:

- Windows: `setx ELEVENLABS_API_KEY "your-key"` (then reopen VS Code)
- Mac: add `export ELEVENLABS_API_KEY="your-key"` to `~/.zshrc`

AI voices are marked as altered content on upload. That doesn't stop monetization, but a fully
generated voice raises the risk of a rejection for "inauthentic content". `own` or `changer` is safer.

### 5. YouTube upload access (optional: you can upload final.mp4 by hand instead)

1. Go to console.cloud.google.com and create a project ("pocket-ai-uploader").
2. APIs & Services → Library → **YouTube Data API v3** → Enable.
3. OAuth consent screen → External → fill in the app name and your email → add **your own Google
   account** under Test users.
4. Credentials → Create credentials → OAuth client ID → **Desktop app** → Download JSON.
5. Rename it `client_secret.json` and put it in this `pipeline/` folder.

The first upload opens a browser to sign in. Two limits to know:
- **New, unaudited API projects can only upload private videos.** That's fine here, because
  you publish from Studio anyway. To lift it, Google has an API audit form, but you don't need it.
- While the consent screen is in "Testing", the sign-in expires after 7 days. If an upload says the
  token expired, delete `token.json` and run it again.

## Recording, every video

1. Run `/new-video` in Claude Code. It gives you a shot list and the lines to read.
2. On your phone: turn on Do Not Disturb, screen-record each shot (one file per shot is easiest),
   and record your voice reading the script in the Voice Recorder app.
3. Copy the files to the computer (USB cable, Google Drive, Nearby Share or AirDrop):
   - screen recordings → `videos/<slug>/clips/`, named `01.mp4`, `02.mp4`, ... in order
   - voice → `videos/<slug>/voice_raw.m4a` (any of m4a, mp3, wav works)
4. Run `/make-video <slug>` and watch `videos/<slug>/final.mp4`.
5. Run `/upload-video <slug>` and press Publish in Studio.

What `make` does: cleans up the voice (pauses over 0.4 s cut to 0.25 s, loudness set for YouTube),
times captions to the speech, fits your clips to the voice length (speeding up or slowing down
between 2x and 0.5x, then holding the last frame), fills empty space with a blurred copy instead of
black bars, burns in captions and the hook text, and exports 1080p.

For captions timed to the exact words (useful if you change words while recording), also run
`pip install faster-whisper`. It downloads a speech model the first time. Without it, captions are
spread across the voice by word length, which is close for a script read as written.

## Automatic recording (no phone needed)

`record.py` runs a virtual Android phone (the free Android emulator) on your Mac and taps through
each trick by itself, screen-recording every shot into `clips/`. Taps show as dots, and the status
bar reads 12:00 with full battery.

One-time setup (10-20 minutes, about 3 GB download):
```bash
./setup-emulator-mac.sh
emulator -avd pocket
```
In the virtual phone, **by hand, once**: sign in to Google Play, install the Google app and an AI
chat app (ChatGPT, Gemini or Claude), sign in, and get past their welcome screens. Claude never
types passwords.

Then, for each video:
```
/record-video s1-menu-translate    Claude writes the tap steps, tests each one, then records
/make-video s1-menu-translate
```
The virtual phone has no camera or microphone, so camera tricks use a photo from its gallery.
Take those photos (a menu, your notes, your fridge) on your iPhone and AirDrop them into `assets/`.

With `"voice_mode": "tts"` in config.json, nothing needs you except the photos and pressing
Publish. That's the setup YouTube is most likely to reject for monetization as "inauthentic". The
safer setup: record the voice yourself on your iPhone (Voice Memos, 5 minutes) and automate the rest.

Apps change their buttons. When a recording fails, the screen is saved as `failed.png`, and
`/record-video` fixes the steps.

## The weekly routine (about 1 hour, once a week)

```
/plan-week          Claude reads last week's numbers and writes next week's videos + a recording sheet
   you              AirDrop plans/recording-sheet.html to your iPhone, record one Voice Memo per video
                    (rename each to its code: s4, s5 ...), take the photos it lists, AirDrop all of it back
/make-week          files everything, records the screens, builds every video, sets one publish date a day
   you              watch them at 2x, upload in Studio with those dates (about 10 minutes)
```


## Files

| file | what it is |
|---|---|
| `pipe.py` | voice, captions, build, thumbnail, upload: standard Python + ffmpeg |
| `record.py` | drives the Android emulator and records the screen |
| `setup-emulator-mac.sh` | one-time emulator install on a Mac |
| `assets/` | your photos for camera tricks |
| `CLAUDE.md` | Claude's instructions: rules, the video.json format, how to plan |
| `.claude/commands/` | the four slash commands |
| `videos/` | one folder per video; week 1's four are already written |
| `analytics/` | drop Studio screenshots or CSV exports here for `/plan-week` (not committed) |

Your recordings, voice, keys and finished videos are in `.gitignore` and stay on your computer.
