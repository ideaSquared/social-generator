---
name: thumbnails
description: Make YouTube thumbnails that earn the click - usually three different ideas for YouTube's A/B test (Test & compare) - from a 3D scene of the game's own models, or real footage. Covers Muck In devlogs, and ParagonJenko's videos, personal and talking ones included. Use whenever someone asks for a thumbnail, a cover for a YouTube video or for a Short cut from a talking video, "something more eye catching", or options to test, says a thumbnail is weak or boring, asks for better lettering or typography on one, or for more clicks, or when a long video such as the weekly devlog is about to be uploaded without good ones.
---

# Thumbnails

Make three, each a **different reason to click**, not one idea in three colours. YouTube can test three at once, and three alike teach nothing.

**Which look?** Wellyboot Games and Muck In: this page. ParagonJenko (the owner's own channel): the same ideas and checks, but section 2 is [paragonjenko.md](paragonjenko.md). Another brand has no look yet: show a draft early.

## 1. Find the idea

Read the title and find the one moment of the video people would tell a friend about. Then pick three of these. If something really changed in the video, the first is the split:

| Idea | Example, for "I accidentally deleted the countryside" |
|---|---|
| **This to that**: one place, split, before and after | The lush farm, then the same cow on the last square of grass: 1 TINY CHANGE |
| One big face reacting to it | A shocked farmer, ground crumbling behind: OOPS |
| The thing itself, no face | A delete button with the cursor on it: ARE YOU SURE? |
| A small story with several people | Two shocked farmers, one very calm: WHO DID THIS? |

- **The split must differ at a glance**, by colour as well as shape. The first try for 0.6 was two nearly equal screenshots, and looked like one dull picture.
- **Show the game.** A reaction face in at most one or two of the three: see "What is known".
- **Do not repeat the title.** They are read together: the picture asks and the title answers, or the other way round.
- **Three words or fewer**, four at most.
- **It must be true.** YouTube picks the winner by share of watch time, not clicks, so one that promises something else loses. Also `docs/marketing-rules.md`.
  A line the owner says in the video is a safe source: "1 TINY CHANGE" is. Exaggerating for the joke and drawn additions are fine if nobody would take them for the game; tell the user what was added.

## 2. Make it

### Models

**Use what is already on this PC.** Look in this order, and stop at the first that has it:

1. The game's own project: for Muck In, `<game repo>/Assets/MuckIn` (read only).
2. The owner's model library, `B:/models`, one folder per game, listed in its `README.md` (`THUMBNAIL_MODELS` changes the folder). Look at one with `blender -b -P sheet.py -- OUT.png "<pattern below the library>"`. It is big: search one folder at a time, and keep the list.
3. What an earlier video already made: the `blender-scenes` skill, and the video folders in `out/`.

A video about a game shows that game's own models, never a look-alike made from scratch. Plain things that are not from the game, such as an arrow, a button or a block of ground, may be made in the scene.
If nothing local fits, say what is missing and ask the owner before downloading, buying or modelling anything, or choose an idea that does not need it.
Models, textures and renders stay on this PC: never in Git, never online by themselves.

### The scene

**For Muck In, build one lit 3D scene.** The owner chose this over cut-out farmers with a white edge on flat screenshots, which look like stickers: the light does not match and nothing stands anywhere.

Copy `muckin_example.py` into the video's folder as `thumbs3d.py`, change the scenes, and run it once per picture (about 20 seconds for a draft, 40 for `final`, 1920 x 1080):

```
"C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --factory-startup -P thumbs3d.py -- oops thumbs/oops.png [final]
python .claude/skills/thumbnails/split.py thumbs/split thumbs/tiny-change.png         # joins split-before.png, split-after.png and split-words.png
python .claude/skills/thumbnails/preview.py thumbs/out thumbs/tiny-change.png thumbs/oops.png thumbs/delete.png
```

`muckin.py` has the parts: `bring` (any model of the game), `farmer` (posed by `pose-characters`), `block` and `void` (land that stops), `plant`, `trees`, `letters`, `card`, `shape`, `sky`, `daylight`, `shoot`.
It needs the game repo on the owner's PC, which is read only. `kit.py` has what both looks share: materials, lights, 3D titles, rendering. **Game files and renders are never committed: this repo is public.**
Stills go through the render queue as well, several in one job (Alex, 28 Dec 2026). Drafts first, and `final` only when the owner has seen them.

**Real footage** (`thumbs.py`, flat, 1280 x 720) is for when the picture has to be the real bug: copy it, change `THUMBS`, and put frames in `thumbs/frames/`.
`ffmpeg -ss <seconds> -i <film> -frames:v 1 thumbs/frames/<name>.png`, from the full takes, not the finished video (it has captions on it). `ground.py` joins two frames so that one crumbles into the other.

### Lettering

`letters()` sets a word in the game's own font, Fredoka, letter by letter: gold, standing in mud ("Games with mud on their boots"), with a near-black back.

- **The word acts out what it says.** The S of OOPS goes over the edge, FLOATS drifts upwards. Give each letter its tilt, lift and size in `act`; a few degrees is plenty.
- **Size carries the stress**, not another colour: WHO DID small, THIS? big.
- **Mud on the lowest sixth only.** At a third it looked lovely big and could not be read on a phone.
- **Gold, unless what is behind it is gold too.** Then `front=CREAM`, as over the yellow tractor.
- **Leave a real gap between words.** Tilted letters close it up.
- **A back that stays dark.** With shine on it the outline turned grey, and the word went soft.
- Text on a button or panel is upright and clean, in the way real ones are.

What makes it read:

- One subject filling about half the picture, its face near a third. Take out anything that is not helping: four farmers were a crowd, three were a story.
- Letters on the plainest part of the scene, clear of the hero, the house and the edge. In a split, in the emptier half.
- The subject's colours must differ from what is behind. A white cow needs the dark `void`, not the pale one. Keep the brightness up: Blender's film look (AgX) washes cartoon colours out, so `shoot` does not use it.
- Keep words, faces and hands out of the bottom right: YouTube puts the length there.
- The background still has to explain the joke. Missing ground alone looked like snow; the green crumbling into it made it clear.

## 3. Check

1. `farmer` prints `POSE fine` or what is wrong. `preview.py` and `thumbs.py` print `TOO BIG` over 2 MB, and `thumbs.py` prints `GAP` if the background misses an edge.
2. Open `preview.png`. Compare it with the thumbnail it replaces, at the same small size: prettier when big is not enough. In the smallest size, can you still tell who, what and how they feel? Most people see it on a phone.
3. Open each at full size: cut-off letters, hands cut by the edge, arms that look odd. Zoom in on every face: with two farmers in one scene, a face edit once landed on the wrong head.

## 4. Hand over

Show all three, say what each one tests, which you would pick and why. For the user in YouTube Studio: Thumbnail, then A/B testing, and add all three. It is not for Shorts, private videos or made for kids.
It starts when the video is public, can take about two weeks, and a small channel may get no clear winner. When there is one, add it below.

If the video has already been packaged, replace `_cover.png` (your pick) and the `_thumb-*.png` files in both its `out/archive/sent/.../posts/` folder and its `out/2-manual/` folder, and correct the thumbnail line in both text files.

## What is known

- [vidIQ, July 2026](https://vidiq.com/research/youtube-thumbnail-study/), 500 breakout videos: 69% had a human face, and most had three words or fewer.
- [1of10, on 300,000 viral videos](https://www.searchenginejournal.com/do-faces-help-youtube-thumbnails-heres-what-the-data-says/563944/): faces made little difference overall, and several faces did better than one.
- The most-viewed devlogs on YouTube, looked at on 26 December 2026 (searches for farming, indie and "broke my game" devlogs): the game itself is the star, in action. "This to that" splits came up most (day 0 and day 647, 1.6M views; 5 years of gamedev, 2M; 300 days, 1.5M), often with a number. Reaction faces were rare.
- All of these look only at videos that did well, and the studies are not about cartoon faces. Our own tests count for more.

### Our tests

| Video | Tested | Winner |
|---|---|---|
| Muck In devlog 0.5 | IT FLOATS?! (face), YOU HAD ONE JOB (no face), WHO BUILT THIS? (group) | not known yet |
| Rob Run, long video (ParagonJenko) | PERFECTLY FINE (gag), HAVEN'T MOVED (characters), MONEY WELL SPENT (footage) | not known yet |
| Muck In devlog 0.6 | 1 TINY CHANGE (split), OOPS (face), DELETE (no face) were recommended: check in Studio which three are running | not known yet |
