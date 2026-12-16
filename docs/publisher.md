# Build drafts from social-publisher (pull.py)

social-publisher is the web app where drafts are written and the owner approves posts. `pull.py` claims the drafts waiting
there, builds each one into finished assets, and sends the post back so it waits in **Needs approval** (a trend draft's post
goes to **Trends** instead). Nothing is approved,
scheduled, published or deleted from here.

## Set up (once)

1. In social-publisher, open **System > Import keys** and make a key with the **build** scope (or **full**). The whole key is
   shown once. Copy it now. If you lose it, revoke it there and make another.
2. Set the two settings on the computer that runs the generator.

| Setting | Meaning |
|---|---|
| `PUBLISHER_URL` | The app's address: `https://social.ideasquared.co.uk`. Only `https://` is accepted (the key goes with every request), except `http://localhost` for testing |
| `PUBLISHER_IMPORT_KEY` | The import key from step 1. It starts `sp_import_`. Never put it in the repo or a chat |

   - Windows (PowerShell), for the open window only: `$env:PUBLISHER_URL = "https://social.ideasquared.co.uk"` then
     `$env:PUBLISHER_IMPORT_KEY = "sp_import_..."`
   - Mac or Linux, for the open window only: `export PUBLISHER_URL=https://social.ideasquared.co.uk` then
     `export PUBLISHER_IMPORT_KEY=sp_import_...`

## Build drafts

```
python pull.py                          # claim up to 10 waiting drafts, build them, send the posts, report each result
python pull.py --dry-run                # list what is waiting; claims nothing
python pull.py --limit 3                # claim at most 3 (1 to 20)
python pull.py --only ISQ-C07,CG-V02    # just these drafts
python pull.py --clean                  # delete each built draft's folder once the app has it (see "Where it keeps its files")
```

`pull.py` asks the app for drafts, builds them, sends each finished post as described under "How a post is sent", and tells the
app how it went. Nothing is
approved, scheduled, published or deleted from here: the post waits in **Needs approval**.

The import key must have the **build** scope (or **full**). A key with the **drafts** scope, which can only write drafts, is
refused with a 403 and `pull.py` says so. Safety: `https://` only (except
`http://localhost`), redirects are never followed, 401 stops the run, 429 waits for `Retry-After`, and the key is never printed.

### What it does for each draft

1. **Claim.** `POST /api/v1/import/drafts/claim` with the limit, this computer's name and `buildOn: "any"`, so drafts that
   need game footage (`buildOn: "local"`) are never taken here (see "Game trend videos"). The app marks the drafts `building`
   and lends them for 30 minutes. A draft whose lease ran out is offered again. If none are waiting it prints `Nothing to build.`
2. **Make a row.** The draft becomes one row with the columns `render.py` reads, written to `out-drafts/<key>/posts.csv`:

   | Draft | Row |
   |---|---|
   | planned week and weekday | **Week / day**, for example `Week 3 · Tue` |
   | planned date | **Scheduled for** |
   | brand, campaign, platform, also post to | **Brand**, **Campaign**, **Platform**, **Also post to** |
   | format `text`, `carousel`, `video` | **Format** `Text post`, `Graphic / carousel`, `Text-on-screen video` |
   | format `card` | `Stat card` if the content has a `Stat:` line, `Quote card` if it has `Quote:`, otherwise `Text card` |
   | key | **Asset ID** |
   | pillar, title, content, link | **Pillar**, **Title**, **Content**, **Link** |
   | check notes and sources | **Check before posting**: the check notes, then `Sources:` and one line `claim -> source` for each source. Because it is not empty, the claims check counts it as evidence for the figures |
   | music | **Music** (see below) |
   | kind `trend`, trend sound, trend use-by | **Kind** `trend`, **Trend sound**, **Trend use by** (all three empty for a standard draft). See "Trend drafts" below |

