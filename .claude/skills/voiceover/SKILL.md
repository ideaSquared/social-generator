---
name: voiceover
description: Put Alex's own recorded voiceover into short videos - transcribe it, pick the takes, clean it up, time every word and render. Use when Alex says a VO is done, "I've recorded these", drops a VO-1.wav in out/4-voiceover-needed, or wants a recording cleaned, matched or put in a video. For the long weekly Muck In devlog use muck-in-devlog (voiced/voiced.md) instead.
---

# Processing a voiceover

For short videos Alex narrates: every Wellyboot Games one. Other brands use the local voices in `voice.py`. Never generate Alex's voice, not even one word.

Muck In ticket drawings (`T305-pallets` and so on) are **not** recorded one by one. They wait for the weekly devlog script, recorded in one sitting: see `muck-in-devlog`.

Each video waiting has a folder in `out/4-voiceover-needed/`, with `script.txt`, the video, and Alex's `VO-1.wav` once recorded.

## Set up, once

    uv venv .venv --python 3.13
    uv pip install --python .venv faster-whisper torch torchaudio numpy nvidia-cublas-cu12 nvidia-cudnn-cu12

The speech models are in `B:/AI_models` already (`docs/models.md`).

`hear.py`, `fit.py` and `smooth.py` run with `.venv/Scripts/python.exe`; `build.py` with the ordinary Python. Run everything from the repo root.

## Steps

1. **Hear it**: `hear.py <folder>/VO-1.wav ...` (all the recordings at once: loading the models is the slow part). It prints what two models heard, with times.
   Where they differ, work out which is right from the script. "Sound with no words" is a cough, a false start, or a word they missed.
2. **Pick the takes**: write `<folder>/said.txt`, one line per script line:

       16.1-17.9 + 22.4-25.3 | One of you owns the farm. + That does not mean that one of you does the work.

   - Write what was **said**, not what was written. Ad-libs stay in: they are the best bit.
   - If a line was said more than once, the last complete take wins. `+` joins two takes.
   - Leave each window a little room (0.2 s), without touching the next line. An empty line means a new picture (drawing videos).
   - Never "correct" Alex into the script. If something said is wrong as a fact, tell them.
3. **Cut and clean**: `fit.py <folder>/VO-1.wav out/archive/sent/devlog-0.5/vo/VO-1.clean.wav`. The second file is the voice every video is matched to.
   It writes `voice.wav` and `voice.json`. Read what it prints: above 5 kHz must stay within about 2 dB of the raw recording.
   A low score on a small word ("it", "of") is normal. A whole phrase near 0 means the window in `said.txt` is wrong.
4. **Check the cut**: `hear.py <folder>/voice.wav`. Every word in `said.txt` must still be there, once.
5. **Change the video's words to what was said**, then render:
   - **Check the game clips first.** The voice makes scenes longer than the draft's, and a clip shorter than its scene freezes on its last frame.
     Use the game's own takes at full speed (`Builds/promo/<version>/*/film/*-tall.mp4`, 60 fps, 5 seconds or more), each longer than its scene.
     For Muck In, use `ink` scenes on every line, not diagram cards: footage cut to the words, with hand-drawn notes, arrows and jokes on top (`docs/explainer.md`, "Ink").
     Pick takes that act the line out, with the final models, and put a clip behind the closing question too. Working example: `footage.py` and `ink.py` in `out/archive/sent/calendar-2027/`.
     Never slow a clip down or stretch it: that repeats frames, and it looks laggy. `smooth.py <clip.mp4> ...` must not say LAGGY.
   - Scenes in a sheet: change the hook, scene lines and close in the row, then
     `python -X utf8 build.py <posts.csv> --out <new folder> WBG-V77=<folder> ...`. It stops if a line has no recording. Set `MEDIA_DIR` if the batch has its own clips.
   - Drawing videos: change the lines in the session file **first**. Otherwise `live.py` takes a changed word for a stumble and cuts it. Then write the words of
     `voice.json` to `out/live/<name>/video/<name>-heard.json` as `{"recording": <sha256 of voice.wav>, "words": [[start, end, word], ...]}` and run
     `python -X utf8 live.py <name> --voice <folder>/voice.wav --shorts 1-<pictures>`. It must print no "said again" and no "never said".
6. **Check the video**: `hear.py <video.mp4>`, loudness about -14 LUFS, and look at a sheet of frames.
7. **Tidy**: move `VO-1.wav`, `said.txt`, `voice.wav` and `voice.json` to `out/archive/sent/<batch>/voice/<ID>/`. Never delete a recording.
   Remove the folder and its row in `out/4-voiceover-needed/README.md`.

Then hand over, and say which lines came from a second take and what was added or changed. You cannot hear it: ask Alex to listen once. Sending to the app needs Alex's yes.

## The sound

- Never brighten, compress or de-ess above 5 kHz: it makes the S sounds harsh. Do not cut the low mids: that sounds tinny. `fit.py` keeps to both.
- Clipped peaks are repaired. If a recording clips a lot, tell Alex to turn the microphone down a little.
- If it sounds wrong, compare `voice.wav` with the raw recording before asking for another one: last time it was the processing.
