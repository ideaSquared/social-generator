# Social asset generator

Turns rows in the **Social posts** Google Sheet into finished carousels, cards and text videos.
No AI is involved: the sheet is the only input, and the same row always gives the same asset.

Brands supported: AdoptDontShop, ideaSquared, CreatrGrid.

So far it has only been run on Linux. The Windows and macOS steps below are the expected ones but are untested.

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

### 3. Tell it where Chrome is (only if step 5 says it cannot find Chrome)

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

This should end with `OK`. It does not need Chrome or the sheet.

### 5. Do a first render of one asset

1. Open the sheet, go to the **Social posts** tab, then File > Download > Comma-separated values.
2. Save the file as `posts.csv` in the `social-generator` folder.
3. Run:

```
python render.py posts.csv --out out --only ADS-C01
```

You should get `out/AdoptDontShop/ADS-C01_.../slide_01.png` and so on. If that works, setup is done.

`posts.csv` and `out/` are ignored by git, so they are never committed.

## Each week

Do the "Set up (once)" section first. After that, each week is four steps.

### 1. Download the sheet

1. Open the **Social posts** sheet and click the **Social posts** tab.
2. Click **File > Download > Comma-separated values**.
3. Move the downloaded file into the `social-generator` folder and rename it to `posts.csv`. Replace last week's.

### 2. Open a command window in the folder

- **Windows:** open the `social-generator` folder, click the address bar at the top, type `powershell` and press Enter.
- **Mac:** open the Terminal app, type `cd ` (with a space), drag the `social-generator` folder onto the window and press Enter.

### 3. Type this and press Enter

```
python week.py
```

Then wait. It can take several minutes. It makes the pictures, the text videos, the product screenshots and the folders
to upload from. When it finishes, a review page opens in your web browser.

The last lines tell you how it went:

| You see | What it means |
|---|---|
| `Done.` | Everything worked. Go to step 4 |
| `Done, but these failed: ...` | The posts are made, but the extra named there is not. Product shots need the internet |
| `STOPPED at "..."` | Nothing after that step was made. The lines above say which row of the sheet to fix. Fix it, then start again from step 1 |
| `posts.csv not found` | Step 1 was missed, or the file has a different name or is in another folder |

### 4. Check, then finish off in the sheet

1. Look through the review page.
2. In the sheet, type `Yes` in **Assets made** for the rows that were made.
3. Copy the new posts onto the posting tabs, using the files in the `out/posting-tabs` folder (see `docs/posting-tabs.md`).
4. Schedule the posts, as described under "Posting".

### Extra videos (optional)

`python week.py` does not make these. Type the longer line instead when you want them.

| You want | Type | Good to know |
|---|---|---|
| Moving versions of the text videos | `python week.py --motion` | Slow: a few minutes for each video |
| CreatrGrid screen-recording videos | `python week.py --walkthroughs creatrgrid` | Only works while a demo copy of CreatrGrid is running on your computer. Setting that up is a developer job (`docs/walkthroughs.md`) |
| AdoptDontShop screen-recording videos | `python week.py --walkthroughs adoptdontshop` | The same, with a demo copy of AdoptDontShop |

No internet? Type `python week.py --no-shots` to leave out the product screenshots.

If `PUBLISHER_URL` and `PUBLISHER_IMPORT_KEY` are set, `python week.py` also sends the posts to social-publisher for approval
as an extra step after the product shots (`docs/publisher.md`). If it fails, everything else is still made. Type `python week.py --no-publish` to leave it out.

### Where your files are

Everything is in the `out` folder.

| Folder | What is in it |
|---|---|
| `out/posts` | What you upload |
| `out/product-shots` | Product screenshots. A post that needs one says `Post with the image <file>` in **Check before posting**. These are not copied into `out/posts` |
| `out/posting-tabs` | Text to copy into the sheet's posting tabs |
| `out/walkthroughs` | Screen-recording videos, if you made them |

Upload from `out/posts`. It is split by brand, then by platform, then by post, for example
`out/posts/AdoptDontShop/Instagram/ADS-C01/` and `out/posts/AdoptDontShop/Facebook/ADS-C01/`. Each post folder holds
the files that platform needs and a caption adjusted for it (see `docs/package.md`). `out/posts/schedule.csv` lists every post in calendar order.

### Running one step on its own

You do not need this for the weekly job. `week.py` runs these for you, in this order:

