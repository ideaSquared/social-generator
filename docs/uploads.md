# From a finished batch to uploaded

Everything you need is in `out/`, and `Studio.cmd` shows all of it on one page (`docs/studio.md`). Or open `out/index.html` to see what is left to upload by hand.

| Where | What it is | What you do |
|---|---|---|
| `out/1-review/<batch>/` | New videos waiting for your yes or no | Open its `index.html` and say yes or no. Once approved, Claude moves it on |
| `out/2-manual/<Platform>/<Brand>/<ID>_<Platform>/` | Videos to upload yourself, each with its words | Upload it, then drag its folder into `out/3-uploaded/` |
| `out/3-uploaded/` | Already up, by you or by the app | Nothing |
| `out/4-voiceover-needed/<video>/` | Videos waiting for your voice, each with its script | Record it, save the recording in the same folder, and tell Claude |
| `out/index.html` | The same list as a page, with a copy button for every field | Work from this |
| `out/Refresh.cmd` | Updates the folders and the page | Double-click it after moving folders |
| `out/library/` | Product screenshots and walkthrough clips to use in videos | Nothing |
| `out/archive/` | Finished batches. `sent/` holds the ones sent to the app, which `uploads.py` reads, and the videos you filed away in Studio (`docs/studio.md`) | Nothing, and do not rename things in `sent/` |

## What goes where

`python uploads.py` (the same as `Refresh.cmd`) looks at every video `package.py` made in `out/archive/sent/<batch>/posts/`,
`out-drafts/` and `out-trends/`, and asks social-publisher what has happened to it. It needs `PUBLISHER_URL` and
`PUBLISHER_IMPORT_KEY` (`docs/publisher.md`), and only reads.

- Posted by the app: `3-uploaded`.
- On TikTok or X, which the app never posts (`BY_HAND` in `uploads.py`): `2-manual` straight away, even before you
  approve the post in the app. If you scheduled it on the platform itself and the app knows, it is in neither folder.
- Anywhere else, in the app but not posted yet (scheduled, or waiting for approval): in neither folder, as the app will post
  it. The page still says so on the video's other cards.
- The app says it is ready for you to post, or does not have it: `2-manual`.

The page says `Wait until` the day the app has for the video. A `By:` or `From:` line (below) wins over it.

A folder you drag into `3-uploaded` stays there, wherever in it you drop it. If the app cannot be reached, the last answer it
gave is used, with a warning.

Only videos are listed: carousels, cards and text posts go through the app.

## The files in an upload folder

`<ID>_<Platform>.mp4`, `_cover.png` and one text file, `<ID>_<Platform>.txt`, with a heading for each box to fill in:

```
=== CHECK FIRST ===
=== TITLE ===
=== DESCRIPTION ===
=== TAGS ===
=== CATEGORY ===
=== ALT TEXT ===
```

Only the headings with something under them are there. `TITLE`, `TAGS` and `CATEGORY` are for YouTube, and the other platforms
have `CAPTION` in place of `DESCRIPTION`. Copy what is under a heading, not the heading. Your edits to the file in `2-manual` are
kept; leave the headings as they are, as the page reads them. Folders from before this was one file are merged by the next
refresh. The videos are hard links to the ones in `archive/sent`, so they take no extra space.

`CHECK FIRST` is the sheet's "Check before posting". Two optional lines in it set the dates on the page, and the order:

```
By: 2026-12-24
From: 2026-12-01
```
