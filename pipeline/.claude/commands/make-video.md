---
description: Build final.mp4 for a video from my recordings
argument-hint: <slug>
---
Build the video `$ARGUMENTS`, following CLAUDE.md.

1. Run `python pipe.py check`. If the video's clips/ folder or voice recording is missing, tell me
   exactly which file to put where, and stop.
2. Run `python pipe.py make $ARGUMENTS`.
3. Tell me the final length and the clip speed it used. If the speed hit the 0.5x or 2x limit, say
   whether I should record more or less footage.
4. For a long video, update the chapter times in the description from captions.ass.
5. Ask me to watch videos/$ARGUMENTS/final.mp4 before anything is uploaded.
