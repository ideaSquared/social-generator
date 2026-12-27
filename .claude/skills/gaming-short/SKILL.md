---
name: gaming-short
description: Turn a gaming session recording (OBS, with the mic and Discord on their own tracks) into a vertical Short for ParagonJenko - live moments, the owner's narration, one subtitle colour per person, swearing bleeped. Use when asked for a gaming short, a clip or a rant video from a session, "I recorded a session of <game>", or to change one made this way. For a wide YouTube video use gaming-long. Not for Muck In (muck-in-devlog, voiceover).
---

# Gaming Shorts

The tools are in this folder. Run them from the repo root with `.venv/Scripts/python.exe -X utf8`. The same tools make long videos: see `gaming-long`.
Do not write a new edit script for a video: write an `edit.json`. If the tools cannot do something, change the tools.

## Settled: do not ask again

- Subtitles: capitals in the person's colour, black edge, tilted, loud words bigger. No full stops ("..." may stay).
- Everybody keeps their colour in every video. Swearing is bleeped and starred.
- 60 fps, -14 LUFS, never slowed down. ParagonJenko end card with a question. No 3D scenes from the game's models unless asked: they take hours.
- The owner's voice is never generated, and an ad-lib beats the script.

## What the owner does

Play, with OBS recording the mic, Discord and the game on separate tracks named so. While playing, "clip that" marks the last half minute.
At the end, "start rant" and then whatever they think of the game: that is the narration. Discord is one mixed track; the people are told apart by voice.

## Set up, once

The `.venv` of the `voiceover` skill, and `uv pip install --python .venv sherpa-onnx scikit-learn pillow`. The people folder (`B:/Raw Videos/people`) needs
`voice-model.onnx`, a speaker embedding model from the sherpa-onnx releases. Building needs an Nvidia card.

## Steps

1. **Prepare**, once per recording, about 5 minutes for 2 hours:
   `python G:/ideasquared/tools/render-queue/render.py -n "<game>, reading the recording" -m 5 .venv/Scripts/python.exe -X utf8 .claude/skills/gaming-short/prepare.py <recording.mkv> <work folder>`
   The work folder goes beside the recordings, not in the repo. If somebody new talks: `people.py new <work>`, and ask the owner to name the clips.
2. **Choose**. Read `moments.txt`. Search `lines.txt` for more: do not read all of it. Look at footage with one sheet of small frames, not one by one.
   Say what the video argues in one sentence. If the owner has not said, ask.
3. **Narration**. If there is a rant, use it. Otherwise write a short script in `out/4-voiceover-needed/<n>-<game>/`. Process the recording with the `voiceover` skill: it gives `voice.wav` and `voice.json`.
4. **Write `out/1-review/<game>/edit.json`** (below), then `build.py <edit.json> --plan` and read the subtitles against the transcript.
5. **Build** through the queue, `-m 3`. If it ends with "run it again", there is more to do: run it again. Only beats that changed are rendered.
6. **Check**: `check.py <edit.json>`, through the queue. It prints OK or what is wrong. Then look at `look.jpg` and `cover.png`: names that should not be seen, subtitles over something important.
7. **Hand over** the full paths, with `post.txt`: TikTok caption, YouTube title, description, tags and settings (not made for kids), Reels caption, and first a "check first" list: whose voices are in it and for how long, names that can be seen, prices converted from another currency.
   The owner posts it. When it is out, move the edit and the voice files to `out/archive/sent/<game>/`, and delete `parts/`.

## edit.json

See `example.json`. Seconds are seconds of the recording.

| Key | What it is |
|---|---|
| `recording`, `work` | Full paths |
| `shape` | `tall` or `wide` |
| `voice` | Folders with `voice.wav` and `voice.json`, in order. Their lines are numbered on from 1 |
| `beats` | The video, in order |
| `music`, `sfx` | `music`: `file`, the `beat` it starts on, `after` that many seconds. `sfx`: the folder of sound effects. CC0 only |
| `loud` | Words to make bigger. Swears always are |
| `fix` | Words the transcript gets wrong: `{"heard": "right"}`. For `play` |
| `blur` | `from`, `until`, `box` [x, y, width, height] on the recording |
| `end`, `cover` | Lines of the end card. Cover: `at`, `x`, `words` |

A beat has either `say` and `cuts`, or `play`:

- `say`: `"me 816.5-818.0 Just three of them|camping a bridge"`, `"<name> 2475.1-2476.8 ..."` or `"vo 3"`. `|` starts a new subtitle. Without words, the transcript's are used and split at pauses.
- `cuts`: `[second, how long, crop from the left]`. `null` for how long means the rest of the beat; without a crop it is the middle. `["<folder>"]` plays 0000.jpg, 0001.jpg and so on; `["end"]` is the end card.
- `play`: `[from, until, crop]`, as it happened, with everybody's voices and subtitles. 90 seconds at most.
- `before`, `after`: quiet, in seconds. `game`: how loud the game is. `label`: the tag at the top, `|` for one per cut. `sfx`: `[after, file, dB]`. `chapter`: for long videos.

## What works

- The first line is somebody's live reaction within a second, not an introduction. Live lines are punchlines to the narration.
- The picture shows what is said, or plainly contradicts it: "entertainment" over searching an empty cabinet.
- Leave out lines that use a group of people as an insult, and say so. A bleep does not fix them.
- Keep people out of the red FAIL and lobby screens, where strangers' names are. Never show the desktop.

## Private

This repo is public. Names, voice patterns (`cast.json` in the people folder, `GAMING_PEOPLE` to move it), recordings and edits stay on the PC. Voices are not sent to any service.