3. **Run the steps** on that row alone, in this order: claims check, render, image check, PDFs and alt text, packaging. Each is
   a script in this repo. Their `ERROR` and `FAIL` lines become messages with level `error`; their `WARNING` and `WARN`
   lines become messages with level `warning`. A message has the level, the rule (for example `unevidenced-figure` or `size`) and
   the detail. A step that stops without saying why becomes one error naming the step, with the last lines it printed.
   The lease is extended before rendering (a video can take minutes) and again just before the post is sent.
4. **If the checks pass**, the post is sent as described under "How a post is sent": the images, carousel slides, or video in
   parts with its cover, the same captions and the same outcomes. Then `POST /api/v1/import/drafts/<key>/result` is sent with
   `outcome: built` and the warnings. The app links the post to the draft.
5. **If a check or the render fails**, or the app refuses the post (for example a 422 for a brand it does not know, or a 409 because the
   post was already published), no post is sent for a check failure, and the result is `outcome: failed` with the messages.
   A refusal by the app is reported as a message with the rule `publish` and the app's own words.

### Outcomes

| What you see | Meaning |
|---|---|
| `built, sent for approval` | Passed. The post is in **Needs approval**. Warnings (for example `american-spelling`) are listed and stored on the draft |
| `built, sent to Trends, to post by hand with its sound` | Passed, and the draft is a trend. The post is on the app's **Trends** page, with no approval and no schedule |
| `failed, not sent` | At least one error. The reasons are printed and stored on the draft. The owner edits the draft or uses **Build again** |
| `changed in the app while it was being built (stale claim)` | The app answered 409 `stale_claim`: the draft was edited, or the lease ran out, so it ignored this result. Nothing else is done. The draft is claimed again on the next run. If the post had already been sent, the next build replaces it |
| `Stopped: ...` and `Not built: ...` | The key was refused, the app could not be reached or kept answering 429 or 5xx. The drafts not yet done stay claimed until their 30 minutes end, then are offered again |

**Planned times for drafts.** A draft keeps its planned slot: a date is sent as **Scheduled for**, so it is a `plannedDate` and the
app works out its time from the posting times even when the venture has saved no schedule settings. A draft planned by week and
weekday is sent as **Week / day**; in a venture with no week 1 saved it has no date in the app or here, so it gets no time until
week 1 is saved (or the owner chooses one when approving), and the app's answer says so.

Exit code: `0` if every claimed draft was built or went stale (or none were waiting), `1` if any draft failed, if the run
stopped, or if the app would not take a result, `2` for a missing or unsafe `PUBLISHER_URL` or `PUBLISHER_IMPORT_KEY` or a bad option.

### Music for a video

A draft is built alone, so the posting-order rotation in `music.py` (`docs/music.md`) does not apply. Instead: if the draft's **music** says `No` (or `off`, `none`, `silent`), the video is silent; if it names a track
of the brand (file name with or without the extension), that track is used; otherwise the track is chosen from the draft key, so
building the same draft again gives the same track. The music can also name another folder of tracks in `music/`: `Muck In` picks
from the Muck In soundtrack, and `Muck In/autumn-valley` picks that track (see `docs/music.md`). If the music names a track that does not exist, a warning says so and the choice
from the key is used. Adding or removing tracks for a brand can change the choice.

A **trend** draft is silent unless its music names one of the brand's tracks: no track is chosen from the key, because the
trending sound is added in the TikTok or Instagram app. A music name that is not one of the brand's tracks leaves it silent, with
a warning. The row's **Music** cell is `off`.

### Trend drafts

A draft whose `kind` is `trend` (a TikTok or Reels trend such as "I'm only staying for one drink") is built like any other, with
these differences:

1. The video is silent by default (see "Music for a video").
2. The post is sent with `kind: "trend"`, and the draft's `trendSound` and `trendUseBy` when it has them (a use-by date that is not
   a date is left out with a note). A standard draft sends none of these, so its post, and its fingerprint, are as before.
