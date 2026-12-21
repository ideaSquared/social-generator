---
name: live-devlog
description: Make pictures that draw themselves on while Alex talks and draws over them, with a script and a post, for a game that is still a design (The Train). Use when asked for a live drawing, or for a devlog, a visual, a chart or a post about The Train, when the design document changes, or to change the handwriting on a picture.
---

# Live devlogs

The Train's show is `live/the-train/`. How the page works and what a show is made of: `docs/live.md`.

One devlog is one idea from the design document, one to three pictures, and a script Alex reads as a starting point and says in their own words.
The pictures draw themselves on in `live.html` while Alex talks and draws over them. No voice, music or captions unless Alex asks.

## Rules

- **This repo is public.** Before committing, check nothing in `live/` matches the game repo's `docs/private-words.txt`
  (`grep -riFf <game repo>/docs/private-words.txt live/`). Never link the design document from here.
- Never claim the game is built. No release date, no "coming soon", no made-up screenshot.
- Every number comes from `facts.json`, with the line it came from.
- The handwriting in `notes.json` is Alex's voice. Draft it from the design, never invent a story, feeling or fact about Alex.
- British English. Plain, short sentences.

## 1. Find the idea

Read the game repo (`game-the-train`): its `CLAUDE.md` says where the design document is, and `docs/decisions.md` what is settled. Pick one thing a stranger would have an opinion on. A cut, a
trade-off or an open question beats a feature list.

## 2. Draw it

Add `live/<show>/NN-name.js`, using the helpers in `live/kit.js`. It is drawn on screen in the order it is written, so write it in the order a hand would draw it.

| Helper | For |
|---|---|
| `title(words)` | The headline |
| `S(tag, attrs, step)` | An SVG shape. It is outlined, then coloured in, with a hand wobble. `draw: 'wipe'` colours it in from the left. `clean: true` for small icons that must stay exact |
| `T(x, y, width, words, 'sign' / 'big' / 'small', step)` | Printed words |
| `pen(key, x, y, width, step)` and `arrow(x1, y1, x2, y2, bend, step)` | Alex's handwriting, from `notes.json` |
| `fact(key)`, `top_(key)` | A number from `facts.json`, or the top of its range |
| `wide`, `W`, `H` | Which shape is being drawn. Lay out both |

- Make it a thing from a railway: a board, a ticket, a sign, a timetable, a signal. Not a slide with bullets.
- Colours mean something. Amber: lit, kept, lived in. Red: cut or stopped. Blue: only ever handwriting.
- The headline is what Alex would say, not a topic ("Nobody on this train is the villain", not "Factions").
- `step` is one press of Next: one sentence of the script, one thing drawn. Reveal in the order it is spoken, and put the handwriting last: it is the punchline.
- One or two handwritten notes a picture. Short, dry, lower case.
- A bar starts at zero, and says so if it shows the top of a range.
- Never give the running order of the train a meaning: class does not run front to back.
- Describe other games by what you do in them. Never by their review scores, and never as a joke at their expense. Check their store pages first.

Then add it to its devlog (its `**Pictures:**` line puts it in the page), run `python live.py <show>`, press through it in the page, and look at every step, wide and tall, at full size. The script catches overlapping words, not a bad picture.

## 3. Write it

`live/<show>/devlogs/NN-name.md`, in the layout of the others, with a row in the `README.md` beside it.

- About 2.5 words a second. Aim for 30 to 60 seconds.
- First person, spoken, short. Open on the odd or painful bit, never "welcome back".
- **Your bit**: one or two questions only Alex can answer. Do not answer them.
- The post ends in one easy question. Up to 6 hashtags.

## 4. Hand over

Give Alex the devlog file and the page. Do not post anything.

Only if asked for a generated video instead: copy the stills from `out/live/<show>/` to `media/Wellyboot Games/the-train-NN/` and follow the
`viral-video-drafts` skill, with a `- file: the-train-NN/tall-N.png` line for each scene.
