---
name: gaming-short
description: Turn a gaming session recording (OBS, with the mic and Discord on their own tracks) into a vertical Short for ParagonJenko - live moments, the owner's narration, one subtitle colour per person, swearing bleeped. Use when asked for a gaming short, a clip or a rant video from a session, "I recorded a session of <game>", or to change one made this way. For a wide YouTube video use gaming-long. Not for Muck In (muck-in-devlog, voiceover).
---

# Gaming Shorts

The tools are in this folder. Run them from the repo root with `.venv/Scripts/python.exe -X utf8`. The same tools make long videos: see `gaming-long`.
Do not write a new edit script for a video: write an `edit.json`. If the tools cannot do something, change the tools.

## Settled: do not ask again

- Subtitles: capitals in the person's colour, black edge, tilted, loud words bigger. No full stops ("..." may stay).
- Everybody keeps their colour in every video. Swearing is bleeped and starred.
- 60 fps, the voices at -14 LUFS and clear above everything else, never slowed down. ParagonJenko end card with a question. No 3D scenes from the game's models unless asked: they take hours. Then only where one shows what the footage cannot, never as decoration.
- The owner's voice is never generated, and an ad-lib beats the script.

## What the owner does

Play, with OBS recording the mic, Discord and the game on separate tracks named so. To mark something good, just after it happened:
the OBS hotkey "Add chapter marker" (Settings > Hotkeys; it needs Output > Recording Format "Hybrid MP4"), or say "clip that". Neither is heard in the video.
At the end, "start rant", what they think of the game, "end rant": that is the narration. Discord is one mixed track; people are told apart by voice.

## Set up, once

The `.venv` of the `voiceover` skill, and `uv pip install --python .venv sherpa-onnx scikit-learn pillow`. The people folder (`B:/Raw Videos/people`) needs
`voice-model.onnx`, a speaker embedding model from the sherpa-onnx releases, kept in `B:/AI_models/speaker` (`docs/models.md`). Building needs an Nvidia card.

## Steps

1. **Prepare**, once per recording, about 5 minutes for 2 hours:
   `python G:/ideasquared/tools/render-queue/render.py -n "<game>, reading the recording" -m 5 .venv/Scripts/python.exe -X utf8 .claude/skills/gaming-short/prepare.py <recording> <work folder>`
   The recording is the newest one in `B:/Raw Videos`, unless the owner says otherwise. The work folder goes beside the recordings, in `<game>/<date>-work`, not in the repo.
   If somebody new talks: `people.py new <work>`, and ask the owner to name the clips.
2. **The point.** What the video argues, in one sentence. The rant usually says it. If nothing does, ask.
3. **Choose by what is said.** Read all of `lines.txt` (about 20,000 tokens for 1h45, once per video). Pick about 15 moments: lines that prove the point, contradict it, or are
   funny to somebody who was not there. Look before every `>>> MARKED` first. Loudness says nothing about funny: that was tried, and it found none of the moments that were used.
   Read `out/archive/sent/results.csv` for what worked before.
4. **The owner picks.** Write them to `picks.txt` ("2470-2479 why", with a few seconds either side), then `footage.py clips <recording> picks.mp4 picks.txt`, through the queue.
   Ask which numbers they want, and which one opens it. Skip this only if they say so.
5. **Narration.** With a rant: read `rant.txt`, choose the best 25 to 40 seconds, and show the owner the words before cutting. Then write `said.txt` with those times
   (`2.1-5.0 + 9.3-11.2 | words`) and use `fit.py` of the `voiceover` skill on `VO-1.wav`. It ends up as `voice.wav` and `voice.json`. Without a rant: a short script in
   `out/4-voiceover-needed/<n>-<game>/`, about 100 words.
6. **Pictures.** `footage.py sheet <recording> <out.jpg> 2465-2480 5612@715 ...` shows frames with their second, a ruler for the crop, and the crop you ask for. One sheet, not many.
7. **Write `out/1-review/<game>/edit.json`** (below). For a long video, write out the `lines` of each `play` beat and run `align.py <edit.json>` (and `follow.py` if it has `tags`). Then `build.py <edit.json> --plan`, and read the subtitles against the transcript.
   **A good line said in bits** (long gaps, a false start, "um" in the middle) is mended, not dropped, and not left slow: everybody has a sound track of their own, so a pause can go without cutting the game or a friend.
   `tighten.py <work> <edit folder>/<name> "2260.2-2266.3" "the words"` cuts every pause to about a tenth of a second. Leave out a false start by giving the good parts, joined with ` + `. Put `<name>` in `voice` and use it as `vo`, over
   pictures where nobody's lips or actions have to match. Only pauses and false starts go: never join words from different sentences into something that was not said. Then listen, and tell the owner which line was joined.
