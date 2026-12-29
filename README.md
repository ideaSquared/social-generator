# Social asset generator

Builds the posts drafted in **social-publisher** into finished assets:

- **Images**: text, stat and quote cards, product screenshots and the brand kit
- **Videos**: text-on-screen videos (with music and optional motion) and scripted walkthrough videos
- **Carousels**: slide images, plus a PDF for LinkedIn

No AI service is involved: the draft is the only input, and the same draft always gives the same asset. (The narration of
explainer videos comes from a small speech model that runs on this computer.)
The finished post is sent back to the app, where the owner approves it. Nothing is scheduled or posted from here.

Each brand needs its own templates in `render.py`. There are templates for AdoptDontShop, ideaSquared, CreatrGrid and
Wellyboot Games, so assets are only made for those brands. A draft for any other brand gets no images or video.
Wellyboot Games uses its studio theme; the Muck In game theme has no templates yet.

Developed and run on Windows; earlier versions also ran on Linux. The macOS steps below are the expected ones but are untested.

## Set up (once)

### 1. Install the four things it needs

| Needs | Check it is installed | Install |
|---|---|---|
| Python 3.10 or newer | `python --version` | [python.org](https://www.python.org/downloads/) (on Windows, tick "Add Python to PATH") |
| Pillow | `python -c "import PIL"` | `pip install -r requirements.txt` |
| Google Chrome or Chromium | open it | [google.com/chrome](https://www.google.com/chrome/) |
| ffmpeg | `ffmpeg -version` | Windows: `winget install ffmpeg`. macOS: `brew install ffmpeg`. Ubuntu: `sudo apt install ffmpeg` |

On Windows, use `py` in place of `python` if `python` is not found.

### 2. Get the code

```
git clone https://github.com/ideaSquared/social-generator.git
cd social-generator
pip install -r requirements.txt
```

If you set up your machine with `eng`, steps 1 and 2 are mostly done for you: `eng setup` clones this repo into
`~/ideasquared/social-generator` and installs `requirements.txt` into a `.venv` folder inside it. Use that Python
for every command below: `.venv/bin/python` on macOS and Linux, `.venv\Scripts\python` on Windows.
`eng doctor` tells you if Python or ffmpeg is missing; eng does not install those two, or Chrome.

### 3. Tell it where Chrome is (only if a build says it cannot find Chrome)

The tool looks for `google-chrome` or `chromium` on your PATH, and on Windows also in Chrome's usual install folders. If Chrome is somewhere else, set `CHROME` to its full path first.

```
# Windows (PowerShell)
$env:CHROME = "C:\Program Files\Google\Chrome\Application\chrome.exe"

# macOS
export CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
```

### 4. Check the install

```
python -m unittest discover -s tests
```

This should end with `OK`. It does not need Chrome or the app.

### 5. Connect to social-publisher

1. In social-publisher, open **System > Import keys** and make a key with the **build** scope (or **full**). It is shown once.
2. Set two settings in the command window you run it from:

```
# Windows (PowerShell)
$env:PUBLISHER_URL = "https://social.ideasquared.co.uk"
$env:PUBLISHER_IMPORT_KEY = "sp_import_..."

# macOS and Linux
export PUBLISHER_URL=https://social.ideasquared.co.uk
export PUBLISHER_IMPORT_KEY=sp_import_...
```

The key is never printed or written to a file. Never commit it: this repo is public.

3. Check it: `python pull.py --dry-run` lists the drafts waiting to be built and changes nothing.

### 6. Pictures for the videos (optional, but this is what makes them watchable)

- Put your own photos and clips in `media/<Brand>/` (for example `media/AdoptDontShop/dogs/bella.jpg`). `python media.py`
  makes the folders. Nothing in `media/` is committed.
- For stock footage and photos, get a free key from [pixabay.com/api/docs](https://pixabay.com/api/docs/) and set
  `PIXABAY_API_KEY` the same way as the settings above.

Without either, videos use each brand's moving background. See `docs/video.md`.

Where AI models and 3D models are kept on the owner's PC: `docs/models.md`.

## Build the drafts

Write drafts in social-publisher (the **Drafts** screen). Then, on this computer:

```
python pull.py
```

For each waiting draft it runs the claims check, renders the assets, runs the image check, makes the PDF and alt text,
packages the post per platform and sends it back to the app. The post waits in **Needs approval**.

```
python pull.py --dry-run               # list the waiting drafts; claim nothing
python pull.py --limit 3               # build at most 3
python pull.py --only ISQ-C07,CG-V02   # build just these
python pull.py --clean                 # keep the disk small: delete each built draft's files once the app has them
```

**`--clean`**, for a small machine such as a home server: as soon as the app has a draft's post and its built result, that
draft's folder `out-drafts/<key>/` is deleted (everything in it was uploaded). A **failed** draft's folder is kept, so you can
look at what went wrong. At the start of the run, any draft folder that has not changed for 24 hours is deleted too, failed ones
included. Only folders directly inside `out-drafts/` (or the `--out` folder) are ever deleted. Without `--clean` nothing is
deleted, as before.

| Result | What it means | What to do |
|---|---|---|
| built | The checks passed and the post is in **Needs approval**. Any warnings are shown with the draft in the app | Approve the post in the app |
| failed | A check or the render failed. Nothing was sent. The reasons are printed and are on the draft in the app | Edit the draft in the app (it is queued again) or use **Build again** |
| changed in the app while it was being built | The draft was edited after it was claimed, so the app ignored this result | Nothing. The next run builds the new version |

One draft failing never stops the others. Exit code `0` if every draft was built (or none were waiting), `1` if a draft failed
or the app could not be reached, `2` for a missing or unsafe setting. Running it again is safe.

Each draft's files are in `out-drafts/<draft key>/`: the rendered assets, and `posts/<Brand>/<Platform>/<key>/` with exactly
what was sent for each platform. Details, including every message, are in `docs/publisher.md`.

## What it makes

| Draft format | Output in `out-drafts/<key>/<Brand>/<key>_<title>/` |
|---|---|
| `video` with `Scenes:` | An **explainer**: `video.mp4`, 25 to 40 seconds, narrated, with drawn scenes, sound effects and quiet music (`docs/explainer.md`) |
| `carousel` | `slide_01.png` onwards at 1080x1350, and a PDF for LinkedIn |
| `video` | `video.mp4` at 1080x1920: the hook, then each beat word by word over its own photo or clip, then the brand's end card, cut on the music's beat. A still of each scene in `frames/`, and `cover.png` (`docs/video.md`) |
| `card` | one `card.png` at 1080x1350: a stat card if the content has a `Stat:` line, a quote card if it has `Quote:`, otherwise a text card |
| `text` | nothing (the text is the post) |

### How to write a draft's content

**Text video**:

```
Hook: The opening line.
Beats:
- First point
- Second point
Close: The closing line.
Footnote on asset: Source: where the figure came from.
Visuals:
- stock: what to show behind the hook
- file: dogs/bella.jpg
- brand

Caption: anything from here down is not put on the asset
```

`Visuals:` is optional: one line per scene (hook first) saying what goes behind it. Without it each scene gets a photo or
clip from the brand's library, `media/<Brand>/`. Stock needs `PIXABAY_API_KEY`. See `docs/video.md`.

**Carousel** (the draft's title is the cover headline):

```
Sub: The line under the cover headline.
Slides:
1. Heading: Body text for this slide.
2. Another heading: More body text.
End: Text for the last slide.
Footnote on asset: optional

Caption: not put on the asset
```

**Cards**: see `docs/card-formats.md`.

Rules that matter:

- A slide is split into heading and body at the **last** colon followed by a space, so don't put ": " in the body text.
- "Footnote on asset" is optional. When present it appears small at the bottom of every frame.
- Text sizes shrink automatically for long lines. For video: hook up to 10 words, up to 5 beats of up to 10 words each (the claims check warns past these).

## Studio: everything on one page

Double-click `Studio.cmd` (or run `python studio.py`) to review videos, copy their words, mark them as uploaded and see what is
rendering, and to file them away when they are up. It runs on this computer only. See `docs/studio.md`.

## Uploading by hand

`python uploads.py` sorts finished videos into `out/2-manual` and `out/3-uploaded`, and makes `out/index.html`: each video to upload,
the platform it is for, and its words with copy buttons. See `docs/uploads.md`.

## Drawing videos with your own voice

Pictures that draw themselves while you talk, made from a design document (GDD) or a topic: one long video with
subtitles, and shorts. Full notes: `docs/live.md`.

1. **Write the session.** Give Claude the document and ask for a drawing video. It follows the `drawing-video` skill
   (`.claude/skills/drawing-video/SKILL.md`) and writes one text file. To write it yourself, copy `live/sessions/example.md`.
   This repo is public: keep a session that must stay private outside it, and give its path in place of its name.
2. **Make the silent video and the script.** Save the document as text outside the repo first.

   ```
   python live.py my-game --video --doc gdd.txt --private words.txt
   ```

   It stops if words do not fit a picture or a word on your private list appears, and lists every number that is not
   in the document. The silent mp4, the script and one image of every finished picture go in `out/live/my-game/video/`.
3. **Record.** Watch the silent mp4, then read the script straight through into one file. A phone is fine. If you fluff
   a line, say it again: the first try is cut. At each "Your turn", talk as long as you like.
4. **Put your voice in.** Once: `pip install faster-whisper` (it downloads a 500 MB model the first time).

   ```
   python live.py my-game --voice recording.m4a
   ```

   The long video, the shorts and `.srt` subtitles go in the same folder. Read what it prints: lines it cut as
   "said again", and lines you "never said".

The Train has its own pictures and eight devlogs: `python live.py the-train 08 --video`, then
`python live.py the-train 08 --voice recording.m4a` for the whole design in one long video.

## Extra assets

These are made on their own, not from a draft. Each has its own notes in `docs/`.

| Command | What it makes | Notes |
|---|---|---|
| `python motion.py out-drafts/<key>` | Old: a `video_motion.mp4` with a push-in and transitions. Not needed now that the text videos move by themselves | `docs/motion.md` |
| `python product_shots.py shots.example.json --out out/library/product-shots` | Screenshots of your own pages in phone or browser frames. Needs internet access | `docs/product-shots.md` |
| `python walkthrough.py walkthroughs/adoptdontshop.json --out out/library/walkthroughs` | "Screen recording" videos made by a script tapping through a demo copy of the product (AdoptDontShop and CreatrGrid). Needs the demo product running on your machine. `--check` proves the steps still work without making a video | `docs/walkthroughs.md` |
| `python live.py example` | Pictures that draw themselves from a short text file: present them live, or add your own voice for a long video, shorts and subtitles | `docs/live.md` |
| `python brandkit.py --out out` | Banners, avatars, highlight covers and link preview images per brand | `docs/brandkit.md` |
| `python find_cuts.py` | Clean start points and the tempo of each music track (`music/cuts.json`, `music/tempo.json`). Needs `librosa`. Only run after changing the tracks | `docs/music.md` |

## The steps pull.py runs

`pull.py` turns each draft into a one-row CSV (`out-drafts/<key>/posts.csv`) and runs these scripts on it. They can be run by
hand on that folder when debugging a draft.

| Script | What it does | Notes |
|---|---|---|
| `checks/claims_check.py` | Flags figures with no source, banned phrases and drafts that would not render | `docs/checks.md` |
| `render.py` | Carousels, cards, videos, covers, story versions (`--stories`) | `docs/card-formats.md` |
| `checks/visual_check.py` | Flags wrong sizes, unpainted corners, text at the edge and stale videos | `docs/checks.md` |
| `postprocess.py` | One PDF per carousel (LinkedIn document posts) and alt text per asset | `docs/postprocess.md` |
| `package.py` | One folder per brand, platform and post, with the right files and a per-platform caption | `docs/package.md` |
| `publisher_push.py` | Not run on its own: the code `pull.py` uses to send the post to the app | `docs/publisher.md` |

`gallery.py out-drafts/<key> --csv out-drafts/<key>/posts.csv` builds a review page for a draft's assets (`docs/gallery.md`).

## Changing the look

Each brand's templates are plain functions near the top of `render.py`
(`ads_*`, `isq_*`, `cg_*`). Colours and fonts come from each brand's design system.
Fonts are bundled in `fonts/`.

## If something goes wrong

| Problem | Fix |
|---|---|
| "Chrome not found" or blank images | Set `CHROME` (set-up step 3) |
| `ffmpeg: command not found` | Install ffmpeg (set-up step 1) and reopen the terminal |
| A draft failed | The reasons are printed and are on the draft in the app. Edit the draft, then run `python pull.py` again |
| `pull.py` says the key was refused (403) | The key has the **drafts** scope. Make one with **build** or **full** |
| `visual_check.py` says a video is stale after unzipping | Add `--skip-mtime` |

`.github/workflows/checks.yml` runs the tests on every pull request.
