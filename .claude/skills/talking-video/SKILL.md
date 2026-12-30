---
name: talking-video
description: Edit a long, wide video of Alex talking to the camera - pick the takes, cut the pauses, clean the sound, subtitles, cards, photos and clips over the talking, quiet music - and make later small changes without rendering it all again. Use for a look-back, vlog, update, explainer or story filmed on a phone, "I've recorded me talking", notes on a cut with times in them ("02:29, split that subtitle"), or when a small edit to a long video takes too long to render. To find topics and write the script use talking-scripts. Not for gaming sessions (gaming-long) or the weekly devlog (muck-in-devlog).
---

# Videos of Alex talking to the camera

A finished example is on this PC only: the newest folder in `out/` that has a `work/compose.py`. Copy its scripts and change `flow.json`, `shotlist.py`, `subtitles.txt` and `gfx/page.html`.
A personal video is never committed and never goes to the publisher.

## Facts and sources: always

Every video, not only explainers. A script is not ready to film, and a video is not ready to hand over, until this is done.

- **Before filming**, list every claim that could be wrong: numbers, dates, names, "most", "always", "never", and how a thing works. Alex's own story and opinions are not claims to check.
- **Open the source and read it.** A search result or another AI's summary is not a check. Take the original first: the study, the official body, the company's own help page. Try to prove the claim wrong.
- Write down the claim, whether it holds, the link and the date checked, under the script. Change or cut what does not hold up. If nothing can confirm it, it does not go in.
- **Score every claim out of 5**, by these rules and not by feel. The script's score is its lowest claim. It is for Alex, not for the screen or the post.
  - 5: the original or official source says it, and a second source that does not depend on the first agrees.
  - 4: the original or official source says it.
  - 3: a good second-hand source, an estimate, or a study that is small, old or only about one app. The words must say so ("one test", "about").
  - 2: sources disagree, or no page was opened. Fix it before filming.
  - 1: nothing backs it up, or a source says otherwise. Cut it.
  - The score says how good the evidence is, not how likely the claim is to be true. Never turn it into a percentage.
- Making it simple must not make it wrong: "often", not "always", if that is what the source says.
- **On screen**: while a sourced fact is being said, a small line shows where it is from, as name and year ("Source: Ofcom, 2026"). It stays for 2 seconds or more, readable on a phone, clear of the subtitles and of the app's own buttons.
  A claim about something in the news gets a card of its own: one real example, what happened there, and the source.
- **In the description**: `post.txt` ends with `Sources:` and one line for each, `what was said: link`, for every platform. Leave out none that was on screen. If a platform's limit is too short, keep the names and years there and put the links in the first comment.
- **On the day it is posted**, check again anything that changes: laws, prices, app settings, "latest".
- A video with no such claims needs no sources. Say so when handing over.

## Before Alex packs up: check the takes

Alex films in one room and the PC is in another. The set is gone soon after, so the check comes first, before any editing. Alex says "it's in" once the clips are in the `filmed` folder.

1. **All of it is there**: open every file and compare the count with what Alex says.
2. **The words**: take out the sound of each clip (`ffmpeg -vn`), run `../voiceover/hear.py` on them through the render queue, then

       python -X utf8 .claude/skills/talking-video/takes.py <script.txt> <clip.wav.heard.json> ...

   It lists every take of each line of the script, and the lines with no good one. Read those lines yourself: said in other words is fine, missing is not. A `GAP` is a `[YOUR TAKE]`: look for the answer in the words.
3. **The picture**: a frame every 15 seconds of each clip on one sheet, and look: head cut off, out of focus, light changed, cat in the way.
4. **The sound**: level, wind, a hum, somebody shouting over a line.
5. **Off the script**: check any new fact now, while it can still be said again.
6. **Answer in one message**: "All good, pack up", or the lines to say again, word for word, and why. No cut and no graphics yet.

To do it from the laptop: Alex types `/remote-control` in this chat on the PC, then opens the same chat at claude.ai/code on the laptop. The files and tools stay on the PC, which has to stay awake with VS Code open.

## Order of work

1. **Hear it**: `../voiceover/hear.py`, two models. Where they differ, work it out from the sense ("properly lost", not "probably lost") and tell Alex which lines you chose.
2. **Cut**: `takes.py` (above) finds every take of each line. The last complete take wins. Look for lines said twice with other words, and for looking down or a breath before going on: both go. Show a rough cut before any graphics.
   Then run `repeats.py <flow.json> <folder of the sound>` through the render queue, before anybody sees it and after every new cut. It finds a start said twice across a pause, which `hear.py` writes down once.
   Fix it with another take if there is a whole one, and only then by cutting out the first try.
3. **Facts**: check what was really said, not only the script, as above. A wrong one stays in the voice: the subtitle crosses it out and shows the right one.
4. **Framing**: wide. Alex does not want to be close up, and does not mind the room behind. Two sizes, changed at a cut, hide the cuts.
5. **Cards and clips** (`shotlist.py`): each starts on the word that it is about. Real footage beats a photo, a photo beats a drawn card.
6. **Sound**: cut the microphone like the picture, take out rumble, set the level. Nothing else. Music about 20 dB under the voice, and none under anything painful.
7. **Covers**: load the `thumbnails` skill before making any, and follow "Personal and talking videos" in its `paragonjenko.md`. Three for the long video, one for each Short cut from it. A frame of the video with words on it is not a cover.
8. **Check** (below), then hand over with times and ask for notes with times.

