---
description: Turn a client's long video into finished clips, ready to deliver
argument-hint: <job-name> <file-or-link> [number of clips, default 10] [en|de]
---
Run a client clip job, following "Client clip jobs" in CLAUDE.md. Arguments: $ARGUMENTS

1. `python clips.py new` and `python clips.py transcribe` (pass the language if given).
2. Read the whole transcript.txt and pick the best moments (default 10). Write picks.json.
3. Render clip 1, check a frame (speaker in frame? captions right?), fix `x` or `frame`, then render all.
4. `python clips.py pack`.
5. Draft the delivery message for the client (short, friendly, in their language): what's in the zip,
   one line on why the top 3 clips were chosen, and an offer to swap any clip they don't like.
   Show me the draft. Don't send anything.
