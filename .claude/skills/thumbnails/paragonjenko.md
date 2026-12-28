# ParagonJenko thumbnails

The owner's own channel. One look for every video: **the owner's real face, large on the left, and big glowing words on the right**. A video about a game has a character from it above the words. Personal videos and vlogs have none: see "Personal and talking videos".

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

## Personal and talking videos

For a video made with `talking-video`, and the Shorts cut from it. The first covers were frames of the video with words on them. The owner called them "fairly mid": a face in front of a beige wall, all much alike.

1. Take the face from this video's own recording, never from `faces/`. Go through the frames for a real expression (lost, laughing, wincing), not a mouth half open in a word.
2. Cut the owner out of the room and put one bright, plain colour behind. A background remover is on the owner's PC: `B:/AI_models/birefnet`.
3. Long video: three different reasons to click, 1920 x 1080. The first set was then and now, the owner beside a funny animal, and one big number.
4. Shorts: one cover each, 1080 x 1920, about that Short's one story. A chart, an animal or an object can be the star instead of the face.
5. Look at them all on one sheet, and the long ones at 168 x 94 too. Then open each at full size: no cut edge showing, no words over the face or touching the side.

## Rules


- When there is a face, it is the owner's own. Light, colour and background may change; the face itself, the expression and the body may not.
- The words must not cut off the face, and the photo must not hang in the air: `face.py` darkens the floor, and fades out a shoulder that the webcam cut off. That fade only touches the lowest fifth: higher up it made the headphones see-through.
- Keep all letters at one depth. One set further back looked blurred out.
- Titles of old clips say that they are re-uploads.
