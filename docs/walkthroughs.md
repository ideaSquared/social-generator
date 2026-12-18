# Walkthrough videos

`walkthrough.py` makes a "screen recording" without anyone recording a screen. A script taps, types, scrolls and swipes through a demo copy of the product in headless Chrome. The recording is placed in a phone frame on the brand background, with a title card, a caption for each part, a progress bar, an end card and the brand's music.

No AI and nothing invented: the screen is the real product doing what the steps say. The only added text is the `title`, `caption`, `end` and `footnote` lines from the config and the brand lock-up.

## Usage

```
python walkthrough.py walkthroughs/adoptdontshop.json --out out/library/walkthroughs
python walkthrough.py walkthroughs/adoptdontshop.json --out out/library/walkthroughs --only ads-find-a-pet
python walkthrough.py walkthroughs/adoptdontshop.json --out out/library/walkthroughs --debug
python walkthrough.py walkthroughs/creatrgrid.json --check
```

`--check` plays every step and makes no video. It prints one line per walkthrough with the length the video would be, or the step that failed. Use it after the product changes, to find out which walkthroughs still work before spending minutes on rendering.

Output in `--out`:

- `<name>.mp4`: 1080x1920, 30 fps, for Reels, TikTok and Shorts
- `<name>_cover.png`: the title card, to use as the cover image
- `debug/` (with `--debug`): a screenshot after every step, and `<name>_failed.png` when a step fails

The exit code is 1 if any walkthrough failed (the failing step is named), 2 for config errors. Other walkthroughs still complete.

Requirements: Python 3, Pillow, Chrome (set `CHROME` if it is not on your path) and ffmpeg, the same as `render.py`.

## What ships

`walkthroughs/adoptdontshop.json`, seven AdoptDontShop teasers:

| Name | Shows | Signed in as |
|---|---|---|
| `ads-find-a-pet` | Swiping through animals, opening one, saving it | An adopter |
| `ads-apply` | Searching, opening a profile, starting an application, messaging the rescue, the applications list | An adopter |
| `ads-match-quiz` | The home and lifestyle questions behind Top Picks | An adopter |
| `ads-search` | Browsing every animal, then searching by name | An adopter |
| `ads-for-rescues` | The rescue dashboard, the pet list, the shared inbox | Rescue staff |
| `ads-rescue-applications` | The applications queue and its filters | Rescue staff |
| `ads-rescue-team` | Staff, then analytics | Rescue staff |

`walkthroughs/creatrgrid.json`, seven CreatrGrid walkthroughs:

| Name | Shows | Signed in as |
|---|---|---|
| `cg-one-link` | The home page, then a live creator page | Nobody |
| `cg-creator-page` | A creator page and its platform filters | Nobody |
| `cg-design` | Profile details and switching themes with the live preview | The demo creator |
| `cg-connections` | The setup checklist, then the connected accounts | The demo creator |
| `cg-curate` | Pinning and hiding posts | The demo creator |
| `cg-address` | The site link and a custom domain | The demo creator |
| `cg-plans` | The plans page | The demo creator |

AdoptDontShop is not out yet, so its videos are teasers: they end on a "Coming soon" line and make no claim that the product is live. CreatrGrid is live, so its videos end on a call to start. Each video carries a footnote saying what on screen is demo data. A test checks all of that for every shipped walkthrough.

## Config format

A JSON list of walkthroughs (or `{"walkthroughs": [...]}`).

| Key | Required | Meaning |
|---|---|---|
| `name` | yes | File name for the output. Letters, digits, `-` and `_` |
| `brand` | yes | `AdoptDontShop`, `ideaSquared`, `CreatrGrid` or `Wellyboot Games` |
| `base_url` | yes | Where the demo product is running, for example `http://localhost:3000` |
| `title` | yes | The title card |
| `steps` | yes | What is recorded. See below |
| `setup` | no | Steps played before recording starts: signing in, closing pop-ups, tidying up after the last run |
| `device` | no | `phone` (default, 390x844) or `desktop` (1280x800) |
| `end` | no | The end card line. Leave out for no end card |
| `footnote` | no | A small line under the device for the whole video, for example "Demo animals shown." |
| `music` | no | `false` for a silent video. Default `true`: the brand's next track, as in `docs/music.md` |
| `serve` | no | Paths answered from a local folder. See "Demo photos" |

Text is limited to 90 characters. Unknown keys are refused, so a typo is reported and not ignored.

### Steps

Each step is an object with exactly one of these:

| Step | Does |
|---|---|
| `{"goto": "/login"}` | Loads a page. The loading time is cut from the video |
| `{"wait_for": "text=Search", "timeout": 15000}` | Waits until the element is on the page. All but a moment of the wait is cut from the video |
| `{"wait": 800}` | Holds for that many milliseconds. This time stays in the video |
| `{"tap": "text=Apply to Adopt"}` | Moves the touch dot to the element and taps it, scrolling it into view first. Add `"optional": true` to skip it when the element is not there |
| `{"type": "input[type=email]", "text": "sam@example.com"}` | Taps the field and types |
| `{"scroll": 600}` | Scrolls the page down that many pixels (negative for up). Add `"in": "<element>"` to scroll inside one |
| `{"swipe": "right", "on": "<element>"}` | Drags across the element: `left`, `right`, `up` or `down`. `"distance"` in pixels is optional |
| `{"caption": "Swipe right on the ones you like"}` | Changes the caption above the device from this moment. `steps` only |
| `{"js": "localStorage.clear()"}` | Runs JavaScript in the page. `setup` only, so the video shows only real taps and typing |

An element is `text=...` (the smallest visible element with that text) or a CSS selector. When the same text is on the page twice, name the kind of element: `button:text=TikTok` only looks at buttons, `label:text=House` only at labels.

Tips that came from building the shipped walkthroughs:

- Put `wait_for` after anything that loads, and a short `wait` where the viewer needs time to read.
- Move around by tapping the product's own links. A `goto` reloads the whole app, which is slow.
- A walkthrough changes the demo data (it saves a favourite, records swipes). Undo what you can in `setup` so it can be run again.

## Running the AdoptDontShop demo

The walkthroughs record a copy of the product running on your own machine with seed data. Nothing real is shown.

1. Start the AdoptDontShop stack and seed it, as its own `docs/GETTING-STARTED.md` describes (`pnpm docker:dev:detach`, then `pnpm db:seed`). Set `VITE_E2E=true` for the web apps: that hides the developer sign-in panel, which must not appear in a video.
2. Add the demo animals and their photos:

   ```
   python demo_data.py walkthroughs/adoptdontshop-demo.json
   ```

3. Record:

   ```
   python walkthrough.py walkthroughs/adoptdontshop.json --out out/library/walkthroughs
   ```

`demo_data.py` works through the app's API as the seeded rescue staff and only runs against `localhost`. It is safe to run again.

Two things to know before recording again:

- **Swipes are remembered.** `ads-find-a-pet` swipes two animals each run and the app does not show an animal twice, so after a few runs there is nothing left to swipe. Clear them with `pnpm docker:shell:db`, then `DELETE FROM matching.swipe_actions;`.
- **The swipe cards need an app fix.** When this was written, a swipe card whose photo had already loaded showed "Loading..." for good once it reached the top of the stack (the `ProgressiveImage` component in `lib.components` marks a loaded image as not loaded). The shipped videos were recorded with that fixed locally. Until the fix is in the app, `ads-find-a-pet` stops at its first swipe with a clear error.

## Running the CreatrGrid demo

1. In the CreatrGrid repository, follow its first-time setup (`pnpm install`, copy the two example env files, `pnpm db:migrate:local`, `pnpm db:seed:local`).
2. The seeded demo creator cannot sign in: the seed gives them a placeholder password. Give them the seeded admin's local password, in the local database only:

   ```
   cd services/api
   pnpm exec wrangler d1 execute DB --local --command "UPDATE users SET password_hash=(SELECT password_hash FROM users WHERE id='user_admin') WHERE id='user_alex'"
   ```

3. `pnpm dev`, then check or record `walkthroughs/creatrgrid.json`.

CreatrGrid and AdoptDontShop use the same local ports (3000 to 3002), so run one demo at a time.

The CreatrGrid walkthroughs change nothing that lasts: the theme and the custom domain are never saved, and `cg-curate` unpins its post again at the start of the next run.

## Demo photos

The seeded animals have no photos, and the local stack has nothing that serves uploaded files. So the demo photos are never uploaded. `demo_data.py` downloads each one into `walkthroughs/photos/` (not committed) and gives the animal a photo path under `/uploads/demo/`. The config's `serve` then tells the recorder to answer those paths from that folder:

```
"serve": {"/uploads/demo/": "photos"}
```

The folder is relative to the config file. Only plain file names inside it are served.

The photos in `walkthroughs/adoptdontshop-demo.json` are stock photos from Unsplash, used under the Unsplash licence (free for commercial use, no attribution needed). They are stand-ins: the animals are not real rescue animals, which is why every video says "Demo animals shown." Swap any `photo` link for your own picture if you would rather not use stock.

## How it works

1. `setup` is played without recording. Then Chrome's screencast is started and `steps` are played. A frame is saved each time the screen changes, at twice the phone's size so it stays sharp.
2. Time spent waiting for the product (`goto`, `wait_for`) is cut out of the timeline, so a slow demo machine does not make a slow video.
3. ffmpeg holds each frame for as long as it was on screen, masks it to the phone's rounded corners and lays it over one background per caption, between the title and end cards.

The video is refused if the recording is blank, which is what a demo product that is not running looks like.