```
python checks/claims_check.py posts.csv          # 1. catch missing sources and broken rows
python render.py posts.csv --out out --new-only  # 2. make assets for rows where "Assets made" is empty
python checks/visual_check.py out                # 3. catch wrong sizes, clipped text, stale videos
python gallery.py out --csv posts.csv            # 4. build the review page, out/index.html
python package.py out --csv posts.csv            # 5. sort everything into out/posts/<brand>/<platform>/<post>/
python posting_tabs.py posts.csv --out out       # 6. write the text for the sheet's posting tabs
python product_shots.py shots.example.json --out out/product-shots   # 7. product screenshots
python publisher_push.py posts.csv --out out     # 8. send the posts to social-publisher (only if it is set up)
```

Useful `render.py` options:

- `--only ADS-C01,CG-V03` renders just those Asset IDs.
- `--new-only` skips rows where "Assets made" is filled in.
- `--stories` also makes a 9:16 story version of every carousel.
- `--dry-run` reads the sheet and reports what it would make, without rendering.

## Build drafts from the app

Instead of typing a row in the sheet, drafts can be written in social-publisher (the **Drafts** screen). One command on this
computer builds them and sends the finished posts back for approval:

```
python pull.py
```

It needs the same two settings as `publisher_push.py` (`PUBLISHER_URL` and `PUBLISHER_IMPORT_KEY`), but the key has to be one
with the **build** scope (or **full**): make it in the app under **System > Import keys**. Set them as described in `docs/publisher.md`.
The key is never printed or written to a file. `--dry-run` first shows which drafts are waiting and claims nothing:

```
python pull.py --dry-run
python pull.py --limit 3
python pull.py --only ISQ-C07,CG-V02
```

What happens for each draft: the app lends it to this computer for 30 minutes (a "claim"). The draft is turned into a row like the
sheet's, and the usual steps run on that row alone: claims check, render, image check, PDFs and alt text, packaging. If
everything passes, the post is sent to the app (it waits in **Needs approval**, as for a sheet post) and the draft is reported
as built. Nothing is approved, scheduled or published from here. The work is kept in `out-drafts/<draft key>/`, apart from `out/`,
so the two ways of working cannot disturb each other. If there is nothing to build it prints `Nothing to build.`

| Result | What it means | What to do |
|---|---|---|
| built | The checks passed and the post is in **Needs approval**. Any warnings are shown with the draft in the app | Approve the post in the app |
| failed | A check or the render failed. Nothing was sent. The reasons are printed and are on the draft in the app | Edit the draft in the app (it is queued again) or use **Build again** |
| changed in the app while it was being built | The draft was edited after it was claimed, so the app ignored this result (a "stale claim") | Nothing. The next run builds the new version |

One draft failing never stops the others. The command exits with `0` if every draft was built (or changed meanwhile, or none
were waiting), `1` if a draft failed or the app refused or could not be reached, and `2` for a missing or unsafe setting. This is the
same convention as `publisher_push.py`. Running it again is safe: a draft that was built is not claimed again until it is edited
or built again from the app. A video draft picks its music from the draft key, so building it again gives the same track.
More detail, including every message, is in `docs/publisher.md`.

## Move the sheet into the app (one time)

Use this once, to retire the Google Sheet. It puts the sheet's campaigns into social-publisher and records the posts you already
scheduled by hand as "external posts", so the app knows they exist and the weekly drafting does not repeat them. The app never
publishes an external post, so nothing is posted twice. Rows that are still drafts are sent with the existing tool.

1. In the sheet, export two tabs as CSV: **Campaigns** (save it as `campaigns.csv`) and **Social posts** (save it as `posts.csv`).
2. In the app, open **System > Import keys** and make a key with the **Full** scope. Set the two settings for the open window
   (see `docs/publisher.md` for Windows and Mac): `PUBLISHER_URL` and `PUBLISHER_IMPORT_KEY`.
3. Do a dry run. It only reads from the app and prints a plan:

   ```
   python migrate_sheet.py --posts posts.csv --campaigns campaigns.csv
   ```

4. Read the plan. It lists the campaigns to create, update, leave alone or skip (with the reason), the Scheduled rows it will
   record, the Draft rows, and every skipped row. Fix anything under `PROBLEMS` in the sheet and run the dry run again.
5. Write it:

   ```
   python migrate_sheet.py --posts posts.csv --campaigns campaigns.csv --apply
   ```

   It prints a result for each campaign and external post, then a count check. Running it again is safe: the second time everything
   says `unchanged`.
6. Send the Draft rows with the command the script prints at the end. It needs the rendered files (`python week.py` first):

   ```
   python publisher_push.py posts.csv --out out --only-status Draft
   ```

