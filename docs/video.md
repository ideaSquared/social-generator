# Text videos

`render.py` hands every text video draft to `reel.py`. The video is made to stop the scroll and be watched to the end:

| Scene | What is on screen |
|---|---|
| Hook | The `Hook:` line in big type on a brand-coloured label, readable from the very first frame, over the first picture. No logo, no "1 of 3". |
| Each beat | One `Beats:` line. Its words appear one at a time; the newest is in the brand's accent colour. Over its own picture or clip. |
| End card | The `Close:` line and the brand's logo. The only place the logo is shown. |

- **Behind the words**: a clip plays, or a photo pans slowly, or (with neither) the brand's background drifts. A dark
  shade sits behind the words on pictures, so they stay readable.
- **Cuts**: hard cuts, no fades. Every cut lands on a beat of the music (half beats on slow tracks), using the tempo in
  `music/tempo.json`.
- **Length**: from the words: about 1.5 to 3 seconds a scene, 7 to 15 seconds a video. A short one is padded to 6.5 seconds.
- **Music**: levelled to -14 LUFS, the level TikTok, Reels and Shorts play at (see `docs/music.md`).
- **Files**: `video.mp4` (1080x1920, 30 fps), `frames/frame_NN.png` (a still of each scene with all its words showing, for
  the image check, the gallery and alt text) and `cover.png` (the hook's still).

`motion.py` is not needed for these videos: they already move.

## The pictures

Each scene (hook and beats) gets one picture or clip, chosen in this order:

1. **The draft's `Visuals:` list**, one line per scene, hook first:

   ```
   Hook: Most rescue dogs wait 3 months for a home.
   Beats:
   - Shelters are full across the UK
   - Adopting frees a space for another dog
   Close: Find your dog on AdoptDontShop.
   Visuals:
   - file: dogs/bella.jpg
   - stock: crowded dog kennel
   - brand
   Caption: ...
   ```

   | Line | Means |
   |---|---|
   | `file: <name>` | A photo or clip in `media/<Brand>/`, or a folder there (one file from it). |
   | `stock: <words>` | A stock search on Pixabay. A clip if there is one at least 3 seconds long, else a photo. |
   | `brand` | No picture: the brand's moving background. |
   | anything else | A file or folder of that name if there is one, else a stock search. |

2. **The brand's media library**, `media/<Brand>/` (set `MEDIA_DIR` to keep it elsewhere). Photos (`.jpg`, `.jpeg`,
   `.png`, `.webp`), drawings (`.svg`: logos and the like, drawn on the brand's background) and clips (`.mp4`, `.mov`, `.webm`, `.mkv`), in subfolders if you like (`media/AdoptDontShop/dogs/`).
   A scene with no line of its own gets the next file, starting at a place chosen from the draft key: the same draft always
   gets the same files, and two drafts do not start on the same one. Nothing in `media/` is committed: this repo is public.
3. **Nothing**: the brand's moving background.

Good things to put in the library: the walkthrough screen recordings (`walkthrough.py`), product shots
(`product_shots.py`), Muck In clips, photos of real rescue animals (with the rescue's permission), and photos you took.

A problem with a picture never stops the build. It falls back to the library (or the brand background), and a warning
goes with the post to the app, for example `visual 2: stock search "kennel" skipped (set PIXABAY_API_KEY to use stock)`.

## Stock (Pixabay)

1. Make a free account on [pixabay.com](https://pixabay.com) and copy your key from
   [pixabay.com/api/docs](https://pixabay.com/api/docs/).
2. Set it where `pull.py` runs, like the publisher settings:

   ```
   export PIXABAY_API_KEY=...            # Linux and macOS (add it to the server's environment to keep it)
   setx PIXABAY_API_KEY "..."            # Windows: kept for every new window; close this one and open a new one
   ```

   Set it on every computer that builds: the Linux server (`pull.py`) and the Windows PC (`trend_build.py`, or `pull.py`
   run there).

Each computer keeps its own `media/` folder and stock cache. Copy `media/` between them (or point `MEDIA_DIR` at a shared
folder) if a draft must look the same wherever it is built.

Licence: the [Pixabay Content License](https://pixabay.com/service/license-summary/). Free for commercial use, no
credit needed, can be edited. Not allowed: selling it unchanged, implying that a person or brand in it endorses you, or
using it in a misleading way.

Every search and every downloaded file is kept in `media/.stock/`, so building a draft again gives the same pictures
without asking Pixabay again. The manifest records each scene's source (`visuals`: the file, and for stock its Pixabay
page, uploader, search words and licence), so you can always show where a picture came from.

Rules of thumb (also in the drafting task):

- Search for something concrete to see: `muddy wellies in a farmyard`, not `farming`.
- Never use a stock animal as if it were one up for adoption, and never a stock person's face for a claim about them.
- Prefer your own media where you have it: it is more believable than stock.

## AI pictures

Not set up. A `Visuals:` line starting `ai:` is accepted but falls back to the library, with a warning. See the pull
request that added this file for the options.

## The script rules

For what makes a script worth watching (hooks, loops, captions), see `docs/virality.md`.

The claims check warns (it does not fail) when a video is written in a way that will not hold attention:

- `long-hook`: a hook over 10 words.
- `too-many-beats`: more than 5 beats.
- `long-beat`: a beat over 10 words.
- `weak-hook`: a hook that opens like an ad or a greeting (`Welcome`, `Today`, `Introducing`, `Did you know`...).
