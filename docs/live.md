# Live drawing

Pictures that draw themselves on while you talk. Make them into videos with your own voice, or present them live with a pen to draw over them.

```
python live.py example                    # the page to present from, and a still of every step
python live.py example --video            # a silent video to watch, and the script to read
python live.py example --voice me.m4a     # your voice in it: the long video, the shorts, and subtitles
```

Everything goes in `out/live/<name>/`.

## A session

A text file in `live/sessions/`, or anywhere if you give its path. `live/sessions/example.md` has one of every diagram. Copy it.

```
# Why games are fun
foot: The small line at the bottom of every picture

## It goes round and round
loop
- Act = You press something | You do something.
- See | The game answers.
* again! | And you go again.
```

- `## ` starts a picture. The line under it is the diagram.
- `- shown = small print | what you say`. `* handwriting | what you say`. Each is drawn as it is said.
- `? A question` is a gap for you to talk off the script. The silent video waits 20 seconds with "Your turn" and the question. In the real one, the picture waits for as long as you talk.

| Diagram | For | Lines |
|---|---|---|
| `list` | Points | 1 to 7 |
| `steps` | One thing after another | 2 to 5 |
| `loop` | Something that goes round | 2 to 6 |
| `compare` | Things side by side | 2 to 4 |
| `stack` | What rests on what, bottom first | 2 to 6 |
| `graph: Time > Tension` | Change. `- Name = shape`, where the shape is up, down, flat, speeds up, levels off, hump, dip, wave or rising wave | 1 to 4 |
| `grid: Skill > Challenge` | Two questions at once: top left, top right, bottom left, bottom right | 4 |
| `bars` | Amounts. `- Name = 60%` | 2 to 6 |
| `venn` | What things share. The last line is the middle | 3 or 4 |

A mistake in the file is reported with its line number.

## From a design document

Give Claude the document and ask for a drawing video. Claude writes one session file and runs one command. The rest is done here, with no Claude in it:

```
python live.py my-game --video --doc gdd.md --private words.txt
```

- It stops, and says why, if words run off a picture or over each other, or if a private word is in there. `--private` is a list, one a line. Keep that list out of this repo.
- It lists every number in the script or on a picture that is not in the document.
- It saves one image with every picture finished, `<name>-wide-silent.jpg`, so there is one thing to look at and not a hundred.

## Your voice

1. `--video` makes a silent mp4 at reading pace, with the script under the picture, and `<name>-script.txt`.
2. Record yourself, straight through, in one file. A phone is fine. If a line goes wrong, say it again. Change the words if you like.
3. `--voice <file>` makes the rest. It needs `pip install faster-whisper`, which downloads its model once (about 500 MB). The recording stays on this computer.

| In `out/live/<name>/video/` | What it is |
|---|---|
| `<name>-long.mp4` | All of it, 1920x1080, with subtitles |
| `<name>-short-1.mp4` and on | A picture or more each, 1080x1920, with subtitles. `--shorts 1,3-5` chooses them |
| `.srt` beside each | The same subtitles as a file, for YouTube |
| `<name>-heard.json` | Every word it heard. Put a wrong one right and run it again |

The drawing follows your voice. Silences over a second are shortened, first tries of a line are cut, and what you add to the script stays in. It prints what it cut, and the lines you never said.

A show with several devlogs needs the number of one: `python live.py the-train 01 --voice me.m4a`. Number 8 is the whole design in one long video.
In a devlog, a gap is a `Your turn` row in the script's table.

## Presenting live

Open `out/live/<name>/live.html` in a browser. It is one file and works offline, with a mouse, a stylus or a finger.
Drag anywhere on the picture to draw on it.

The line to say is under the picture, with the next one after it. Hide the controls to hide it.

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

For pictures drawn by hand in code, in place of the diagrams above. One folder in `live/`. **This repo is public: anything here can be read before it is posted.**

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
