---
name: gaming-long
description: Turn a gaming session recording into a long, wide YouTube video for ParagonJenko - live stretches with everybody talking, the owner's narration between them, chapters, one subtitle colour per person, swearing bleeped. Use when asked for a long gaming video, a highlights or "funny moments" video, a full review of a game, or a YouTube version of a session. For a vertical Short use gaming-short.
---

# Long gaming videos

Read `../gaming-short/SKILL.md` first. The tools, the steps, the settled choices and `edit.json` are the same. Only this is different:

- `"shape": "wide"`. The crop is not needed: the whole picture is used.
- **Mostly `play` beats**: the moment as it happened, 10 to 60 seconds, starting just before it gets good and ending on the laugh. Write out who said what in `lines`.
- **Subtitles** are at the bottom, for everybody. The one exception: a friend whose name tag is in the picture the whole time that they talk has theirs above it, and they move with it.
  `follow.py` decides that, from `tags`.
- **One point, once**: three moments that show the same thing are enough.
- **Narration** (`vo` lines over `cuts`) only joins them: where we are, and why it matters. One to three lines at a time.
- **Length** is what the moments can carry, usually 8 to 15 minutes. Cut waiting, menus, driving and looting, unless that is the joke.
- **Chapters**: `chapter` on the first beat of each part, the first one on beat 0. `chapters.txt` goes in the description.
- **No `label` tags on the picture.** The owner does not want them in a long video: the chapters on YouTube are enough.
- **Order**: the best 10 to 20 seconds first, then the start of the story. Save the second best for the end.
- **Build** takes several turns in the queue: run it again while it says so.
- **Thumbnail**: use the `thumbnails` skill ("Gaming videos" in `paragonjenko.md`), not `cover`. Three, for the test on YouTube, in `thumbs/`, and save the best one as `cover.png`: Studio keeps a video without one under In build.
- **`post.txt`** is for YouTube: title, description with the chapters, tags, not made for kids.

Afterwards, offer Shorts from its best `play` beats: the same seconds in a tall `edit.json`, with a crop.
