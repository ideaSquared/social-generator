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

Options: `--only ISQ-C01,CG-X03` sends just those posts. `--brand ideaSquared` sends just that brand. `--force` sends
every post again, even if it is the same as last time.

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
| `skipped` | This tool did not send it, with the reason: no usable Asset ID, not packaged, no caption, card image missing |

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

`out/.publisher.json` holds, for each post key, a hash of what was sent (the text, the bytes of every image in order, or the video's SHA-256 and the cover's bytes) and the outcome. It also holds the id of any video upload that is in progress, so a stopped run can resume. It never holds the key or any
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
