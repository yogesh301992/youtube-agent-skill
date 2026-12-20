---
description: Turn this week's voice memos and photos into finished, scheduled videos
argument-hint: [folder with the AirDropped files, default ~/Downloads]
---
Make every pending video this week, following CLAUDE.md. Work through it without stopping for
anything I don't need to decide.

1. Run `python pipe.py intake ${ARGUMENTS:-~/Downloads}`, then `python pipe.py status`.
2. List anything still missing (a voice memo, a photo) in one short message, then carry on with the
   videos that have everything.
3. For each ready video without clips: `/record-video` steps (inspect, try, record). The emulator must
   be running. If it isn't, tell me to run `pocket-phone` and wait.
4. For each video with clips and a voice: `python pipe.py make <slug>`.
5. Run `python pipe.py schedule` (one a day from tomorrow at 17:00 unless I said otherwise).
6. End with one table: video, length, ready or what's wrong, and publish date. Then tell me to watch
   the videos at 2x and upload them in Studio with those dates (or run /upload-video if uploads work).
