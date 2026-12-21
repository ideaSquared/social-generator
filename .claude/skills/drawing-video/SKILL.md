---
name: drawing-video
description: Turn a topic into a video of pictures that draw themselves, with Alex's own voice over it. Makes a silent mp4 and a script, then takes Alex's recording and makes the long video, the shorts and the subtitles. Use for a theory session, an explainer drawn by hand, "make this into a drawing video", or when Alex sends a voiceover or recording for one.
---

# Drawing videos

Four steps. Alex does two of them. How the files and commands work: `docs/live.md`.

1. **You**: write the session and make the silent mp4 and the script.
2. **Alex**: watches it, and records the voiceover on anything.
3. **Alex**: gives you the recording.
4. **You**: put it in, check it, and hand over the long video and the shorts, with subtitles.

The voice is always Alex's. Never generate one, not even to fill in a missing line.

## 1. The session

Ask only for the topic if it is missing. Write `live/sessions/<name>.md`, copying the layout of `live/sessions/example.md`, which has one of every diagram.

- **This repo is public.** A session here can be read before the video is out. If it is private, or Alex wants it kept back, put the file outside the repo and give its path instead of its name.
- One idea a picture. Three to seven pictures. The headline is what Alex would say, not a topic.
- Pick the diagram by what is being said: an order (`steps`), something that goes round (`loop`), a contrast (`compare`), something that changes (`graph`), what rests on what (`stack`), two questions at once (`grid`), amounts (`bars`), overlap (`venn`). `list` is the last resort.
- Each line is one thing drawn and one or two spoken sentences: first person, short, plain British English. About 2.5 words a second.
- Shown words are a few words, not the sentence being said.
- Each picture must make sense alone, because it may become a short.
- Handwriting (`*`) is the aside or the punchline. One a picture at most.
- Get facts and figures from a source, and tell Alex what it was. Never invent a story or an opinion for Alex: ask, or leave it out. `bars` need real numbers.

Then:

```
python live.py <name>            # fix every FAIL, and look at the last step of every picture, wide and tall
python live.py <name> --video
```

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

Look at frames from the long video and each short before handing them over: words on the picture, subtitles, and the end.

## 3. Hand over

Send the mp4s, and say what was cut and what was never said. The subtitles are already in the picture; the `.srt` files are for YouTube. Do not post anything.