3. The app puts the post on its **Trends** page: no approval, no schedule. Someone downloads it there, adds the sound in the app
   and marks each account as posted. A trend usually has no planned slot, so the step's note "no planned slot was sent" is expected.
4. The app also makes the post a trend from the draft on its own, so an older copy of this generator that does not send `kind`
   still gives a trend post (its video would have music, though).

### Game trend videos (trend_build.py, on the owner's PC)

A draft with `buildOn: "local"` needs footage from the game Muck In, which only the owner's Windows PC can make. The app shows
it as **Needs game footage**, with its shot list. `pull.py` never claims it (it asks for `buildOn: "any"`, and `--dry-run` names
such drafts but does not list them as waiting). `trend_build.py` builds it on the PC, with the same settings as `pull.py`.

Its content has the usual `Hook:`, `Beats:` and `Close:` (the text on screen) and a `Shots:` list, one line per shot:
`- 0–3 s: paddocks — the pig wallows` (start and end in the video in seconds, the game's shot name, then what happens). The
shot names the game knows today are `overview`, `fields`, `orchard`, `yard`, `paddocks` and `shop`. For each draft:

1. **Footage.** One clip per shot, from one of three sources:
   - `--game`: the game's capture mode, once per shot, recording the shot's length rounded up to whole seconds (at least 1).
     Settings: `MUCKIN_EXE` (MuckIn.exe) and, on Windows, `MUCKIN_CAPTURE_SCRIPT` (the game repo's `tools\capture-shot.ps1`).
     With both on Windows it runs `powershell -ExecutionPolicy Bypass -File <script> -Exe <exe> -Shot <name> -Seconds <n>
     -Out <file>`; otherwise `<exe> -muckin-capture <name> -muckin-capture-seconds <n> -muckin-capture-out <file>`. The script
     exits 1 with one line `Capture failed: <reason>`, which is shown; the draft is left as below. A missing `MUCKIN_EXE` is a
     setting error (exit 2).
   - `--clips DIR` (default `footage`): `DIR/<key>/shot-01.mp4`, `shot-02.mp4`, ... (`.mp4`, `.mov`, `.mkv`, `.webm`, `.avi`),
     recorded by hand. With no `shot-NN` files at all, the first video files in the folder, in name order (`take 2` before
     `take 10`). Before claiming, the run lists the waiting `local` drafts (`GET /drafts?state=queued`) and claims only those
     whose clips are all there (`keys` and `buildOn: "local"`). For the others it prints each missing file with its length and
     description; they are not claimed and stay waiting in the app.
   - `--capture "<command>"`: the drafts are claimed (`buildOn: "local"`), then the command is run once per shot with
     `{shot}` (the shot name), `{n}` (1, 2, ...), `{seconds}` (whole seconds, as for `--game`), `{description}`, `{key}` and
     `{out}` filled in; it must write the clip to `{out}`
     (`out-trends/<key>/capture/shot-NN.mp4`). The template is split into arguments first and each placeholder is filled inside
     its own argument, so no shell is involved. A command that fails, takes longer than `--capture-timeout` (600 s) or writes
     nothing leaves the draft: nothing is reported, and the claim runs out after 30 minutes, so it is offered again.
   A clip ffprobe cannot read also leaves the draft, naming the file to record again.
2. **Video.** Each clip is cut to its shot's length (end minus start), scaled to fill 1080x1920 and cropped in the middle;
   a clip that is too short holds its last frame (a `footage` warning). The clips are joined in order. The hook, each beat and
   the close are drawn in the Wellyboot Games style (Chrome, render.py's fonts and colours) as panels near the top, each for an
   equal share of the video; the last has the Wellyboot Games lock-up. `motion.py`'s progress bar runs along the top. H.264,
   30 fps, fast start, **no audio**. The cover is the frame at half a second.
3. **Send.** The row, `package.py` and `publisher_push` exactly as for `pull.py`: the video in parts and its cover, then the post
   with `kind: "trend"`, `trendSound` and `trendUseBy`, then `outcome: built` (or `failed` with the messages). The post is on
   **Trends**.

| What you see | Meaning |
|---|---|
| `waiting for footage. Record these clips ...` | The listed files are missing. Record them and run again. Nothing was claimed or sent |
| `waiting for footage: the game capture did not make every clip` | The capture failed; its `Capture failed:` line (or its last lines) is shown. The draft is offered again after 30 minutes |
| `built, sent to Trends, to post by hand with its sound` | On the Trends page |
| `failed, not sent` | The draft has no usable `Shots:` list, is not a video, or ffmpeg failed. The app has the reasons |

Exit code as for `pull.py`; a draft waiting for footage is not a failure (`0`). `--dry-run` lists each `local` draft with its
trend, text, shots and whether its footage is ready, and claims nothing. `--only`, `--limit` and `--clean` (work folder
`out-trends/`) work as in `pull.py`. The recordings in `footage/` are never deleted.

### Where it keeps its files

Everything is under `out-drafts/` (`--out` changes it), in one folder per draft: `posts.csv`, the rendered files, `posts/` and
`.publisher.json` (the id of any video upload in progress, so a stopped run can resume; never the key). A draft's folder is
emptied and made again each time it is built. The app holds the real state of every draft;
there is no local list of what was built.

**`--clean`** keeps the disk small (for a home server, say). Without it nothing is deleted, as before. With it:

1. After a draft is reported **built** and the app accepts it, its folder `out-drafts/<key>/` is deleted at once: the post,
   its images or video and its cover are all in the app. The same when the app answers the result with a stale claim after the
   post was sent, because the post is in the app all the same.
2. A **failed** draft's folder is kept, to look at. So is the folder of a draft that went stale before anything was sent.
3. At the start of the run (not with `--dry-run`), any draft folder in which nothing has changed for 24 hours is deleted, failed
   ones included, and the run says which. Loose files in the work folder are left alone.
4. Only real folders directly inside the work folder are deleted. Both paths are resolved first, and a symlink, the work folder
   itself, or anything that leads outside it is refused. Draft keys are already limited to letters, numbers, `-` and `_`.

A resumable video upload is remembered in the draft's `.publisher.json`, so pruning a folder whose upload stopped half way
means the next build of that draft uploads the video from the start.

### Limits of this version

1. `--only` asks the app to claim just those keys (`keys` in the claim request). If the app does not know that field it answers 400
   or 422, `pull.py` says so and claims nothing. If it ignores the field, anything it hands out that was not asked for is left unbuilt, is named,
   and stays claimed until its 30 minutes end.
2. `--dry-run` lists drafts in the `queued` state. A draft whose lease ran out (state `building`) is not listed, but a real run does pick it up.
3. Video, carousel and card posts are sent as described under "How a post is sent". The product shot of a text post is not available in this flow.

## How a post is sent

1. One post per draft. Its key is the draft key. A key with anything but letters, numbers, `-` and `_` is skipped.
2. One version of the post for each platform folder `package.py` made (the draft's platform and also post to). The
   text is the same text as the `_caption.txt` or `_post.txt` file, because it comes from `captions.py`.
3. The brand, campaign, title, pillar, check notes and link. A link that does not start with
   `https://` is left out and the step says so.
4. The planned slot: a planned date is sent as a date; a planned week and weekday as week and day (see "Planned times for drafts").
5. The format: `text`, `card`, `carousel` or `video`, as in the draft.
6. For a trend draft only: `kind: "trend"`, `trendSound` and `trendUseBy` (from the row's **Kind**, **Trend sound** and **Trend use
   by**). See "Trend drafts".

| Format | Picture sent |
|---|---|
| Card | The packaged card image from the Instagram folder, or from the first platform's folder if there is no Instagram one. The app turns the PNG into a JPEG |
| Text post | None |
| Carousel | Every slide image, in slide order, up to 10 (the first is the cover). The app posts it itself to Instagram, to a linked Facebook Page and to a Discord channel with a webhook; every other account is posted by hand. See "Carousel slides" below |
| Video | The packaged `.mp4` (uploaded in parts) and its `_cover.png` (uploaded as an image, sent as the cover). The app posts it as a reel to Instagram and to a linked Facebook Page; every other account is posted by hand. See "Videos" below. With no `.mp4`: none, and the app treats the post as by hand |

### Carousel slides

The slides are the numbered PNGs `package.py` writes: `out/posts/<Brand>/<Platform>/<AssetID>/<AssetID>_<Platform>_01.png`,
`_02.png`, and so on. The step uses the **Instagram** folder's numbered PNGs if there are any, otherwise the first other
platform folder that has some. LinkedIn is never used for this: it has only a PDF. The files are put in number order (so `_2`
comes before `_10`), uploaded one at a time in that order, and sent together with the post.

- More than 10 slides: the first 10 are sent. The app keeps at most 10 images in a post. The step says which files were not sent.
- No slide images found: none are sent, the step says so, and the app treats the post as posted by hand.
- One slide: it is sent as a single image, which the app also treats as by hand.
- If one slide is refused (too large, interlaced or too big a PNG, or the network fails), that post is `refused` with the app's
  message and the slide's file name, and the run carries on with the next post. Nothing is remembered for it, so it is tried again.
- A carousel that was sent earlier, before slides were sent, counts as changed. It is sent again once, and the owner sees it as
  an update (or, if already approved, it goes back to waiting for approval). After that it is `unchanged` until a slide, the
  order, or the text changes.

### Videos

The files are the ones `package.py` writes: `out/posts/<Brand>/<Platform>/<AssetID>/<AssetID>_<Platform>.mp4` and
`<AssetID>_<Platform>_cover.png`. `package.py` copies the same `video.mp4` and `cover.png` into every platform folder, so the files
in the folders are identical, byte for byte. The step uses the **Instagram** folder's `.mp4` if it has one, otherwise the first platform folder
that has one, and takes the cover from that same folder. If the folders ever did differ, the Instagram one is the one sent,
because Instagram is the strictest platform and the app's own reel rules are checked against it.

Order for one post (the app's import API, section 12): the cover goes through the image upload; the video is declared
(file name, size, type, SHA-256) and, if the app already has exactly these bytes, nothing is sent ("already had these exact
bytes"); otherwise it is sent in fixed-size parts (the size comes from the app, 8 MiB at the moment) and finished; then the post is sent
with the video and the cover. A post has a video or images, never both.

- The file is never read whole. The SHA-256 is worked out in a first pass, a megabyte at a time, and each part is streamed
  from the disk while it is sent. A file is at most 500 MiB; a bigger or empty one is refused before anything is sent.
- Progress for a big file is plain: `ISQ-V01  sending part 3 of 12`, about ten lines for any file. The post's line says
  `video sent (27.4 MB)` and the summary says how many videos were sent and their size.
- **Resuming.** As soon as the app starts an upload, its id is written to `out/.publisher.json` (under `uploads`, for the brand
  and the file's SHA-256). If the run stops half way (network, rate limit, power), the next run asks the app which parts it
  holds and sends only the missing ones, then finishes. If the app no longer knows the upload (it forgets one that nobody touched
  for 24 hours), the step starts that file again. The id is forgotten once the video is stored. If the app refuses the file at the
  end, the id is forgotten too and the next run starts again.
- Each part is tried up to three times (waiting 2 then 4 seconds) after a network error or a 5xx. If that fails the post is `errored`
  (or the run stops, if the app cannot be reached) and the upload stays resumable.
- **Errors.** 413 (too big), 415 (not a readable MP4 or MOV) and 422 (the SHA-256 or size does not match, the cover is not
  an image) refuse that post with the app's message and the file's name; the run carries on. 401 and a 429 that keeps coming
  stop the run, as for images.
- **Warnings.** What the app says about the video (for example that the index is at the end of the file, so Instagram would refuse it, or a
  length, size or frame rate a platform does not allow) is printed under the post as `video warning:`. Videos from this generator
  are exported with fast start already. Warnings do not stop the import; the owner sees them when approving.
- **Changes.** The video's SHA-256 and the cover's bytes are part of the post's hash. A re-rendered video or a new cover sends the post
  again (a new cover alone does not upload the video again). An unchanged video is neither uploaded nor sent again.
- With no `.mp4` for the draft, no file is sent and the step says so; the app treats the post as by hand, as before. With no
  cover, the app picks its own.

## Brands the app does not have

A draft whose brand has no brand (or single-brand venture) with that name in the app is skipped with one line:

```
Skipped 1 rows for brand 'Example Brand': no brand with that name in the app.
```

To build it, add a brand with that name in the app.

## What the words mean

| Word | Meaning |
|---|---|
| `created` | New in the app. It is waiting for approval |
| `updated` | The post was waiting for approval (or was rejected) and now has the new content |
| `unchanged` | Same content as last time (every image and its order, or the video and its cover, included). The app compared it and found no change |
| `reopened for approval` | The post was approved but not yet published. The new content replaced the old, the approval was cleared, any schedule was removed, and the owner has to approve it again |
| `refused` | The app said no. The reason is printed under the post. Nothing was changed there |
| `errored` | The app failed (a 5xx) three times in a row. Run it again later |
| `not sent` | The run stopped early (bad key, rate limit, or the app was not reachable). Run it again: the draft is offered again |
| `skipped` | This tool did not send it, with the reason: no usable key, not packaged, no caption or card image missing. A draft for a brand the app does not have gets one line per brand instead (see "Brands the app does not have") |

Under a post you may also see `<platform>: skipped, no LinkedIn account for ...` (that one version was not imported, the rest
were) and `warning:` lines from the app, such as a caption that is longer than the platform allows. Warnings do not stop
the import. The step exits with `1` if any post was `refused` or `errored` or the run stopped early, and `0` otherwise.

| If the app says | What to do |
|---|---|
| 401 | The key is wrong or revoked. Make a new one and set `PUBLISHER_IMPORT_KEY`. The run stops |
| 409 | The post cannot change in its state (see below), or a post made in the app has the same code. Not retried. Change it in the app |
| 422 | The app cannot place the post. The lines under it say which field: usually a brand or account name |
| 413, 415, 422 on a video | That post is refused with the app's message and the file name; the run carries on |
| 429 | Too many failed attempts from this address. The step waits for the time the app gives (up to 60 seconds, twice), then stops |
| Network error, timeout, 5xx | Tried three times, waiting 2 then 4 seconds. If the app cannot be reached the run stops |

## When a draft is built again

Build it again. The app compares the new content with what it holds.

1. Waiting for approval, or rejected: updated in place.
2. Approved but nothing published: the content is replaced and the post goes back to **Needs approval**. The owner has to
   approve it again.
3. Published (or being published, or failed with an unknown result): refused with a 409. Change it by hand in the app.
4. Same content: unchanged, whatever its state.

A post made in the app's composer is never touched, even if its code is the same as a draft key (that is a 409).

## What is not sent yet

1. The carousel PDF (LinkedIn). Those posts arrive as reminders with the text and the planned slot, and the
   owner posts them by hand. Carousel slides beyond the tenth are not sent. A video draft with no `.mp4` is the same kind of reminder.
2. A choice of account when a brand has two accounts on one platform. Those posts are refused until the app has one.
3. The product shot of a text post.
