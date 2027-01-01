# Studio

One page for the whole pipeline. Double-click `Studio.cmd`, or run `python studio.py`. It opens http://127.0.0.1:8420, which only
this computer can reach. Close the black window to stop it.

| Tab | What is there | What you can do |
|---|---|---|
| In build | Videos in `out/1-review/` that are not finished: no video yet, or a `post.txt` but no cover (a test build), and where each is in the render queue | Look only |
| Review | The finished videos in `out/1-review/`, newest first | Approve, or say what should change |
| Needs your voice | `out/4-voiceover-needed/`, with each script | Watch, read, open the folder |
| Upload | Approved videos that have a `post.txt`, and everything in `out/2-manual/` | Copy each field, then mark each platform as uploaded |
| Uploaded | What is up, and where, with every video that was filed away | Move one back if it was a mistake, or file it away |
| Rendering | What the shared render queue says | Look only |
| Local AI | The AI models on this computer, if Local AI is installed | Draw, write, make a voice, turn speech into text, cut out a background |

The page updates by itself every few seconds. "Check what the app has posted" does the same as `out/Refresh.cmd`.

## Where your answers go

Your answers never move a folder, as a build may be working in it: only "File away" does. Your answer is saved beside the video, in
`out/1-review/<name>/review.json`:

```
{"decision": "approved", "note": "", "stamp": "...", "at": "2026-12-25T19:10", "uploaded": {"TikTok": "2026-12-25"}}
```

- `decision` is `approved`, `changes` (then `note` says what) or empty.
- `stamp` is the video's modified time in nanoseconds. When the video is made again it no longer matches, so the video goes back
  to Review with your old note beside it.
- `uploaded` has the platforms you marked, by the names on the page. It is for the video you approved: when that video is made
  again the marks no longer count, and approving the new one clears them.

A weekly devlog (`out/1-review/devlogs/<n>-devlog-<version>/`) is several videos in one folder, and each is listed by itself: the
long video from `long/` with the first `thumbs/thumb-*.png` as its cover, and every short in `shorts/` that has its
`<nn>-<name>-post.txt`. The long video's answer is `long/review.json`; a short's is `shorts/<nn>-<name>.review.json`.

When a Claude session starts in this folder, a hook in `.claude/settings.json` runs `python studio.py --start --notes` (or
`python3`, where that is the only name). It opens
Studio in the browser, with no black window, and Claude gives you the link. If a tab has Studio already, it gives the link and
opens nothing: the page calls the server every 15 seconds, hidden or not. A tab closed in the last two and a half minutes still
counts, and one the browser has put to sleep for longer does not. Studio stays on when the session ends: to stop it, end
the `python` that runs `studio.py` in Task Manager, or restart the PC. Claude also tells you
which changes are waiting and asks before it starts. A session that is already open is not told: say "check my reviews".

Marking a video from `out/2-manual/` as uploaded moves its folder to `out/3-uploaded/`, the same as dragging it.

## File away

The last step for every video from `out/1-review/`. When all its platforms are marked, open "File away" on the Uploaded tab and choose the day it goes live.
`python filing.py <folder> <day>` does the same.

- The folder goes to `out/archive/sent/<name>/`, with its voice from `out/4-voiceover-needed/`, and stays on the Uploaded tab.
- It gets a line in `out/archive/sent/results.csv`, for the views a week later. If that file is open in Excel, nothing is filed: close it and file again.
- What a build makes again by itself (`parts/`) is deleted once the video is live: when you file it, or the next time a video is filed or Studio starts.
- Filmed clips stay, unless you tick the box. They take hours to make again, and footage of a game cannot be filmed the same once the game has changed.
- A recording that lies loose beside the games' folders goes in its game's folder, once nothing in review uses it. It is never deleted.

A weekly devlog, or a batch that goes through the app, is moved to the archive when it is sent. Once all of it is live, `python filing.py out/archive/sent/<name> <day>` does the rest where it is.
To come back from the archive, move the folder to `out/1-review/` by hand and delete its `filed.json`.

## Settings

`--out` for another output folder ("Check what the app has posted" then checks that one), `--port` for another port, `--no-browser`, `--start` to leave it running with no window. `RENDER_QUEUE` is the path of `render.py` in the
render queue, if it is not in `G:/ideasquared/tools/render-queue/`.
`LOCAL_AI` is the folder of Local AI, if it is not `G:/ideasquared/tools/local-ai/`. It is not part of this repo: without it there is no tab. Opening the tab
starts it, and it stays on when Studio stops.