7. Check the counts. This only reads, and it needs every Draft row to be in the app now:

   ```
   python migrate_sheet.py --posts posts.csv --campaigns campaigns.csv --final-check
   ```

   It exits with `0` when the sheet and the app agree.

| Word | Meaning |
|---|---|
| `to create`, `to update`, `unchanged` | In the plan: what `--apply` would do to that campaign or post |
| `created`, `updated`, `unchanged` | In the results: what the app did |
| `skipped` | Not sent, with the reason: the brand is not in the app, no Asset ID or `Text only`, no platform, no Status, or a repeated Asset ID. Skipped rows are not errors |
| `not possible` | The app already has a post or draft with that code, so it cannot also be an external post |
| `refused` | The app said no. The reason is printed under it and the run goes on with the next item |
| `errored` | The app failed (a 5xx) three times in a row. Run it again later |
| `PROBLEMS` | A stage word is not one the script knows, or a type or text is too long for the app. That campaign is not sent, and the exit code is `1` |

The sheet's words are changed like this (the table is at the top of `migrate_sheet.py`): Stage `Awareness`, `Consideration` and `Conversion` become the app's stages; `Advocacy` and `Retention` do not exist in the app, so no stage is sent and the plan lists those campaigns under "Stage not supported by the app (left empty)" (not an error). Type is sent as written (up to 60 characters). The campaign's status is always `planned`; if the sheet's Status says anything other than "In the plan", that sentence is added to **What to watch** as a line `Sheet status: ...` (once, and cut to the app's limit). An external post's title is cut to 120 characters with an ellipsis, and the plan lists each one.

Rows with Status `Draft` are never sent by `migrate_sheet.py`. Rows with any other Status (normally `Scheduled`) are only ever sent
as external posts, never as posts. The exit code is `0` only if nothing was refused, nothing had a problem and the counts match.
More detail is in `docs/publisher.md`.

## Posting

Posts are scheduled by hand, in one sitting a week, using each platform's own scheduler. Nothing in this repo posts for you.
`publisher_push.py` can send the posts to social-publisher so the owner approves them there (`docs/publisher.md`), including
the video files and their covers, but that app does the scheduling and posting, not this repo.

The sheet is the checklist. Its **START HERE** tab has the full steps; in short:

1. Open the **Schedule now** tab. It lists every post due in the next 7 days that is not scheduled yet, with the
   exact date and time to schedule it for, and anything overdue.
2. Click **Open** on a row. It goes to that post's row on the platform's tab, for example **Post - Instagram**.
   The row reads left to right:

   | Column | What to do |
   |---|---|
   | STEP 1 | Upload every file in the folder it names, for example `out/posts/AdoptDontShop/Instagram/ADS-C01/` |
   | STEP 2 | Copy the text in the green cell into the box the heading names |
   | STEP 3 | Schedule the post for the date and time in **Schedule for**, then type `Yes` in the yellow cell |

3. Typing `Yes` sets the row to Scheduled and takes it off **Schedule now**.

The green cell holds the same text as the `_caption.txt` or `_post.txt` file in the post's folder, because both come
from the rules in `captions.py`. What else is in a post's folder:

| File | What to do with it |
|---|---|
| `_01.png`, `_02.png`, ... or one `.png` | Upload as the post's images, in number order |
| `.pdf` (LinkedIn carousels) | Upload as a document post |
| `.mp4` | Upload as the video |
| `_cover.png` (videos only) | Optional: set it as the video's cover. Do not add it as an extra image |
| `_caption.txt`, `_post.txt` | The same text as the green cell. Do not upload it |
| `_alt.txt` | Paste into the platform's alt text box, if it has one. Do not upload it |

A text post that names an image in **Check before posting** (`Post with the image <file>`) shows that file name in
STEP 1, with its folder: `out/product-shots/<file>`. The image is made by `product_shots.py`, not `render.py`,
and `python week.py` runs that for you.

## What it makes

| Sheet format | Output in `out/<Brand>/<AssetID>_<title>/` |
|---|---|
| `Graphic / carousel` | `slide_01.png` onwards at 1080x1350 |
| `Text-on-screen video` | `video.mp4` at 1080x1920, every frame as a PNG, and `cover.png`. With tracks in `music/<Brand>/`, the video has quiet music under it (`docs/music.md`) |
| `Text card`, `Stat card`, `Quote card` | one `card.png` at 1080x1350 |
| `Text post` | nothing (the text is the post) |

## The sheet

The tool reads one tab, **Social posts**. It finds columns by their header name, so columns can be reordered but
not renamed. The **Templates** tab has a copyable Content template for each format.

The other tabs are for scheduling and are not read by the tool:

| Tab | What it is |
|---|---|
| START HERE | The scheduling steps, and the settings: the date of week 1, an optional break, and the time of day for each platform |
| Schedule now | The weekly to-do list. Fills itself in |
| Post - LinkedIn, Post - X, Post - Instagram, Post - Facebook, Post - TikTok | One row per post on that platform, with the upload folder, the text to paste and the time to schedule it for |
| Engine (hidden) | Turns each row's **Week / day** into a date |

The columns of **Social posts** the tool uses:

| Column | Used by | What it does |
|---|---|---|
| Brand | all | Picks the design |
| Format | all | Picks what gets made |
| Asset ID | all | Unique name for the post and its folder. Text posts have one too (`ISQ-L01`, `CG-X01`) |
| Title | render | Carousel cover headline |
| Content | all | The script, then the caption |
| Pillar | render | Small label on the asset |
| Assets made | render | `--new-only` skips rows where this is filled |
| Music | render | Optional. `No` leaves that row's video silent. Empty means music, if the brand has tracks |
| Platform, Also post to, Week / day | gallery, checks, posting tabs | Grouping, filters and the X length check |
| Scheduled for | the sheet | For a seasonal post with no **Week / day**: its calendar date. The sheet schedules it on that date |
| Check before posting | gallery, checks | Source for each claim; `allow:` overrides |
| Ready? | you | Filled in by the sheet: `OK`, or what is missing |

### How to write the Content cell

**Text video**:

```
Hook: The opening line.
Beats:
- First point
- Second point
Close: The closing line.
Footnote on asset: Source: where the figure came from.

Caption: anything from here down is not put on the asset
```

**Carousel** (the Title column is the cover headline):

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
- Text sizes shrink automatically for long lines, but keep beats under about 12 words.

## All the tools

Each is a separate script with its own notes in `docs/`.

| Script | What it does | Notes |
|---|---|---|
| `render.py posts.csv --out out` | Carousels, cards, videos, covers, story versions | `docs/card-formats.md` |
| `package.py out --csv posts.csv` | One folder per brand, platform and post, with the right files and a per-platform caption | `docs/package.md` |
| `posting_tabs.py posts.csv --out out` | The post code and paste-ready text for each platform tab in the sheet | `docs/posting-tabs.md` |
| `postprocess.py all out` | One PDF per carousel (LinkedIn document posts) and alt text per asset | `docs/postprocess.md` |
| `motion.py out` | A `video_motion.mp4` per video with a progress bar, slow push-in and transitions. Slow: a few minutes per video | `docs/motion.md` |
| `music/<Brand>/` | Not a script: a pool of tracks per brand. `render.py` and `motion.py` put them under that brand's videos in turn | `docs/music.md` |
| `find_cuts.py` | Finds clean start points in each music track and writes `music/cuts.json`. Needs `librosa`. Only run after changing the tracks | `docs/music.md` |
| `gallery.py out --csv posts.csv` | One review page showing each week's posts, captions and check notes | `docs/gallery.md` |
| `brandkit.py --out out` | Banners, avatars, highlight covers and link preview images per brand | `docs/brandkit.md` |
| `product_shots.py shots.example.json --out out/product-shots` | Screenshots of your own pages in phone or browser frames. Needs internet access | `docs/product-shots.md` |
| `walkthrough.py walkthroughs/adoptdontshop.json --out out/walkthroughs` | "Screen recording" videos made by a script tapping through a demo copy of the product (AdoptDontShop and CreatrGrid). Needs the demo product running on your machine. `--check` proves the steps still work without making a video | `docs/walkthroughs.md` |
| `checks/claims_check.py posts.csv` | Flags figures with no source, banned phrases and rows that would not render | `docs/checks.md` |
| `checks/visual_check.py out` | Flags wrong sizes, unpainted corners, text at the edge and stale videos | `docs/checks.md` |
| `publisher_push.py posts.csv --out out` | Sends each packaged post (images, or the video and its cover) to social-publisher, where the owner approves it. Needs `PUBLISHER_URL` and `PUBLISHER_IMPORT_KEY`. `--check` and `--dry-run` first | `docs/publisher.md` |
| `migrate_sheet.py --posts posts.csv --campaigns campaigns.csv` | One-off move of the retired sheet into the app: campaigns, and scheduled rows as external posts. Dry run unless `--apply`. Needs a Full key | `docs/publisher.md` |
| `pull.py` | Claims the drafts waiting in social-publisher, builds each one with the steps above, sends the finished post back and reports built or failed. Needs a `build` key. `--dry-run` first | `docs/publisher.md` |
| `automate.py --out out --every 60` | Does all the weekly steps on a timer, rendering only rows that changed | `docs/automate.md` |

## Run it on GitHub instead (optional)

`.github/workflows/render.yml` does the weekly steps on GitHub and attaches a zip of the assets to the workflow run.

This repo is public. That means the zip and the run's log (which prints text from the sheet) are open to everyone before you post: anyone can read the log, and anyone with a GitHub account can download the zip.
Use this only if that is acceptable; running it on your own computer keeps drafts private.

1. In the sheet: File > Share > Publish to web. Choose the **Social posts** tab and **Comma-separated values**, then Publish. Copy the link.
   That link is readable by anyone who has it, so skip this section if you would rather not publish the tab.
2. In the GitHub repo: Settings > Secrets and variables > Actions > New repository secret. Name it `SHEET_CSV_URL` and paste the link.
3. Actions > Render social assets > Run workflow. Leave "only" blank to render every row where "Assets made" is empty.
4. When it finishes, download `social-assets` from the run's Artifacts section.

It only runs when you start it; there is no timer. `.github/workflows/checks.yml` runs the tests on every pull request.

## Run it on an always-on box (optional)

The normal way to use this tool is on your own computer, with the steps under "Each week".
This section is only for running it unattended.

`automate.py` does the weekly steps on a timer and serves the review page, so the only manual jobs left are
approving and posting. It runs in Docker on any always-on Linux box. Details are in `docs/automate.md`.

Rendering is heavy on the processor (headless Chrome and ffmpeg). On a low-power mini PC the first pass, which renders
every row, can be too slow to be useful. You can also run one pass on your own computer instead of the weekly steps:
`python automate.py --out out` (see `docs/automate.md` for the settings it needs).

This has been tested by running `automate.py` on Linux. The Docker image and compose file have not been built or run yet.

**One-time set-up**

1. Make a Google service account (this is what lets the box read the sheet without publishing it):
   1. Go to [console.cloud.google.com](https://console.cloud.google.com), create a project, and enable the **Google Sheets API**.
   2. IAM & Admin > Service accounts > Create service account. No roles are needed.
   3. Open the account > Keys > Add key > JSON. A key file downloads.
   4. In the sheet, click Share and add the service account's email address as **Editor**.
2. On the box, get the code. The repo is public, so no key or login is needed:
   ```
   git clone https://github.com/ideaSquared/social-generator.git
   cd social-generator/deploy
   ```
3. Put the key file at `deploy/secrets/service-account.json` and make it readable by the container: `chmod 644 secrets/service-account.json`.
4. Copy the settings file and fill in `SHEET_ID`:
   ```
   cp .env.example .env
   ```
5. Start it:
   ```
   docker compose up -d --build
   ```
6. Point your reverse proxy at port `8087` on the box, for example as `social.home.example.com`.

`.env` and the key file are ignored by git. Never commit them: this repo is public, so anything committed is visible to everyone.

**Day to day**

- Edit the sheet. Within an hour the review page and `posts/` folders update. Only rows whose text changed are rendered again.
- Open the review page, approve, and upload from `posts/<Brand>/<Platform>/<Asset ID>/`.
- "Assets made" is filled in for you. Putting new posts on the sheet's posting tabs is still yours to do:
  run `posting_tabs.py` on `posts.csv` (see `docs/posting-tabs.md`).
- `docker compose logs -f runner` shows what it did. `<review page>/status.json` shows the last result.
- To update the code: `git pull && docker compose up -d --build`.

The review page shows unpublished drafts. Keep it on your home network, or put a login in front of it.

## Changing the look

Each brand's templates are plain functions near the top of `render.py`
(`ads_*`, `isq_*`, `cg_*`). Colours and fonts come from each brand's design system.
Fonts are bundled in `fonts/`.

## If something goes wrong

| Problem | Fix |
|---|---|
| "Chrome not found" or blank images | Set `CHROME` (set-up step 3) |
| `ffmpeg: command not found` | Install ffmpeg (set-up step 1) and reopen the terminal |
| A row is skipped | Check its **Ready?** cell in the sheet, then run `checks/claims_check.py` |
| `--new-only` makes nothing | Every row has "Assets made" filled in. Clear the cell for rows you want remade |
| `visual_check.py` says a video is stale after unzipping | Add `--skip-mtime` |
