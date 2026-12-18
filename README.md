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

## Build the drafts

Write drafts in social-publisher (the **Drafts** screen). Then, on this computer:

```
python pull.py
```

For each waiting draft it runs the claims check, renders the assets, runs the image check, makes the PDF and alt text,
packages the post per platform and sends it back to the app. The post waits in **Needs approval**.

A **trend** draft (kind `trend`, for a TikTok or Reels trend that needs the platform's trending sound) is built the same way,
but its video has no music of its own unless the draft's music names a track, and the post goes to the app's **Trends**
page instead of Needs approval, with the sound and use-by date from the draft. Add the sound in the TikTok or Instagram app
and post it by hand from there. See "Trend drafts" in `docs/publisher.md`. A trend that needs game footage is not built here:
see "Game trend videos (on your PC)" below.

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
| built, sent to Trends | The same, for a trend draft. The post is on **Trends**, with no approval and no schedule | Download it from Trends, add the sound in the app, post it and mark it as posted |
| failed | A check or the render failed. Nothing was sent. The reasons are printed and are on the draft in the app | Edit the draft in the app (it is queued again) or use **Build again** |
| changed in the app while it was being built | The draft was edited after it was claimed, so the app ignored this result | Nothing. The next run builds the new version |

One draft failing never stops the others. Exit code `0` if every draft was built (or none were waiting), `1` if a draft failed
or the app could not be reached, `2` for a missing or unsafe setting. Running it again is safe.

Each draft's files are in `out-drafts/<draft key>/`: the rendered assets, and `posts/<Brand>/<Platform>/<key>/` with exactly
what was sent for each platform. Details, including every message, are in `docs/publisher.md`.

## Game trend videos (on your PC)

Some Wellyboot Games trend drafts ("I'm only staying for one drink", "Copy the pig") are acted out with footage from Muck In.
That footage can only come from the game on your Windows PC, so these drafts say **Needs game footage** in the app (their
`buildOn` is `local`) and `pull.py` on the home server never takes them. `trend_build.py` builds them on your PC.

Each of these drafts has a shot list in its content, one line per shot: where it starts and ends in the video (seconds), the
game's **shot name**, then what happens:

```
Shots:
- 0–3 s: paddocks — the pig wallows while the farmer watches
- 3–5 s: yard — the farmer gives up and sits in the mud
```

The shot names the game knows today: `overview` (high sweep across the farm), `fields` (low track along the crops), `orchard`
(low dolly past the strawberry beds), `yard` (arc round the windmill, barn and silo), `paddocks` (low drift along the pig pen
and wallow) and `shop` (pass in front of the seed shop). More can be added in the game (`StreamingAssets/Shots/<name>.json`).

The finished video is the clips joined in shot order, each cut to its shot's length, with the draft's hook, beats and close on
top in the Wellyboot Games style, vertical 1080x1920, **no music**. It goes to the app's **Trends** page like any trend: add the
trending sound in TikTok and post it by hand.

### Steps (the game records the shots)

The game has a capture mode: run with a shot name, it plays that camera move and writes one 1080x1920 clip. `trend_build.py
--game` runs it once per shot, for the shot's length rounded up to whole seconds (at least 1). A small game window opens for each
shot; leave the PC alone until it closes.

1. Once, set where the game and its capture script are. In PowerShell (use your own paths):

   ```
   setx MUCKIN_EXE "B:\GameDev\game-muck-in\Builds\capture-dev\MuckIn.exe"
   setx MUCKIN_CAPTURE_SCRIPT "B:\GameDev\game-muck-in\tools\capture-shot.ps1"
   ```

   `setx` keeps them for every new window; close this window and open a new one. (For this window only:
   `$env:MUCKIN_EXE = "..."` and `$env:MUCKIN_CAPTURE_SCRIPT = "..."`.)
2. Set `PUBLISHER_URL` and `PUBLISHER_IMPORT_KEY`, as in set-up step 5 (a **build** key).
3. See what is waiting: `python trend_build.py --dry-run --game` prints each trend, its text and shots, and the first capture
   command it would run.
4. Build and send:

   ```
   python trend_build.py --game
   ```

   For each shot it runs
   `powershell -ExecutionPolicy Bypass -File <MUCKIN_CAPTURE_SCRIPT> -Exe <MUCKIN_EXE> -Shot <name> -Seconds <n> -Out <file>`.
   `built, sent to Trends` means it is on the Trends page. If a capture fails, the run shows the game's
   `Capture failed: <reason>` line (for example a shot name the game does not know) and leaves the draft: nothing is sent, and
   it is offered again after 30 minutes. Fix the draft's shot name in the app, or the game, and run again.

Without `MUCKIN_CAPTURE_SCRIPT` (or not on Windows), `--game` runs the game directly:
`MuckIn.exe -muckin-capture <name> -muckin-capture-seconds <n> -muckin-capture-out <file>` (the reason for a failure is then only
in the game's log). `--capture-timeout 900` gives each capture longer than the default 600 seconds.

### Steps (recording the clips yourself)

1. Set `PUBLISHER_URL` and `PUBLISHER_IMPORT_KEY` in PowerShell, as in set-up step 5 (a **build** key).
2. See what is waiting and what to record:

   ```
   python trend_build.py --dry-run
   ```

   For each draft it prints the trend, the sound, the text and the shots, and the files it needs, for example
   `footage\WB-T01\shot-01.mp4  (3 s: paddocks — the pig wallows while the farmer watches)`.
3. Play Muck In and record each shot with **OBS** (Settings > Output > Recording Format: mp4) or **Unity Recorder** (in the
   editor: Window > General > Recorder, Movie, MP4). Any landscape or portrait size works: the middle is cropped to vertical,
   so keep the action in the centre. Record a little longer than the shot; only the start is used.
4. Put the clips in `footage\<draft key>\` inside this folder, named `shot-01.mp4`, `shot-02.mp4` and so on (`.mov`, `.mkv`,
   `.webm` and `.avi` work too). If you do not rename them, the first video files in that folder are used, in name order.
5. Build and send:

   ```
   python trend_build.py
   ```

   A draft whose clips are not all there yet is not taken: the run says exactly which files are missing, and the draft keeps
   waiting in the app. Run it again when they are there.

Your recordings are never deleted. `--clips D:\Recordings` reads them from another folder (`D:\Recordings\<draft key>\`).

### Any other capture command

`--capture "<command>"` runs your own command once per shot; it must write the clip to `{out}`. Placeholders: `{shot}` the shot
name, `{n}` its number (1, 2, ...), `{seconds}` its length in whole seconds, `{description}` what happens, `{key}` the draft key,
`{out}` the file to write. Each placeholder is passed as one argument (no shell), so spaces and quotes in it are safe. This is
the same as `--game`:

```
python trend_build.py --capture "B:\GameDev\game-muck-in\Builds\capture-dev\MuckIn.exe -muckin-capture {shot} -muckin-capture-seconds {seconds} -muckin-capture-out {out}"
```

Other options, as in `pull.py`: `--only WB-T01`, `--limit 3`, `--clean` (deletes `out-trends\<key>\` once the app has the post).
Details are in `docs/publisher.md`, "Game trend videos".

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

## Uploading by hand

`python uploads.py` sorts finished videos into `out/2-manual` and `out/3-uploaded`, and makes `out/index.html`: each video to upload,
the platform it is for, and its words with copy buttons. See `docs/uploads.md`.

## Extra assets

These are made on their own, not from a draft. Each has its own notes in `docs/`.

| Command | What it makes | Notes |
|---|---|---|
| `python motion.py out-drafts/<key>` | Old: a `video_motion.mp4` with a push-in and transitions. Not needed now that the text videos move by themselves | `docs/motion.md` |
| `python product_shots.py shots.example.json --out out/library/product-shots` | Screenshots of your own pages in phone or browser frames. Needs internet access | `docs/product-shots.md` |
| `python walkthrough.py walkthroughs/adoptdontshop.json --out out/library/walkthroughs` | "Screen recording" videos made by a script tapping through a demo copy of the product (AdoptDontShop and CreatrGrid). Needs the demo product running on your machine. `--check` proves the steps still work without making a video | `docs/walkthroughs.md` |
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
