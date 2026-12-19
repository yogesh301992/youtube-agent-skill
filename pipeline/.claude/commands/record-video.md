---
description: Write and record the screen shots for a video on the Android emulator
argument-hint: <slug>
---
Record the screen for `$ARGUMENTS`, following "Recording shots" in CLAUDE.md.

1. Run `python record.py devices`. If no emulator is connected, tell me to run `emulator -avd pocket` and stop.
2. Read the video's script. For each beat, work out the screen to show. If it needs a photo, check
   assets/; if a photo is missing, tell me which photo to take on my iPhone and stop.
3. Build the shots step by step with `inspect`, `screenshot` and `try`. Never guess a label.
4. Update the `say` lines that no longer match what the emulator shows, and tell me what changed.
5. Run `python record.py record $ARGUMENTS`, check a frame from each clip, then run `/make-video $ARGUMENTS`.
