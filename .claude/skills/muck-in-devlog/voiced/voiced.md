# The weekly devlog with the owner's own voice

One long YouTube video (wide) and one vertical short per chapter, all from the same voiceover. The files here are the finished
0.5 devlog: the tools, with 0.5's own words and shots in them as the worked example.

## What the owner wants

- One recording, made in one sitting: same mic, same spot, same distance, `vo/VO-1.wav`. So write the **whole** script, every
  ticket of the version included, before asking them to record. Pick-up recordings (`VO-2`, `VO-3`) still work, but they sound
  different and have to be matched, so ask for one only when a line is unusable or something new must go in.
- They read line by line down the page, saying each line two or three times. The last complete take wins.
- Subtitles show what was said, word for word and in time, in the bouncy look, with no full stops. On the long video too.
- Music picked per chapter by mood and pace. Silly sound effects, kept low under the voice.
- The story is what went wrong, how we worked out why, and how it was fixed, in techy detail (see "Explain the bugs properly"). Open on the funniest failures. End on "Follow the build" and one easy question.
- Never a release date, never "it's out". YouTube: not made for kids. No co-op footage exists yet, so do not plan around it.
- One `post.txt` per video, and three thumbnails for the long one, made with the `thumbnails` skill (a 3D scene of the game's models, not the older `thumbs.py` here).

## Explain the bugs properly

The owner, 2026-12-27: long videos "SHOULD explain how we figured out things were broken, how we fixed them in techy detail. People love
those". This is for the long video. The Shorts cut from it can stay light.

- Give the two or three best bugs of the version a proper telling each, and mention the rest in a line. The best have a surprise in them: a
  wrong first guess, a silly cause, or a tiny fix.
- Tell each in this order: **what it looked like**, **how we noticed**, **what we thought it was**, **how we tracked it down**,
  **the real cause**, **the fix**, **how we know it is fixed**.
- Use the real words and the real numbers: the tool, the measurement, the setting, the line that changed. Explain a term in half a
  sentence the first time, so that somebody who does not code can still follow.
- Show it while it is told: the bug on film, then the evidence (a log line, a graph, a few lines of code, a debug view, or a
  `drawing-video`), then the same shot fixed. Code on screen is a few lines, large enough to read on a phone.
- Take it from the ticket stories ("How we found it and fixed it"), the pull requests and the commits. **Never invent a step or a number.** If
  nobody wrote down how a bug was found, say less.
- Leave out keys, addresses, player IDs, private paths, and anything that would help somebody cheat or break into a game.

## Set up

Copy this folder's contents to `out/1-review/devlogs/<n>-devlog-<version>/` (that depth matters: `music/` and `render.py` are found
from it), and make `vo/` in it. Transcribing and aligning need a Python environment with:

    pip install faster-whisper torch torchaudio numpy nvidia-cublas-cu12 nvidia-cudnn-cu12

`transcribe.py`, `align.py` and `check.py` run with that one; the rest needs only numpy and ffmpeg. The renders use the NVIDIA encoder.

Then replace 0.5's content:

| File | Replace |
|---|---|
| `cut.py` | `VERSION`, `DIRS` (ticket to promo folder), `BLOCKS` (what is said, and the shots under it), and the special clips `207`, `old` and `still/` in `path()` |
| `vo.py` | `SPOKEN` (empty it), `GAIN` (empty it), `HOOKS`, `MOOD`, `SFX` |
| `align.py` | `SAID`: how the version numbers in the script are read out. It is used for 0.5 and 0.6, so change the `0\.[56]` patterns too |
| `posts.py` | `SHORTS`, `LONG` (the long video's title), and the words in `long_post()` |
| `thumbs.py` | `FRAMES`, `THUMBS` |
| `script-head.md` | the idea in one line |

## Order of work

1. Pick the bugs to explain. Then write `BLOCKS` from the ticket stories and scene lists. `python cut.py --script` writes `script.md` and lists lines too long for their shots.
2. `python cut.py` makes a silent rough cut. The owner agrees the script and the shots before recording.
3. Give the owner `record.md`: the numbered lines, how to read them, and the file name.
4. `transcribe.py`, then `vo.py --check`: every line should be found; read `vo/takes.md`.
5. `transcribe.py --takes`, and put every line that was not said as written in `SPOKEN`. **The cut keeps only the words the
   subtitles contain, so an ad-lib that is missing from `SPOKEN` is cut out of the voice.**
6. `align.py` (exact word times), then `clean.py` (the voice), then `check.py --voice`.
7. `vo.py`, `posts.py`, `thumbs.py`. `python vo.py long wheels` renders only those.
8. `check.py`. Then the owner listens: nothing here can judge how it sounds.

Run 6 again after any change to `SPOKEN`, and 7 after that.

## The voice

`clean.py` does it: repair clipping, cut rumble under 70 Hz, light noise reduction, match tone, compress 2.2:1 below 5 kHz only, one
level, limiter. The final mix is about -14 LUFS with peaks under -1.5 dB.

- **Never brighten, compress or de-ess above 5 kHz.** The first version did, S sounds came out 8 to 11 dB louder, and the owner heard
  it as harsh. `check.py --voice` must stay within about 2 dB.
- **Do not cut the low mids.** That made it tinny.
- If the voice sounds wrong, measure the clean file against the raw one before asking for a new recording: last time it was the processing.

## Faults the owner caught before, so check for them

- A word said twice ("field... field"), or the start of an abandoned take left in: transcribe the finished video across the joins
  between lines, not line by line. `check.py` does.
- The last word of a line cut short, above all the last line of the video.
- Subtitles early or late: Whisper's own times can be seconds out, so never skip `align.py`.
- `parts/` holds the cut shots by shot, not by filter: after changing a crop in `piece()`, delete the parts it affects.
- Tell real faults from mishearings ("tyres" and "tires", "Muck In" and "mucking") before reporting them.

## Once it is live

Shorts are how strangers find the long video, and the publisher app cannot do these (YouTube gives apps no "Related video" setting). Remind the owner, in YouTube Studio:

1. On each Short, the evening it goes out: Related video, and pick the long one. It is the only link on a Short that can be tapped.
2. When all the Shorts are up: Content, tick them all and the long video, and add them to that version's playlist, long video first.
