---
name: thumbnails
description: Make YouTube thumbnails that earn the click - usually three different ideas for YouTube's A/B test (Test & compare) - from real footage and posed characters. Use whenever someone asks for a thumbnail, a cover for a YouTube video, "something more eye catching", or options to test, says a thumbnail is weak or boring, or when a long video such as the weekly devlog is about to be uploaded without good ones.
---

# Thumbnails

Make three, each a **different reason to click**, not one idea in three colours. YouTube can test three at once, and three alike teach nothing.

## 1. Find the idea

Read the title and find the one moment of the video people would tell a friend about. Then pick three of these:

| Idea | Example, for "I accidentally deleted the countryside" |
|---|---|
| One big face reacting to it | A shocked farmer, ground crumbling behind: OOPS |
| The thing itself, no face | A delete button with the cursor on it: ARE YOU SURE? |
| A small story with several people | Two shocked farmers, one very calm: WHO DID THIS? |
| Before and after | Only when they differ at a glance. Two similar halves look like one dull picture |

- **Do not repeat the title.** They are read together: the picture asks and the title answers, or the other way round.
- **Three words or fewer**, four at most.
- **It must be true.** YouTube picks the winner by share of watch time, not clicks, so one that promises something else loses. Also `docs/marketing-rules.md`.
  Use real footage behind. Drawn additions are fine if nobody would take them for the game; tell the user what was added.

## 2. Make it

Copy `thumbs.py` into the video's folder, change `THUMBS`, and run it. Its three are the 0.6 devlog's.

- **Characters**: the `pose-characters` skill. Save them in `thumbs/frames/`.
- **Something that disappears or changes**: `ground.py` joins two frames of one film so that one crumbles into the other.
- **Footage**: `ffmpeg -ss <seconds> -i <film> -frames:v 1 thumbs/frames/<name>.png`, from the full takes, not the finished video (it has captions on it).

What makes it read:

- One subject filling about half the picture, its face near a third. Take out anything that is not helping: four farmers were a crowd, three were a story.
- White or yellow letters, thick dark outline, on the plainest part of the scene.
- The subject's colours must differ from what is behind. The white edge from `cutout()` helps.
- Keep words, faces and hands out of the bottom right: YouTube puts the length there.
- The background still has to explain the joke. Missing ground alone looked like snow; the green crumbling into it made it clear.

## 3. Check

1. `thumbs.py` prints `GAP` if the background misses an edge and `TOO BIG` over 2 MB.
2. Open `thumbs/preview.png`. In the smallest size, can you still tell who, what and how they feel? Most people see it on a phone.
3. Open each at full size: cut-off letters, hands cut by the edge, arms that look odd.

## 4. Hand over

Show all three, say what each one tests, which you would pick and why. For the user in YouTube Studio: Thumbnail, then A/B testing, and add all three. It is not for Shorts, private videos or made for kids.
It starts when the video is public, can take about two weeks, and a small channel may get no clear winner. When there is one, add it below.

If the video has already been packaged, replace `_cover.png` (your pick) and the `_thumb-*.png` files in both its `out/archive/sent/.../posts/` folder and its `out/2-manual/` folder, and correct the thumbnail line in both text files.

## What is known

- [vidIQ, July 2026](https://vidiq.com/research/youtube-thumbnail-study/), 500 breakout videos: 69% had a human face, and most had three words or fewer.
- [1of10, on 300,000 viral videos](https://www.searchenginejournal.com/do-faces-help-youtube-thumbnails-heres-what-the-data-says/563944/): faces made little difference overall, and several faces did better than one.
- Both look only at videos that did well, and neither is about cartoon faces. Our own tests count for more.

### Our tests

| Video | Tested | Winner |
|---|---|---|
| Muck In devlog 0.5 | IT FLOATS?! (face), YOU HAD ONE JOB (no face), WHO BUILT THIS? (group) | not known yet |
| Muck In devlog 0.6 | OOPS (face), DELETE (no face), WHO DID THIS? (group) | not known yet |
