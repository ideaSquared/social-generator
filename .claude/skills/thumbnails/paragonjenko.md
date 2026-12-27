# ParagonJenko thumbnails

The owner's own channel. One look for every video: **the owner's real face, large on the left, and big glowing words on the right**. A video about a game has a character from it above the words. Personal videos and vlogs have none, and no finished example yet, so show a draft early.

What is private is in `media/ParagonJenko/thumbnails/`, which Git ignores, on the owner's PC only: `faces/` (cut-outs from the owner's own videos), `fonts/`, `looks.json` (font and colours per kind of video), `avatar.jpg`, and a folder per game with its own guide and examples. **Read that game's `README.md` first.** Never copy any of it into a tracked file, a commit or a pull request.

## Steps

1. Read the title, look at the current thumbnail, and write the idea in a sentence.
2. For a game, find the models locally: see "Models" in [SKILL.md](SKILL.md).
3. Write one scene script, in the video's folder. `brand.py` has the words, camera and light: `face_words`, then `shoot_face`, which writes `NAME.png` and `NAME-words.png`.
4. Put the photo in: `python face.py NAME.png FACE.png NAME-f.png SIZE X`, then `python badge.py avatar.jpg NAME-f.png NAME.jpg`.
5. Look at it at 320 x 180, fix, show the owner, and only then render `final`.
6. Finals go in one folder, named after the video: finals spread over working folders could not be found.

## Gaming videos

For a video made with `gaming-long`. No face, unless the owner has a recent photo: the ones in `faces/` are years old. The words look like the video's subtitles.

1. Three pictures, each a different reason to click. For the first one that was a gag from the video, some of the game's own characters looking at you, and the owner's real footage.
   Take footage from the recording, not from the finished video, which has subtitles: `ffmpeg -ss <second> -i <recording> -frames:v 1 thumbs/src/<name>.png`. Pictures go in `thumbs/src/` in the video's folder.
2. Write `thumbs/thumbs.json` (see the top of `words.py`), then `python words.py thumbs/thumbs.json`. It adds the badge and says when words are cut off or are where YouTube puts the length.
3. `python preview.py thumbs/out thumbs/<a>.png thumbs/<b>.png thumbs/<c>.png`, and look at the smallest size.

- Two to three words that are said in the video, and that the picture contradicts: PERFECTLY FINE on an exploding car.
- Show faces. Somebody crawling, seen from behind, was thrown out: their backside was the middle of the picture. So was one with blood on it.
- Crop out names, the map and the chat. Upscaling to twice the size still looks good.
- Three people close up, not ten far away.

## Rules


- When there is a face, it is the owner's own. Light, colour and background may change; the face itself, the expression and the body may not.
- The words must not cut off the face, and the photo must not hang in the air: `face.py` darkens the floor, and fades out a shoulder that the webcam cut off. That fade only touches the lowest fifth: higher up it made the headphones see-through.
- Keep all letters at one depth. One set further back looked blurred out.
- Titles of old clips say that they are re-uploads.
