---
name: viral-video-drafts
description: Write, render and review text-on-screen video drafts (Hook / Beats / Close / Visuals / Caption) built to get watched and commented on, for AdoptDontShop, ideaSquared, CreatrGrid and Wellyboot Games. Use when asked for video ideas, hooks, examples to review, "make these more viral", or "get me some examples going".
---

# Viral video drafts

Make drafts people stop for, render them with real pictures, and put them in a review page. The theory is in
`docs/virality.md` (read it first: hook shapes, beats, loop or next-step close, caption question, per-brand angles).
`examples.csv` next to this file is the approved set of nine (3 per brand): copy its style, never its stories.
`docs/marketing-rules.md` is the law and the advertising rules: a paid feature shows its price, "free" shows its limits. Follow it in every draft.

## 1. Write the drafts

One row per video. Columns: `Asset ID,Brand,Format,Title,Content,Platform,Pillar,Week,Check before posting`.
`Format` is `Text-on-screen video`. Content is:

```
Hook: <up to 10 words>
Beats:
- <up to 8 words each, 3 or 4 of them>
Close: <a loop, or one verb and one place>
Visuals:
- stock: <one search per scene, hook first>
Caption: <first line is its own hook>. <ends in ONE easy question> #tags
```

For YouTube Shorts, put `YouTube` in an `Also post to` column and add this after the general caption:

```
Caption for YouTube:
Title: <what the video answers, in words people search; under 70 characters, 100 at most>
Tags: <5 to 10, separated by commas, only what the video is about>
```

- Hook shapes: open loop, callout, choice question, contrarian, specific and concrete. Never a greeting, "Introducing",
  "Did you know" (the claims check warns: `weak-hook`).
- A brand with no footage gets flat colour, so give every scene a `Visuals:` line. Search for something you can see.
- No figures unless real and sourced (`Footnote on asset:`); no invented stories posted as true. If a story is made up for
  an example, say so in `Check before posting`.
- CreatrGrid: no emoji. Never present a stock animal as one that is up for adoption.

## 2. Stock searches that show the right thing

- Name the animal in the search for AdoptDontShop (`dog`, `cat`, `puppy and kitten`...). `media.py` then only takes hits
  tagged with that animal, and never one tagged cow, donkey, chicken and so on. If nothing fits the scene falls back to
  the library with a warning: reword the search, do not drop the animal.
- Prefer a specific breed or action (`golden retriever playing with ball`) over a scene description (`muddy dog running
  fetch` returned an empty beach).
- Needs `PIXABAY_API_KEY`. On Windows it is a user variable: set `$env:PIXABAY_API_KEY` from it in PowerShell before
  rendering, as Git Bash does not see it.

## Where files go (mandatory, for every video skill)

Every batch moves through these folders in this order. Never make another folder in `out/`, and never skip a step.

| When | Folder | Who moves it |
|---|---|---|
| Made, not approved yet | `out/1-review/<batch>/` | You render here, nowhere else |
| Approved | `out/archive/sent/<batch>/` | You move the whole folder, then package, send and run `python uploads.py` |
| The user must upload it | `out/2-manual/<Platform>/<Brand>/` | `uploads.py`. Never copy files in by hand |
| It is up | `out/3-uploaded/<Platform>/<Brand>/` | `uploads.py`, or the user drags it there |
| It needs Alex's voice | `out/4-voiceover-needed/<nn>-<ID>-<name>/` | You: the video as `watch.mp4`, `script.txt`, and a row in its `README.md`. Remove the folder once the voice is in |

- There is no working folder. `out/archive/sent/` is the scripts' copy: **never send the user there.** Before approval, link `out/1-review/<batch>/index.html`.
  After approval, link `out/index.html` (the upload page) and name the folder in `out/2-manual/`.
- The user may answer in Studio (`docs/studio.md`) instead of in chat: look for `out/1-review/<batch>/review.json`. It counts only while the video is older than the file.
- Do not move a batch out of `1-review` before the user says yes, and do not leave it there after.
- After `uploads.py`, check the result: every video the user must upload is in `2-manual`. TikTok, X and
  LinkedIn are always by hand, so they are there straight away. One the app will post itself is in neither folder.

## 3. Check, render, review

```
python checks/claims_check.py <drafts>.csv             # 0 errors, 0 warnings
python render.py <drafts>.csv --out out/1-review/examples        # --only ID,ID to redo some
python gallery.py out/1-review/examples --csv <drafts>.csv       # out/1-review/examples/index.html
```

Then LOOK before handing over: read `out/1-review/examples/manifest.json` (every scene's `visuals` source and query, and any
warning), open a frame from each video (`frames/frame_0N.png`), and confirm the picture matches the words and the animal.
Fix the search and re-render with `--only`. Renders in parallel, so allow several minutes.

Audio: the music start is chosen to be steady (no fade-in from silence, no dropout). If a video still sounds like it stops
and starts, check `music_start` in the manifest and `docs/music.md`.

## 4. Send to the app (only when the user has approved the batch)

First move the batch's whole folder from `out/1-review/` to `out/archive/sent/`.

Add a `Scheduled for` column (dd/mm/yyyy) to the csv: the app has no "week 1" saved for AdoptDontShop, so `Week / day`
gets no dates. Week N starts Mon 30 Nov 2026 + 7 days each, plus 14 days from 21 Dec (the Christmas break). Then:

```
python package.py out/archive/sent/<batch> --csv out/archive/sent/<batch>/<batch>.csv
python -c "import os, publisher_push as pp; pp.run('out/archive/sent/<batch>/<batch>.csv', 'out/archive/sent/<batch>', os.environ['PUBLISHER_URL'], os.environ['PUBLISHER_IMPORT_KEY'])"
```

Afterwards run `python uploads.py`, which puts anything the app does not post in `out/2-manual` (`docs/uploads.md`), and link
the user to `out/index.html`.

Posts land in Needs approval: nothing is scheduled or published. Check that the keys are new first (`GET /posts/<key>` is a
404). `GET /posts?unscheduled=true` lists posts with nothing scheduled or published.

Stock still lets weak scenes through (a beach with no dog, a person's legs): look at the contact sheet of every frame, fix
the search words, and re-render before sending. About 80% of scenes are right first time.

## 5. Hand over

Give the user `out/1-review/examples/index.html` and a table of ID, hook and angle. Say which stories are illustrative. `out/` and
`posts.csv` are gitignored, so nothing here is committed unless the user asks.