8. **Build** through the queue, `-m 3`. If it ends with "run it again", there is more to do: run it again. Only beats that changed are rendered.
9. **Check**: `check.py <edit.json>`, through the queue. It prints OK or WRONG, and notes: too long, silence, somebody who has not said yes. Act on the notes or say why not.
   It hears every bleep on its own, and a line that was missed gets a second listen, so what is left is worth looking at. "The bleep does not cover the whole word": give that word a later end in `lines.json`, or in the edit.
   Then look at `look.jpg` and `cover.png`: names that should not be seen, subtitles over something important.
10. **Hand over** the full paths, with `post.txt`: TikTok caption, YouTube title, description, tags and settings (not made for kids), Reels caption, and first a "check first" list:
    strangers' names that can be seen, prices converted from another currency. The owner posts it.
11. **When it is posted or scheduled**: the owner presses "File away" in Studio, or you run `python filing.py <folder> <day it goes live>` (`docs/studio.md`). It files the video, adds it to `results.csv`, and deletes
    the rendered parts once it is live. With the last video of a recording, the recording goes in its game's folder. A week later, ask for the views and how many watched to the end, and
    write them there with what we learned.

## edit.json

See `example.json`. Seconds are seconds of the recording.

| Key | What it is |
|---|---|
| `recording`, `work` | Full paths |
| `shape` | `tall` or `wide` |
| `voice` | Folders with `voice.wav` and `voice.json`, in order. Their lines are numbered on from 1. A line in `voice.json` with `"who": "Sam"` is a friend's voice message, in their colour |
| `beats` | The video, in order |
| `music`, `sfx` | `music`: `file`, the `beat` it starts on, `after` that many seconds. `sfx`: the folder of sound effects, beside the edit (`"sfx"`) or a full path. CC0 only, or from `effects.py <folder>`: a crash, a blast and a fire. Ask the owner to listen to those |
| `lufs` | How loud the voices are. Leave it out for -14; -18 for a video where people shout nearly all the time (see "Sound") |
| `bright` | For a dark recording: how much brighter, 1.2 to 2.2. For the whole video, or in one beat or the `cover`. Over about 1.8 the blackest parts turn blocky: look |
| `loud` | Words to make bigger. Swears always are. Use it for the word the speaker leans on ("I feel an URGE") |
| `fix` | Words the transcript gets wrong: `{"what was heard": "what was said"}`, or `""` to leave it out. For `play`; a beat can have its own |
| `blur` | `from`, `until`, `box`: [x, y, width, height] on the recording, or a name from the game's file. What the game always blurs needs no entry |
| `on` | The game: `rob-run` for `games/rob-run.json`. See "Each game" |
| `tags` | Wide only. `{"Sam": [220, 111, 246]}`: the colour of the dot on a friend's name tag |
| `end`, `cover` | Lines of the end card. Cover: `at`, `x`, `words` |

A beat has either `say` and `cuts`, or `play`:

- `say`: `"me 816 Just three of them|camping a bridge"`, `"<name> 2475 ..."` or `"vo 3"`. The second only has to be near: the words are looked up. `|` starts a new subtitle.
  To set the ends yourself, or to correct a word that was heard wrong: `"me 816.5-818.0 ..."`. `"vo 3"` without words splits at pauses.
- `cuts`: `[second, how long, crop from the left]`. `null` for how long means the rest of the beat; without a crop it is the middle. `["<folder>"]` plays 0000.jpg, 0001.jpg and so on; `["end"]` is the end card.
- `play`: `[from, until, crop]`, as it happened, with everybody's voices and subtitles. 90 seconds at most. With `cuts` as well, those are the pictures and the voices carry on: a 3D scene over a live line. The game is silent under a folder of frames, so give it `sfx`.
- `only`: with `play`, who is in this conversation: `["me", "Sam", "?"]` (`?` is every line nobody is named for, `[]` is nobody). Everybody else is silent and has no subtitles. Two people on Discord
  who talk at the same moment stay or go together.
- `ui`: parts of the game's screen to put above the subtitles in a Short, by their name in the game's file: `["health", "map"]`. Only when the joke or the point needs it: the health bar for "I hit all my
  bullets", the money for a price. Most beats have none.