## Settled choices

- **Subtitles**: at the bottom, no full stops, and short: one line at a time, about 26 letters and 42 at most, on screen for half a second or more. A new one starts where the picture cuts.
  `subs.py` breaks a written line where a phrase ends. Read them all: a break inside a name or after "a", "my" or "kind" is wrong. Set those by hand with ` / ` in `subtitles.txt`.
- **Full pictures**: one straight after another holds or dissolves. The room must not flash up between them for a few frames.
- **Tall phone clips** go in tilted white frames on navy, two or three side by side, moving (`tiles.py`). Each comes in on its word. Never stretch one, or slow it down: pick one that is long enough, or let it hold its last picture.
- **Many clips for one short line**: a wall of six playing at once (`wall.py`), not six quick cuts. It can stop and go grey on "and then I stopped".
- **HDR phone clips** (`color_transfer` is `arib-std-b67`) need the same colour table as the main recording, or they look washed out.
- **Look through the whole of a clip** before using it: what happens in it may not be what its name says.

## The basement set: how it looks

For talking videos filmed against the pale basement wall. Alex saw this next to the plain version and liked it. It is `grade()`, `dark()` and `PUSH` in the newest `compose.py`, and `look2.cube`; `make-look2.py` next to it makes the table from `look.cube`.

- **Colour**: wall less yellow (red x0.975, blue x1.045), a gentle S curve for contrast, brightness above 0.8 pulled in by 30% for the lamp, then 10% more colour. It goes in the colour table.
- **Darker edges**: down by up to about a third towards the corners, centred on Alex, and it moves with Alex when a card is up. The bottom left corner, where the black beanbag is, goes a little darker still. Cards and subtitles go on afterwards, so they stay bright.
- **Slow push-ins**: 5% closer over one important line, from one cut to another, about five in six minutes. The face stays where it is. Everything else stays wide.
- **Cards on the left**, on the empty wall. Alex moves to the right for them.
- **Leave the shelf as it is**: Alex does not want what is on it blurred.
- **Never** a fake background blur (it goes wrong round hair, glasses and hands), smoothed skin or a changed face.
- Light changes from day to day, so look at stills before and after first. The numbers are a start, not a rule.
- **When filming**: about a metre further from the wall, the shelf lamp turned down (it is pure white, and nothing can bring that back), and the beanbag out of the picture.

## Taking words out of the voice

If Alex wants a word gone, change the voice too, so that it matches the subtitle. Never make a new word in Alex's voice.

- Under a photo or a clip nobody sees a jump: cut the word out of the sound only, move the rest of the sentence up, and put the same length of quiet room in the next pause. Nothing after it moves, so nothing else needs rendering.
- Under Alex's face, cut the picture as well.
- Find the edges by loudness in steps of 10 ms. If two words run together, look for where the sound goes above 5 kHz. Then run `hear.py` on those few seconds, and check that the sound is the same everywhere else.

## People and places

- Ask before a friend's face, or footage made for somebody else, goes in. Blur strangers and number plates.
- Say so if a picture shows where Alex lives or works, such as a skyline. Alex decides.
- Export with `-map_metadata -1`: phone files hold the place they were filmed.
- A private video is not worked round. Ask for the file.

## Small edits: render only what changed

    python .claude/skills/talking-video/chunks.py <work>/compose.py <work>/final.wav <out.mp4> --name "<video>" --dry-run

Leave out `--dry-run` to render. It goes through the render queue by itself.

- The video is made of chunks of 4 to 14 seconds. Each is named after a hash of what is in it: clips, crop, cards, subtitles. A chunk that is there already is used again, also from an earlier version, so undoing an edit costs nothing.
- Look at `--dry-run` first. If one changed word would render most of the video, something is in the hash that should not be.
- Cards and subtitles work the same way (`cardkeys.py`): only new ones are photographed.
- **Sound only** (music, level, a word cut out) renders nothing. It is joined again in seconds.
- **Show stills first** (`compose.py stills <seconds>...`): they are free, and most notes can be settled on them. Collect the notes, then render once.
- It is safe to stop, or to change a file while it renders: only whole, unchanged chunks are kept, and the next run carries on. The old video is replaced only when the new one has passed its checks.
- Earlier chunks stay in `<work>/chunks/`, about 2 MB for a second of video. `--tidy` deletes the ones that this version does not use: ask first, because undoing an edit then costs a render.
- **New video**: `key()` in `compose.py` must cover everything that changes the picture, or an old chunk is used where a new one was needed. Test it: change one of each (a word, a card, a clip, a crop, a cut)
  and look at `--dry-run`. For cards and subtitles, hash what is in the picture files, not what they are called: a small change to the page's style renames them all, and then every chunk
  is rendered again for pictures that look the same. Then compare one full render with the joined chunks.
- **Tie everything to the time in the recording**, not in the finished video: which words are said when (`words.json`), which size each shot has (`sizes.json`), when a card starts (`at()`).
  Otherwise one early cut moves or flips something in every later chunk: 12 frames cut out near the start wanted 59 of 64 chunks, and 2 after this.

## Check before handing over

Every sourced fact has its line on screen and its link in `post.txt`. The covers were made with the `thumbnails` skill, and looked at small. Length and number of frames; no black or frozen stretches; no place in the file's tags; a frame every 5 seconds, looked at; `hear.py` on the final sound against the subtitles; loudness and peak.
Say what you could not check: you have not heard it, or watched it play.
