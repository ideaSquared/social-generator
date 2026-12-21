---
name: muck-in-devlog
description: Use a Muck In devlog (the clean video, clips and scene list the game repo makes for every ticket) for Wellyboot Games. By default the video stays as it is, with no text and no voice, because the owner narrates it. Use when asked for a devlog video or post, "use the T207 clips", or, only when asked, to add captions or a generated voice to one. Also use for the weekly devlog the owner voices: script, recording, voice clean-up, subtitles, long video and shorts.
---

# Muck In devlogs

Every ticket in the game repo (`game-muck-in`) ships with a finished devlog video that has no text and no voice on it.

**The default is that video, unchanged.** The owner narrates it. Do not add captions, a generated voice, music or an end card
unless the owner asks for that in the request. Give them the full paths of `snippet-tall.mp4`, `snippet-wide.mp4` and
`snippet-scenes.txt` (section 1) and stop.

Sections 2 to 5 are only for when the owner asks for captions or a generated voice. Add only what they asked for.

**The weekly devlog narrated by the owner** (one long video for a version, cut into shorts, on their own recording) is a different job:
follow [voiced/voiced.md](voiced/voiced.md), which has the tools and the finished 0.5 devlog as its example. Sections 2 to 4 do not apply to it.

## 1. What the game repo gives you

In `<game repo>/Builds/promo/<0.X>/<ticket>-<short-name>/` (on the owner's Windows PC only, never committed):

| File | What it is |
|---|---|
| `snippet-scenes.txt` | Read this first. One line per scene: its time in the snippet, what it shows, its clip and how long that clip is |
| `scenes/01-<name>.mp4`, ... | One vertical clip per scene, no text, no sound. For sections 2 to 5 |
| `snippet-tall.mp4`, `snippet-wide.mp4` | The scenes cut together with the game's sound, no text. **This is the devlog video** |
| `film/` | The full takes, if a scene needs a different moment |

The story is in `<game repo>/docs/devlogs/<ticket>.md`: suggested lines for the owner to say over each scene, what went wrong, and what was decided.

Each scene clip starts with one spare second, because this repo skips the first second of a clip. The length in the scene
list already leaves it out. If `scenes/` is missing, run this in the game repo:
`python tools/film/cut.py tools/film/shots/<ticket>-snippet.json`.

## 2. Only if asked: copy the clips in

Copy `scenes/*.mp4` to `media/Wellyboot Games/devlog-<ticket>/`. `media/` is not committed, and must stay that way: this repo is
public.

## 3. Write the draft

A one-row CSV in `out/1-review/devlog-<ticket>/`, with the columns in `example.csv` (a worked one, T207). Brand `Wellyboot Games`, format
`Text-on-screen video`. Two kinds:

- **Generated voice and captions** (`Scenes:`, 25 to 40 seconds, `docs/explainer.md`): each line is
  `- file: devlog-T207/05-tractor-rolls-on.mp4 | what is said`. What is said is also the caption on screen.
- **Captions and music, no voice** (`Beats:`, 7 to 15 seconds, `docs/video.md`): for one joke or one moment. Give each scene a
  `- file: devlog-T207/...` line under `Visuals:`.

In both, the first `Visuals:` line is the picture behind the hook. Rules:

- The hook is the best moment or the bug, not "devlog number 7". Read `docs/virality.md`.
- Say what the scene list says is on screen, in that scene. Never describe something that is not in the clip.
- A line must be spoken in less time than its clip, with half a second to spare: about 2.5 words a second. Past that the
  picture freezes.
- The hook's words cover the middle of its clip. If that hides the point (a bug, a small animal), use the same clip again as the
  first scene with a very short line, as `example.csv` does.
- A time-lapse or a change needs a line long enough to reach its end: compare the frames with the scene list.
- Write for players: no ticket numbers, class names or version numbers on screen or in the caption.
- It is work in progress. Never give a release date, or say a feature is out, unless the owner says so. If the story file
  calls the art a placeholder, do not present it as finished.
- `Asset ID` must be new: check what is already in the app.

## 4. Check and render

On the PC that has the clips:

```
python checks/claims_check.py out/1-review/devlog-T207/drafts.csv
python render.py out/1-review/devlog-T207/drafts.csv --out out/1-review/devlog-T207
```

Narration needs the voice (`pip install kokoro-onnx`, then `python voice.py` once). Without it the video is made with no voice
and a warning.

Then look: read `manifest.json` for warnings, and open every picture in `frames/`. Each scene must show its own clip, with the
action in view and not hidden by the words. A clip that could not be found falls back to another picture with a warning, so
treat a `visual` warning as a failure here.

The game's own sound is not used in these videos: they have narration, effects and music instead.

## 5. Hand over and send

Give the owner the full path of `video.mp4`. Put one `post.txt` beside every finished video, with the words to paste for
TikTok, YouTube Shorts (title, description, tags) and Meta Reels under `=== HEADING ===` lines. Never one file per field.
Send it to the app **only once they approve it**, as in step 4 of the `viral-video-drafts` skill (`package.py`, then
`publisher_push.run`). It lands in **Needs approval**; nothing is posted.
Follow "Where files go" in the `viral-video-drafts` skill, which is mandatory: `out/1-review/` until approved, then move the
folder to `out/archive/sent/`, send, and run `python uploads.py`. Never send the owner to `out/archive/sent/`.

Do not write it as a draft in the app's Drafts screen: `pull.py` on the home server would take it, and the clips are not there.
