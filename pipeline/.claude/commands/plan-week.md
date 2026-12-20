---
description: Read this week's analytics and plan next week's videos
---
Plan next week, following the Planning section of CLAUDE.md.

1. Read everything new in analytics/ (screenshots and CSVs). For a retention CSV, run
   `python ../skills/yt-retention/retention.py <file>`.
2. Tell me in 5 lines or fewer: subscribers, watch hours, best and worst video, and what that means.
3. Write plans/week-<n>.md: 5-7 Shorts and 1 long video, with one line each on why.
4. Write all the video.json files (Shorts first, the long video last), each with `assets` listing
   the photos it needs.
5. Run `python pipe.py sheet` and tell me: AirDrop plans/recording-sheet.html to my iPhone, record one
   memo per video named by its code, take the photos listed, AirDrop it all back, then run /make-week.