- `lines`: with `play`, who said what, in order: `["me: Where are you?", "Sam @104-106: On the roof", "?: Yeah"]`. Better than `fix`: only these words are shown, and `align.py` finds when each
  was said. A score under about .15 means that the words are wrong, or that somebody else talks in between. Then give the seconds, as for Sam. Discord is silent before the first line and after the last one.
- `before`, `after`: quiet, in seconds. `game`: how loud the game is. `label`: the tag at the top, `|` for one per cut. `sfx`: `[after, file, dB]`. `chapter`: for long videos.

## The files

Tall is one file for TikTok, Shorts and Reels: 1080x1920 at 60 frames a second, 20 megabits at most, a keyframe every 2 seconds. Wide is for YouTube: 1440p, a keyframe every half second. Both are H.264
with BT.709 colour, AAC at 48 kHz and -14 LUFS (see "Sound"). The numbers and the reasons are at the top of `subs.py`. A change to `build.py` or `subs.py` renders every beat again, so make it before a build. A change to `mix.py` does not.

## Sound

The owner's voice has to be clear: that comes before everything else in the mix. `mix.py` does this by itself, and the numbers and sources are at its top.

- **The voices are set to -14 LUFS, not the whole video.** An average over everything goes wrong with a quiet stretch in it: the talking and the effects were turned up to make up for it, and the owner
  heard that as too loud. So a video with a long quiet part measures under -14 as a whole, and that is right.
- While somebody talks, music is at least 20 dB under the voice, the game 15 and effects 12. While the owner talks, friends are turned down 4 dB. When nobody talks nothing is louder than the voice.
- **Voices are levelled gently, phrase by phrase** (`even`): a shout stays up to 2 dB over normal talking, a calm line up to 3 dB under. One volume for a whole beat left lines 11 dB apart; every phrase the same
  sounded far too loud, though it measured -14 like the rest. The owner laughing without words is 8 dB under friends who talk.
- **When people shout nearly all the time, -14 is too loud**: nothing in it is quiet. The owner preferred -18 for three HellDivers Shorts (28 Dec 2026): `"lufs": -18` in the edit.
- Voices lose the rumble under 80 Hz, and their soft words come up a little. Nothing is done to the high end.
- The `db` of music is how loud it is when nobody talks; leave it out for the usual. The `dB` of an effect is how loud it would be, before it is turned down for the words. Put a loud one beside a word, not on it.
- `build.py` prints how far the voices are above the rest: under about 10 dB, move an effect or turn `game` down. `check.py` says WRONG when the talking is not at -14 (or at the edit's `lufs`), and notes every second without talking that is louder than it.
- The platforms publish no number for creators. -14 is what is generally advised and measured. YouTube turns louder videos down and does not turn quiet ones up. Listen once on a phone speaker: that is where most people hear it.

## Each game

`games/<game>.json` has what is the same in every recording of a game, measured on a recording of `size`: `always blur` (strangers' names that are always there), `blur` (boxes for some screens, used by name),
`ui` (the parts of the screen, for `ui` in a beat) and `tag` (where name tags go when they are out of the picture, for `follow.py`). For a new game, look at a sheet of about six different moments
(alone, with friends, a menu, dead, a shop) and write the file first. When a box is wrong, correct the game's file, not the edit. Friends' names and colours do not go in it: this repo is public.

## What works

- 35 to 50 seconds. The first word within 0.4 seconds, and it is somebody's live reaction, not an introduction. Live lines are punchlines to the narration.
- The picture shows what is said, or plainly contradicts it: "entertainment" over searching an empty cabinet.
- Friends often talk about something else in the same call. Use `only` in every live beat where that happens, then cut the silence it leaves.
- The transcript can be sure and wrong, mostly on Discord: "bridge look" came out as "bridge lock", at 89%. For a line that makes no sense, cut the clips with `footage.py clips` and ask the owner what was said.
- Cut around words that use a group of people as an insult: end one beat just before and start the next just after. A bleep does not fix them. Keep the good lines on either side.
- Wide shows the whole screen: `blur` strangers' names in the chat, the kill feed and the FAIL screen, and check the box in every beat: the feed moves when somebody joins. Also leave out birthdays, home towns and phone numbers.
- A 3D gag lands on a word that it contradicts: "I drove that perfectly fine" over the crash. The car, people and guns come from the game's own files; explosions from `fire.py` in the `blender-scenes` skill.
- Keep people out of the red FAIL and lobby screens, where strangers' names are. Never show the desktop.

## Private

This repo is public. Names, voice patterns (`cast.json` in the people folder, `GAMING_PEOPLE` to move it), recordings and edits stay on the PC. Voices are not sent to any service.
