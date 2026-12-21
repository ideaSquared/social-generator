# Live drawing

Pictures that draw themselves on while you talk, with a pen to draw over them. Record your screen and voice as you go.

```
python live.py the-train            # the page, and a still of every step
python live.py the-train --page     # only the page. No Chrome needed
```

Then open `out/live/the-train/live.html` in a browser. It is one file and works offline, with a mouse, a stylus or a finger.
Drag anywhere on the picture to draw on it.

| Key | What it does |
|---|---|
| Space or right arrow | Draw the next step. Press again to finish it at once |
| Left arrow | Go back a step |
| R | Draw this step again |
| Z, C | Undo the last pen line, clear them all |
| T | Switch between wide (1920x1080) and tall (1080x1350) |
| H | Hide the controls for recording. H again, or a two-finger tap, brings them back |
| F | Full screen |

Pen marks stay on each picture until the page is closed. They are not saved.

## What a show is made of

One folder in `live/`. **This repo is public: anything here can be read before it is posted.**

| File in `live/<show>/` | What it is |
|---|---|
| `show.json` | The name, and the small line at the foot of every picture |
| `NN-name.js` | One per picture. It draws SVG with the helpers in `live/kit.js` |
| `notes.json` | All the handwriting |
| `facts.json` | Every number, with the line it came from |
| `devlogs/NN-name.md` | The script, step by step, and the post |

`live/kit.css` holds the colours and fonts. Barlow and Gochi Hand are under the SIL Open Font License (`live/fonts/`).
To add or change a picture, see `.claude/skills/live-devlog/SKILL.md`.

`live.py` fails if any words run off a picture or over each other.
