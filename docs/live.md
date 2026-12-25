# Live drawing

Pictures that draw themselves on while you talk. Make them into videos with your own voice, or present them live with a pen to draw over them.

```
python live.py example                    # the page to present from, and a still of every step
python live.py example --video            # a silent video to watch, and the script to read
python live.py example --voice me.m4a     # your voice in it: the long video, the shorts, and subtitles
python live.py example --slides           # the same pictures as a PDF for LinkedIn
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
| `code` | Code that types itself. A line keeps its spaces, and what you say goes after the last ` \| `. A line with nothing to say is typed while you say the one before | 1 to 12 |
| `photo: shot.png` | A screenshot or photo, with rings drawn on it. `- Words = left top width height`, or `- Words = across down`, each out of 100. The path is from the session file | 1 to 5 |

A mistake in the file is reported with its line number.

These are optional:

| Write | What it does |
|---|---|
| `- Read = Every change @eye` | A little drawing in the card. For `list`, `steps`, `loop`, `compare`, `stack` and `grid`. They are: `bin` `book` `bricks` `bug` `chat` `clock` `cross` `eye` `list` `lock` `person` `question` `robot` `spanner` `target` `tick` `warning` |
| `- Guessing @bad`, `- Checking @good` | Red, and the brand's own bright colour (amber if there is no brand), the same in every picture. The other lines in that picture go plain. Not in a `venn` |
| `* watch this -> Read` | The handwriting goes beside that line, with an arrow. Without `->` it goes along the bottom |
| `x Read \| what you say` | Crosses that line out in red. For `code`, a part of the line is enough: `x return True` |
| `Then ^prove it works` | The line is drawn when you say that word. Without a `^` it is the first word you say that is also in what is shown, or else the start of the line |
| `brand: ideaSquared` | At the top of the file: that brand's colours, fonts and logo. Also `AdoptDontShop`, `CreatrGrid` and `Wellyboot Games`. Each brand is a `.css` and a `.svg` in `live/brands/` |
| `end: What do you think?` | At the top: an end card with these words and the logo, 3.5 seconds, on the long video and every short. No voice over it |

| `music: none`, `music: vintage` | At the top: no music, or that track. Without it, one of the brand's own (`music/<Brand>/`); with no brand there is none |
| `scratch: none` | At the top: no pen sound |
| `cover: 3` | At the top: the picture the long video's cover is made from. Without it, the first |
| `title:`, `post:`, `tags:`, `hashtags:` | At the top: the words for `post.txt`. Most important hashtag first |
| `post:` under a `## ` | The words for a short that starts with that picture. Its title is the headline |

While a line is drawn, the ones before it fade back. The last line, and handwriting, bring them all back.

## Change it and see it

```
python live.py my-game --watch
```

It opens a page. Each time you save the session, the page shows the picture you changed, finished. A mistake in the file, or words that do not
fit, is written on the page. Ctrl+C stops it.

A video is quicker the second time: only the pictures that changed are filmed again. The rest are kept in `out/live/<name>/kept/`, which is safe
to delete.

## Slides for LinkedIn

`python live.py my-game --slides` makes `<name>-slides.pdf`: a cover with the `title:`, every picture finished, and the end card. `<name>-slides-post.txt`
beside it has the words to paste, from `post:` and `hashtags:`. It needs no voice. Nobody is talking over a slide, so check that each picture makes sense alone.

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
| `-cover.jpg` beside each | Its cover: the headline, the picture's icons and the logo |
| `-post.txt` beside each | The words to paste. A short has TikTok, YouTube Shorts and Meta Reels; the long one has YouTube, with chapters |
| `.srt` beside each | The same subtitles as a file, for YouTube |
| `<name>-heard.json` | Every word it heard. Put a wrong one right and run it again |

The drawing follows your voice, word by word, and in a short the subtitles light up as you say them. A soft pen sound plays while something is drawn, and music dips while you talk. The silent video has no sound at all. Silences over a second are shortened, first tries of a line are cut, and what you add to the script stays in. It prints what it cut, and the lines you never said.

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
| S | Save the pen marks as a file |
| T | Switch between wide (1920x1080) and tall (1080x1350) |
| H | Hide the controls for recording. H again, or a two-finger tap, brings them back |
| F | Full screen |

Pen marks stay on each picture, on this computer, until you clear them. To have them in the video, press **Save pen** and give the file:
`python live.py my-game --voice me.m4a --pen my-game-pen.json`. Each mark is drawn again after the step it was drawn on. Wide and tall are kept apart, so for the
shorts press T and draw on the tall ones too.

## What a show is made of

For pictures drawn by hand in code, in place of the diagrams above. One folder in `live/`. **This repo is public: anything here can be read before it is posted.**

| File in `live/<show>/` | What it is |
|---|---|
| `show.json` | The name, and the small line at the foot of every picture |
| `NN-name.js` | One per picture. It draws SVG with the helpers in `live/kit.js` |
| `notes.json` | All the handwriting |
| `facts.json` | Every number, with the line it came from |
| `devlogs/NN-name.md` | The script, step by step, and the post |

`live/kit.css` holds the colours and fonts, and `live/icons.js` the little drawings. Barlow and Gochi Hand are under the SIL Open Font License (`live/fonts/`).
To add or change a picture, see `.claude/skills/live-devlog/SKILL.md`.

`live.py` fails if any words run off a picture or over each other.
