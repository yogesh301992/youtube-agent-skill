---
description: Write the next video (script, title, description, tags) as videos/<slug>/video.json
argument-hint: [short|long] [idea, or leave empty to pick from the plan]
---
Write a new video for the channel, following CLAUDE.md.

Request: $ARGUMENTS

1. If no idea was given, take the next unwritten video from the newest file in plans/. If there is
   no plan, pick a free phone AI trick the channel has not covered yet (check videos/).
2. Write 5 hooks, score each with `python ../skills/yt-script/hookscore.py --hook "..."`, and keep the best.
3. Write videos/<slug>/video.json and create an empty videos/<slug>/clips/ folder.
4. Run `python pipe.py lint <slug>` and fix anything it flags.
5. Show me: the hook and its score, the title, and a numbered SHOT LIST of exactly what to
   screen-record on my phone, plus what to read out loud. Keep it short enough to read on a phone.
