# Send the posts to social-publisher

```
python publisher_push.py posts.csv --out out
```

social-publisher is the web app where the owner approves posts. This step sends it every post that `package.py` made, so
the posts are waiting in its approval list. It sends one post per row of the sheet, with one version per platform. Nothing
is scheduled or published by this step: that only happens after the owner approves a post in the app.

It is optional. Without the two settings below, `week.py` and `automate.py` skip it.

## What it sends

1. For each row that was packaged, one post. Its key is the row's **Asset ID**. A row with no usable Asset ID (empty, `Text only`,
   or one with anything but letters, numbers, `-` and `_`) is listed as skipped.
2. One version of the post for each platform folder `package.py` made (the row's **Platform** and **Also post to**). The
   text is the same text as the `_caption.txt` or `_post.txt` file, because it comes from `captions.py`.
3. The brand, **Campaign**, **Title**, **Pillar**, **Check before posting** and **Link**. A link that does not start with
   `https://` is left out and the step says so.
4. The planned slot. `Week 3 · Tue` is sent as week 3, Tuesday. A row with no week (a seasonal post) sends the date in
   **Scheduled for**, written `2026-12-24`, `24/12/2026` or `24 Dec 2026`. A slot that cannot be read is left out and the
   step says so. The app works out the time of day from its own schedule settings.
5. The format: `Text post` is `text`, the three card formats are `card`, `Graphic / carousel` is `carousel` and
   `Text-on-screen video` is `video`.

| Format | Picture sent |
|---|---|
| Card | The packaged card image from the Instagram folder, or from the first platform's folder if there is no Instagram one. The app turns the PNG into a JPEG |
| Text post | The product shot named in **Check before posting** (`Post with the image <file>`), if the file is in `out/product-shots`. Otherwise none |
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
  again (a new cover alone does not upload the video again). An unchanged video is neither uploaded nor sent again. A video row that was sent
  before videos had files counts as changed and is sent once more.
- With no `.mp4` for the row, no file is sent and the step says so; the app treats the post as by hand, as before. With no
  cover, the app picks its own.

## Set up (once)

1. In social-publisher, open **System > Import keys** and make a key. The whole key is shown once. Copy it now. If you lose
   it, revoke it there and make another.
2. Set the two settings on the computer that runs the generator.

| Setting | Meaning |
|---|---|
| `PUBLISHER_URL` | The app's address: `https://social.ideasquared.co.uk`. Only `https://` is accepted (the key goes with every request), except `http://localhost` for testing |
| `PUBLISHER_IMPORT_KEY` | The import key from step 1. It starts `sp_import_`. Never put it in the sheet, the repo or a chat |

   - Windows (PowerShell), for the open window only: `$env:PUBLISHER_URL = "https://social.ideasquared.co.uk"` then
     `$env:PUBLISHER_IMPORT_KEY = "sp_import_..."`
   - Mac or Linux, for the open window only: `export PUBLISHER_URL=https://social.ideasquared.co.uk` then
     `export PUBLISHER_IMPORT_KEY=sp_import_...`
   - On the always-on box: put both in `deploy/.env` (see `deploy/.env.example`). That file is not committed.

3. Make the posts as usual (`python week.py`, or `automate.py`). The step needs `out/posts/`.

## Each time

1. Check the names. In the sheet, **Brand** has to match a brand in the app, and each platform needs an account there.

   ```
   python publisher_push.py posts.csv --out out --check
   ```

   It prints what the key can see, then each sheet brand and where it lands in the app, then a list of anything with no
   match. Fix the name in the sheet or in the app, and run it again. It exits with `1` while that list is not empty.
   A brand with two accounts on one platform is listed too: the app never guesses between them, so those posts are refused.

2. See what would be sent. This calls nothing.

   ```
   python publisher_push.py posts.csv --out out --dry-run
   ```

   Each post shows its key, brand, campaign, format, slot, the length of each caption and the image or images it would upload (a carousel lists each slide file, in order; a video shows the video file with its size, and the cover). A
   post marked `would not be sent again` is the same as last time.

3. Send them.

   ```
   python publisher_push.py posts.csv --out out
   ```

   `python week.py` and `automate.py` do this for you when both settings are set. `python week.py --no-publish` skips it.

Options: `--history-only` sends only what you already scheduled or posted by hand (see "Posts you already scheduled..."); `--post-tabs DIR` reads
the four Post tabs from CSV exports; `--no-history` does not read them. `--only ISQ-C01,CG-X03` sends just those posts. `--only-status Draft` (or `Draft,Approved`) sends just the rows whose **Status** column has one of those words, in any case; a row with no Status is left out when it is used. `--brand ideaSquared` sends just that brand. `--force` sends
every post again, even if it is the same as last time.

## Posts you already scheduled or posted by hand (the Post tabs)

The sheet's four tabs `Post - LinkedIn`, `Post - X`, `Post - Facebook_Instagram` and `Post - TikTok` are what you work from when
you post by hand in Meta Business Suite, LinkedIn, X or TikTok's own scheduler. When you type **Yes** in the `STEP 3` column, that post is
already scheduled (or posted) on that platform for the date and time in `Schedule for` (UK time, such as `Mon 30 Nov 2026, 12:00`).

If those posts were sent to the app as ordinary posts, the app would post them a second time. So this step reads the four tabs and
sends each **Yes** as `handledOutside`: the app records the account as posted by hand outside the app, at that time. The app never posts
it, it does not need approval, and it is not in **Needs approval**, **Ready to post** or the failure lists. It shows on the Calendar and on
the Posts page at that time as "Posted by hand (from the sheet)", or "Scheduled outside the app for <date>" while the time is still ahead.

- `Yes` in any case, with spaces around it, counts (`yes`, ` YES `). Anything else, including blank, `No` and `Scheduled`, does not.
- `Post - Facebook_Instagram` is for both accounts: one Yes records Facebook and Instagram.
- The time is read as UK time and sent in UTC, so summer time is right: `Mon 1 Jun 2026, 12:00` is 11:00 UTC and `Mon 30 Nov 2026, 12:00`
  is 12:00 UTC. A time that does not exist (01:30 on the day the clocks go forward), a weekday that does not match the date, or a Yes with no
  readable time stops **that post** from being sent at all, with the tab and row, because sending it as an ordinary post is the danger. The
  other posts still go.
- Columns are found by the start of their heading in row 1 (`Post code`, `Schedule for`, `STEP 3`), not by position. A tab or a column that is
  missing stops the whole run before anything is sent, and says which: `The sheet has no tab called "Post - TikTok".`
- A row whose platforms are **all** handled this way needs no rendered files, and uploads nothing. A row that is only partly handled sends its
  files as usual, for the platforms the app will post.
- A code that says Yes in a Post tab but is not in `Social posts` is reported (`warning: isq-x99 says Yes in "Post - LinkedIn" (row 7) ...`)
  and nothing is sent for it. A Yes for a platform the post does not have (Facebook on a post that is only LinkedIn and Instagram) is ignored.
- **Needs a `full` import key.** A `build` or `drafts` key is refused by the app (`403`, `key_scope`) for these posts.
- Taking a Yes **out** of the sheet later does not make the app post it. The app keeps it as handled outside, and the step says so. To hand it back to the app,
  open the post in the app and use **Undo: let the app handle this account**: the account becomes a draft again and the post waits for approval.
- Adding a Yes, taking one away or changing its time changes what is sent, so that post is sent again. Rows that did not change are `unchanged`.

How the tabs are read: with `SHEET_ID` and `GOOGLE_CREDENTIALS` set, the same way `automate.py` reads the sheet (the service account must be
able to read the whole spreadsheet, not just one tab). Or put a CSV export of each tab in a folder, named exactly like the tab (`Post - LinkedIn.csv`,
`Post - X.csv`, `Post - Facebook_Instagram.csv`, `Post - TikTok.csv`), and pass `--post-tabs thatfolder`. With neither, the step warns loudly that
the tabs were not read, and sends as before. `--no-history` does that on purpose.

**First time, step by step:**

1. Make an import key with the `full` scope in the app (**System > Import keys**), and set `PUBLISHER_URL` and `PUBLISHER_IMPORT_KEY` as above, and
   `SHEET_ID` and `GOOGLE_CREDENTIALS` (or export the four tabs to a folder).
2. Download the `Social posts` tab as `posts.csv` (or let `automate.py` do it).
3. See what would be sent. Nothing is called.

   ```
   python publisher_push.py posts.csv --out out --dry-run
   ```

   Each post says `handled outside the app:` with each platform and time, and `the app will post:` with the rest. The first line is the totals,
   for example `212 posts: 148 fully handled outside, 20 partly, 44 for the app`. Look for a post that says `the app will post:` for something you
   already scheduled: it means that tab has no Yes for it.
4. Record the history first, quickly. This sends only the rows that have at least one Yes, with no images or videos:

   ```
   python publisher_push.py posts.csv --out out --history-only
   ```

   Open the app's Calendar and Posts page and check a few. Past posts are hidden on the Posts page until you tick **Show past posts**.
5. Then send the rest as usual (`python publisher_push.py posts.csv --out out`). A row that is partly handled is sent again, once, with its files for
   the platforms the app will post. A row that is fully handled is `unchanged`.

## Build drafts from the app (pull.py)

```
python pull.py                          # claim up to 10 waiting drafts, build them, send the posts, report each result
python pull.py --dry-run                # list what is waiting; claims nothing
python pull.py --limit 3                # claim at most 3 (1 to 20)
python pull.py --only ISQ-C07,CG-V02    # just these drafts
```

In this flow the draft is written in the app, not in the sheet. `pull.py` asks the app for drafts, builds them with the same
steps as the sheet flow, sends each finished post with the code described above, and tells the app how it went. Nothing is
approved, scheduled, published or deleted from here: the post waits in **Needs approval**.

The import key must have the **build** scope (or **full**). A key with the **drafts** scope, which can only write drafts, is
refused with a 403 and `pull.py` says so. Settings and safety are the same as above: `https://` only (except
`http://localhost`), redirects are never followed, 401 stops the run, 429 waits for `Retry-After`, and the key is never printed.

### What it does for each draft

1. **Claim.** `POST /api/v1/import/drafts/claim` with the limit and this computer's name. The app marks the drafts `building`
   and lends them for 30 minutes. A draft whose lease ran out is offered again. If none are waiting it prints `Nothing to build.`
2. **Make a row.** The draft becomes one row with the sheet's columns, written to `out-drafts/<key>/posts.csv`:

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

3. **Run the steps** on that row alone, in this order: claims check, render, image check, PDFs and alt text, packaging. Each is
   the same script `week.py` runs. Their `ERROR` and `FAIL` lines become messages with level `error`; their `WARNING` and `WARN`
   lines become messages with level `warning`. A message has the level, the rule (for example `unevidenced-figure` or `size`) and
   the detail. A step that stops without saying why becomes one error naming the step, with the last lines it printed.
   The lease is extended before rendering (a video can take minutes) and again just before the post is sent.
4. **If the checks pass**, the post is sent with `publisher_push.py`'s own code: the same images, carousel slides, or video in
   parts with its cover, the same captions and the same outcomes. Then `POST /api/v1/import/drafts/<key>/result` is sent with
   `outcome: built` and the warnings. The app links the post to the draft.
5. **If a check or the render fails**, or the app refuses the post (for example a 422 for a brand it does not know, or a 409 because the
   post was already published), no post is sent for a check failure, and the result is `outcome: failed` with the messages.
   A refusal by the app is reported as a message with the rule `publish` and the app's own words.

### Outcomes

| What you see | Meaning |
|---|---|
| `built, sent for approval` | Passed. The post is in **Needs approval**. Warnings (for example `american-spelling`) are listed and stored on the draft |
| `failed, not sent` | At least one error. The reasons are printed and stored on the draft. The owner edits the draft or uses **Build again** |
| `changed in the app while it was being built (stale claim)` | The app answered 409 `stale_claim`: the draft was edited, or the lease ran out, so it ignored this result. Nothing else is done. The draft is claimed again on the next run. If the post had already been sent, the next build replaces it |
| `Stopped: ...` and `Not built: ...` | The key was refused, the app could not be reached or kept answering 429 or 5xx. The drafts not yet done stay claimed until their 30 minutes end, then are offered again |

Exit code: `0` if every claimed draft was built or went stale (or none were waiting), `1` if any draft failed, if the run
stopped, or if the app would not take a result, `2` for a missing or unsafe `PUBLISHER_URL` or `PUBLISHER_IMPORT_KEY` or a bad option.

### Music for a video

The sheet flow gives each video the next track in its brand's posting order (`music.py`, `docs/music.md`). A draft is built alone, so
that order does not apply. Instead: if the draft's **music** says `No` (or `off`, `none`, `silent`), the video is silent; if it names a track
of the brand (file name with or without the extension), that track is used; otherwise the track is chosen from the draft key, so
building the same draft again gives the same track. If the music names a track that does not exist, a warning says so and the choice
from the key is used. Adding or removing tracks for a brand can change the choice.

### Where it keeps its files

Everything is under `out-drafts/` (`--out` changes it), in one folder per draft: `posts.csv`, the rendered files, `posts/` and
`.publisher.json`. A draft's folder is emptied and made again each time it is built. The sheet flow's `out/` and its
`.publisher.json` are never read or written, so the two flows cannot corrupt each other. The app holds the real state of every draft;
there is no local list of what was built.

### Limits of this version

1. `--only` asks the app to claim just those keys (`keys` in the claim request). If the app does not know that field it answers 400
   or 422, `pull.py` says so and claims nothing. If it ignores the field, anything it hands out that was not asked for is left unbuilt, is named,
   and stays claimed until its 30 minutes end.
2. `--dry-run` lists drafts in the `queued` state. A draft whose lease ran out (state `building`) is not listed, but a real run does pick it up.
3. Video, carousel and card posts are sent as described earlier in this document. The product shot of a text post is not available in this flow.
4. Nothing here uses the sheet: no **Assets made** write-back, and the review page and posting tabs are not made.

## Move the sheet into the app (migrate_sheet.py)

```
python migrate_sheet.py --posts posts.csv --campaigns campaigns.csv             # dry run: GET requests only
python migrate_sheet.py --posts posts.csv --campaigns campaigns.csv --apply     # writes
python migrate_sheet.py --posts posts.csv --campaigns campaigns.csv --final-check   # read only; Draft rows must be in the app
```

A one-time move of the retired sheet. It needs a **Full** key (a 403 stops the run and says so). It uses the same settings, client,
retry and 429 rules as the rest of this document, and never prints the key. Steps for the owner are in the README.

What it calls, with the owner's key:

| Call | Used for |
|---|---|
| `GET /whoami`, `GET /context` | Which brands exist, the campaigns, the codes in use, the week 1 date |
| `GET /external-posts?brand=` | What is already recorded (for the plan and the count check) |
| `PUT /campaigns` | One campaign per row of the Campaigns tab (upsert by brand and name; an empty cell is left out so the app keeps its value). `--apply` only |
| `PUT /external-posts/<Asset ID>` | One record per row whose Status is not `Draft` (title, format, platforms from **Platform** and **Also post to**, campaign, pillar, planned date, a short note). `--apply` only. Never `/posts` |

- Brands not in the app are skipped and listed. A row with no usable Asset ID (empty, `Text only`), no platform or no Status is skipped and listed.
- The planned date is **Scheduled for**; if that is empty, **Week / day** is turned into a date when the app knows the week 1 start.
- The sheet's words are changed by the table at the top of `migrate_sheet.py`. Stage: `Awareness`, `Consideration`, `Conversion` map to the app's
  stages; `Advocacy` and `Retention` have no stage in the app, so none is sent and the plan lists them (not an error); any other stage word is a
  problem, that campaign is not sent and the exit code is `1`. Type is sent unchanged (at most 60 characters). Status is always sent as `planned`
  (the migration sends no dates); text other than "In the plan" is kept as a line `Sheet status: <text>` at the end of **What to watch**, added once.
- An external post's title is cut to 120 characters with an ellipsis and listed in the plan. A row with no **Platform** uses **Also post to**; with neither, it is skipped and listed.
- Rows with Status `Draft` are pushed with `python publisher_push.py posts.csv --out out --only-status Draft`.
- The count check compares, for each brand, the campaigns, the Scheduled rows and the Draft rows in the sheet with the app. A campaign that has
  finished is not listed by the app's context, so a missing finished campaign is reported for you to check by hand.

## What the words mean

| Word | Meaning |
|---|---|
| `created` | New in the app. It is waiting for approval |
| `updated` | The post was waiting for approval (or was rejected) and now has the new content |
| `unchanged` | Same content as last time (every image and its order, or the video and its cover, included). Nothing was done. Either this tool remembered it, or the app compared it and found no change |
| `reopened for approval` | The post was approved but not yet published. The new content replaced the old, the approval was cleared, any schedule was removed, and the owner has to approve it again |
| `refused` | The app said no. The reason is printed under the post. Nothing was changed there |
| `errored` | The app failed (a 5xx) three times in a row. Run it again later |
| `not sent` | The run stopped early (bad key, rate limit, or the app was not reachable). Run it again: what was sent is remembered |
| `skipped` | This tool did not send it, with the reason: no usable Asset ID, not packaged, no caption, card image missing, or a Yes in a Post tab with a time that cannot be read |

Under a post you may also see `<platform>: skipped, no LinkedIn account for ...` (that one version was not imported, the rest
were) and `warning:` lines from the app, such as a caption that is longer than the platform allows. Warnings do not stop
the import. The step exits with `1` if any post was `refused` or `errored` or the run stopped early, and `0` otherwise.

| If the app says | What to do |
|---|---|
| 401 | The key is wrong or revoked. Make a new one and set `PUBLISHER_IMPORT_KEY`. The run stops |
| 409 | The post cannot change in its state (see below), or a post made in the app has the same code. Not retried. Change it in the app |
| 422 | The app cannot place the post. The lines under it say which field: usually a brand or account name. Run `--check` |
| 413, 415, 422 on a video | That post is refused with the app's message and the file name; the run carries on |
| 429 | Too many failed attempts from this address. The step waits for the time the app gives (up to 60 seconds, twice), then stops |
| Network error, timeout, 5xx | Tried three times, waiting 2 then 4 seconds. If the app cannot be reached the run stops |

## When the sheet changes after you sent a post

Run the step again. The app compares the new content with what it holds.

1. Waiting for approval, or rejected: updated in place.
2. Approved but nothing published: the content is replaced and the post goes back to **Needs approval**. The owner has to
   approve it again.
3. Published (or being published, or failed with an unknown result): refused with a 409. Change it by hand in the app.
4. Same content: unchanged, whatever its state.

A post made in the app's composer is never touched, even if its code is the same as an Asset ID (that is a 409).

## Where it keeps its notes

`out/.publisher.json` holds, for each post key, a hash of what was sent (the text, the platforms and times handled outside the app, the bytes of every image in order, or the video's SHA-256 and the cover's bytes), the outcome, and which platforms were handled outside the app. It also holds the id of any video upload that is in progress, so a stopped run can resume. It never holds the key or any
text from the sheet. A post whose hash matches is not sent again, which keeps `week.py` and `automate.py` quick. If you
delete a post in the app and want it back, run with `--force` or delete the file. Changing `PUBLISHER_URL` starts again.

## What is not sent yet

1. The carousel PDF (LinkedIn). Those posts arrive as reminders with the text and the planned slot, and the
   owner posts them by hand. Carousel slides beyond the tenth are not sent. A video row with no `.mp4` is the same kind of reminder.
2. A choice of account when a brand has two accounts on one platform. Those posts are refused until the app has one.
3. Removing a post from the app when its row leaves the sheet. Do that in the app.
4. The sheet's **Status**, **Tags** and **Music** columns.

If sending fails, rendering is not affected: the failure is reported and the rest of `week.py` or `automate.py` carries on.
`automate.py` tries again on the next pass.
