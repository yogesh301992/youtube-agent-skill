# Handover: Pocket AI Tricks channel

Written at the end of the setup session, for the Claude Code session that takes over in VS Code.
Read this file and CLAUDE.md (the standing rules) before doing anything.

## The goal

The owner wants a monetized YouTube channel with as little of their own time as possible.
- Target: the YouTube Partner Program (1,000 subscribers + 4,000 watch hours in 12 months, or
  10M Shorts views in 90 days). The owner was told plainly that 45 days is unlikely, and that
  6-12 months is realistic with consistent posting and weekly improvement. 500 subscribers is
  the realistic early milestone.
- The owner's limits: **no new accounts created and no payments made by Claude.** No face on camera.
  English. About 1 hour a week of their time.
- They agreed to record their own voice (one sitting a week, about 20 minutes) because a fully
  AI-voiced channel is more likely to be rejected as "inauthentic content". If they switch to
  `voice_mode: tts` later, remind them of that risk once, then respect their choice.

## The channel

- Name: **Pocket AI Tricks** (the owner may not have created it yet; ask).
- Niche: free AI features on an ordinary phone, for people who aren't techy. Each video: show the
  result first, then where to tap, where it goes wrong, and a verdict.
- Rhythm: 6 Shorts (40-50 s) + 1 long video (6-10 min) a week, one published per day.

## The owner's equipment

- iPhone (no Android phone): used for Voice Memos and photos, AirDropped to the Mac.
- MacBook M1, with VS Code and Claude Code already installed.
- A Linux server, which they mainly use. **Unknown: whether it has KVM** (`ls /dev/kvm`). Ask
  if you don't know yet.
  - With KVM: everything, recording included, runs on the server. The emulator runs headless
    (`pocket-phone`, `pocket-stop`). The owner views it from the Mac with scrcpy over SSH, only
    for sign-ins.
  - Without KVM: build, captions, schedule and upload run on the server. Recording
    (`record.py` + emulator) has to run on the Mac (`install-mac.sh`).

## What exists (all in this folder, branch claude/practical-knuth-sup17d)

| file | does |
|---|---|
| `pipe.py` | voice cleanup (own / ElevenLabs changer / tts), captions (.ass, Whisper if installed), build (fit clips to voice, blur fill, zoom on taps, burn captions and hook), thumbnail, upload (private only), batch: `sheet`, `intake`, `status`, `schedule` |
| `record.py` | drives the Android emulator with uiautomator2: `inspect`, `screenshot`, `try`, `record`. Logs taps for the zoom |
| `install-mac.sh`, `install-linux.sh` | one-command installers |
| `.claude/commands/` | `/new-video`, `/record-video`, `/make-video`, `/upload-video`, `/plan-week`, `/make-week` |
| `videos/` | week 1: `s1-menu-translate`, `s2-notes-to-text`, `s3-refund-prompt` (Shorts), `l1-seven-phone-tricks` (about 6.5 min). Scripts written; **no shots, voice or clips yet** |
| `assets/` | `letter-sample.png` (a fictional letter marked SAMPLE). Owner photos are gitignored |
| `../skills/` | the yt-* skills and their scoring tools (hookscore.py, title.py, retention.py ...) |

## What has been tested and what hasn't

Tested in a Linux container: the whole `pipe.py make` flow on synthetic audio and clips (Short and
long), tap zoom from a fake tap log, `intake`, `status`, `sheet`, `schedule`, and `install-linux.sh`
on Ubuntu 24.04 **without KVM**.

**Never run for real:**
- `record.py` against a real emulator (only mocked). Expect to fix selectors or timing on the
  first run. `REC_LAG` in record.py sets how the zoom lines up with taps.
- The emulator part of both installers, and `install-mac.sh` as a whole.
- `pipe.py upload` (Google OAuth + YouTube API).
- ElevenLabs calls (only mocked).
- The demo-mode status bar broadcast in `record.py prep`.

## Next steps, in order

1. Find out where they are: did an installer run? Does the server have KVM? Run `python pipe.py check`.
2. Get the emulator running and signed in (the owner signs in, never you). Google app and an AI
   chat app installed.
3. Assets for week 1: `menu-french.jpg`, `notes-handwritten.jpg`, `plant.jpg`, `fridge.jpg`
   (owner's photos), `manual.pdf` (any product manual). `python pipe.py status` lists what's missing.
4. `/record-video s3-refund-prompt` first. It needs no photos, so it's the easiest first test of
   record.py. Fix whatever breaks and commit the fix.
5. The owner records the week-1 voice memos (`python pipe.py sheet` makes the reading sheet).
6. `/make-week`, the owner reviews, uploads/schedules in Studio.
7. Then the weekly loop: `/plan-week` (from analytics/ screenshots or CSVs) → record → `/make-week`.

## Things the owner asked for or agreed to

- "Fully automated" as far as possible. Be honest about what can't be: sign-ins, photos, the voice
  (by their choice), watching before publishing, and starting Claude Code each week.
- They wanted all-in-one commands rather than step lists. Keep instructions short and copy-pasteable.
- Quality priorities agreed: specific problems over generic features, real photos, an honest
  "where it goes wrong", a verdict on every trick, result shown in the first second, numbered series.

## Open ideas not built yet

- Comparison format (the same prompt in ChatGPT, Gemini and Claude, side by side). Only with real
  recorded results, never invented ones.
- Topic research with `../skills/yt-viral` inside `/plan-week`.
- Longer long videos (8+ min allows mid-roll ads) when there's enough real material, not padding.
- Uploads go in as private only until Google audits the API project. The owner uploads and schedules
  in Studio for now.

## Git

Develop on `claude/practical-knuth-sup17d` and push there. Commit fixes as you make them, with
clear messages. Never commit `config.json`, `client_secret.json`, `token.json`, voice files,
owner photos or finished videos (all already in `.gitignore`).
