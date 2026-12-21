---
name: drawing-video
description: Turn a topic or a game design document (GDD) into a video of pictures that draw themselves, with Alex's own voice over it. Makes a silent mp4 and a script, then takes Alex's recording and makes the long video, the shorts and the subtitles. Use for "turn this GDD into a video", a theory session, an explainer drawn by hand, "make this into a drawing video", or when Alex sends a voiceover or recording for one.
---

# Drawing videos

Four steps. Alex does two of them. How the files and commands work: `docs/live.md`.

1. **You**: write the session and make the silent mp4 and the script.
2. **Alex**: watches it, and records the voiceover on anything.
3. **Alex**: gives you the recording.
4. **You**: put it in, check it, and hand over the long video and the shorts, with subtitles.

The voice is always Alex's. Never generate one, not even to fill in a missing line.

## Keep it cheap

`live.py` does the work. You write **one text file** and read what it prints.

- Read this skill, `live/sessions/example.md` and the source document. Not `live.py`, `voiceover.py` or anything else in `live/`.
- Use only the diagrams a session has. Never draw a picture in code unless Alex asks for one.
- Do not open stills or take frames out of videos. Look at the one `.jpg` each command saves.
- Write the whole session in one go, then change single lines.
- A video takes about half as long to make as it is to watch. Run them in the background, and do not keep checking.

## From a game design document

Read it once. Save its text outside the repo, for `--doc`. Then write one session, long unless Alex says otherwise: 14 to 20 pictures, in this order. Leave out what the
document does not have.

| Picture | From | Diagram |
|---|---|---|
| The one-line idea: what is different about it | Concept, point of difference | `compare` |
| The world | Setting | `compare` or `steps` |
| Games like it, and the gap | Market | `list`, by what you do in them. Never their review scores |
| Who you are | Player | `compare` |
| What you actually do | Core loop, session | `loop` |
| One moment of play, from start to finish | First level, first case, prototype | `steps` |
| How it opens up | Story, progression | `steps` or `graph` |
| The places | Levels, map | `stack` or `list` |
| Who runs it, who is against you | Factions, enemies | `compare` or `grid` |
| What happens when it goes wrong | Combat, failure | `stack` |
| The clever bit | Technical approach | `steps` |
| What got cut | Scope | `compare`, or `bars` with real numbers |
| What it will never have | Out of scope | `list` |
| The smallest version | Prototype | `list` |
| What could kill it | Risks | `list` |
| Where I might stop | Gates, milestones | `steps` |
| What I can't decide | Open questions | `list` |

- Say what is built and what is not. If the document marks something as proposed, say "the plan is".
- Leave out money, legal matters, private names, unannounced games and anything marked confidential. If you left something out, tell Alex.
- If a picture gives away the story, tell Alex which one.
- The Train has pictures of its own: see `live-devlog`.

## 1. The session

Ask only for the topic if it is missing. Write `live/sessions/<name>.md`, copying the layout of `live/sessions/example.md`, which has one of every diagram.

- **This repo is public.** A session here can be read before the video is out. If it is private, or Alex wants it kept back, put the file outside the repo and give its path instead of its name.
- One idea a picture. Three to seven pictures, unless Alex wants it long. The headline is what Alex would say, not a topic.
- Pick the diagram by what is being said: an order (`steps`), something that goes round (`loop`), a contrast (`compare`), something that changes (`graph`), what rests on what (`stack`), two questions at once (`grid`), amounts (`bars`), overlap (`venn`). `list` is the last resort.
- Each line is one thing drawn and one or two spoken sentences: first person, short, plain British English. About 2.5 words a second.
- Shown words are a few words, not the sentence being said.
- Each picture must make sense alone, because it may become a short.
- Handwriting (`*`) is the aside or the punchline. One a picture at most.
- For a long video, write 10 to 20 pictures with two or three sentences a line, and end most pictures with a `? question` only Alex can answer. That is where Alex talks off the script, and it is what makes it theirs. A short video needs one or none.
- Get facts and figures from a source, and tell Alex what it was. Never invent a story or an opinion for Alex: ask, or leave it out. `bars` need real numbers.

Then:

```
python live.py <name> --video --doc <the document as text> --private <a list of words, if the project has one>
```

It stops and says what is wrong if a picture does not fit. Put those lines right, run it again, then look at the `.jpg` once. Check every number it lists.

Send Alex `<name>-wide-silent.mp4` and `<name>-script.txt`. Tell them: record it straight through, in one file. If a line goes wrong, stop and say it again; the first try is cut. The words can change, and the pace is theirs: the drawing follows the voice.

## 2. The recording

Any sound or video file. It needs `pip install faster-whisper` (in a virtual environment if pip refuses).

```
python live.py <name> --voice <recording>
```

Read what it prints:

- **said again**: a first try that was cut. If it was not a mistake, tell Alex.
- **never said**: a line with no voice. Its drawing comes with the line beside it, and a picture with no lines said is left out. Tell Alex, who may have meant it.

Then read the `.srt` next to the long video. Whisper mishears names. Put a wrong word right in `<name>-heard.json`, or in the script if the script is wrong, and run it again: it does not listen twice.

Choose the shorts. Without `--shorts` each is 15 seconds or more. Better: pick the pictures that stand alone and open strongly, `--shorts 2,4-5`. Numbers count the pictures that were said.

Look at `<name>-long.jpg` once before handing over.

## 3. Hand over

Send the mp4s, and say what was cut and what was never said. The subtitles are already in the picture; the `.srt` files are for YouTube. Do not post anything.
