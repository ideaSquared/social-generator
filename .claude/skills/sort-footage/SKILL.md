---
name: sort-footage
description: Go through raw recordings and sort them - which moments are a Short on their own, which are short clips for a grouped Short or a long video, which stretches carry a long video - then cut those out without losing quality, label them, note anything else worth having, and only then offer to delete the big file. Use for "check this raw video", "is there anything in this recording", "cut out the good bits", "sort my recordings", "clear out the raw folder", or old sessions that take up space. To make the finished video from a clip use gaming-short or gaming-long; for Alex talking to the camera use talking-video.
---

# Sort raw footage

A recording goes in. Labelled clips, a list of them and a list of other finds come out. No video is made here.

`sort.py` is in this folder. Reading and looking use the tools of `../gaming-short`: its set-up is needed once. Run everything from the repo root with `.venv/Scripts/python.exe -X utf8`.

## The labels

| Label | It is this when |
|---|---|
| `SHORT` | All of the test below is true |
| `MAYBE` | One thing is missing, and you can say what would fix it: a line of narration, a picture for the first 3 seconds |
| `GROUP` | A good line or a good picture that needs others round it. Say which others |
| `LONG` | 2 minutes or more that hold up: a whole raid, a fight with its build-up, an argument that goes somewhere |
| `POSTED` | It has been a video already. Keep it, so that the video can be made again |

The test for `SHORT`:

1. **One story**: a start, a turn and an end, in 15 to 60 seconds after cutting the waiting.
2. **The picture shows it.** A joke told over driving, a menu or a loading screen is `MAYBE` at best.
3. **A stranger gets it**, who does not know the game or the people.
4. **It can be posted**: no joke about a group of people, illness or children that the story needs. A bleep does not fix those.
   Judge the joke, not the place: a strip club or a drug den in a game is `MAYBE`, with the crop or the blur that it needs, when the joke is about something else.
5. **It has not been posted.** `sort.py used` says what has.

Be strict. Most recordings have none to three. "Nothing in this one" is a good answer, and then say why.

## Steps

1. **What there is.** Length, size, and `sort.py used <recording>`. If the sound tracks have no names, `sort.py tracks <recording>`: busy all the time is the game or everything mixed, busy half of the time is Discord,
   busy a little is the mic. Strangers in the game's own voice chat are only in the game's track.
2. **Read it.** `prepare.py` of `gaming-short`, through the render queue, with `mic=5 comms=4 general=3` when the tracks have no names. Several short recordings go in one turn of about 3 minutes.
   Work folder: `<game>/<date>-work`. Then read all of `lines.txt`: loudness does not find the good moments. `>>> MARKED` comes first.
3. **Look at every contender**, with `footage.py sheet`, a frame every 3 to 5 seconds, from 30 seconds before to 30 seconds after. Words alone miss the best ones: a friend pushed through town by a car reads as chatter.
   The start of the story is usually earlier than the line that made you stop, and the end is later.
   Read on for two minutes as well: people come back to a joke, and that is often the best end.
4. **Write `picks.txt`** in the work folder, a line each, with about 5 seconds to spare on both sides:
   `SHORT 5541-5640 hey boys | The driver is shot, Alex says "hey boys" from his seat and is shot too. Cut 5563-5570`
   Everything that `used` listed goes in as well, or that video cannot be made again. The oldest videos have a `make.py` and no `edit.json`: search `out/` for the name of the recording too.
5. **Cut**: `sort.py cut <recording> <picks.txt> <game>/<date>`. It copies, so it is quick and nothing is lost: all sound tracks stay apart. It prints WRONG for a second that a filed video needs and no clip has,
   and when it cannot tell what a filed video needs, because its words or its narration are gone: then look at that video, and make a pick for it if it has none.
   After a change in `picks.txt`, run it again: a pick with another start or end is cut again (AGAIN), and replaces the file of the same name.
6. **Check** through the queue with `--cpu`, in parts: `sort.py check <folder> 1/4` and so on, about 5 minutes of 1440p clips to a part. Every clip has to say OK.
   The recording has to be where it was when it was cut: check looks up in it where each clip begins and ends. Clips cut before `clips.json` had `measured` can say WRONG because they miss their last seconds: run `cut` again.
7. **Other finds** go in `found.md`, beside the clips. See below.
8. **Hand over**: the `SHORT` and `MAYBE` clips first, with what happens and what each needs, then a count of the rest, `found.md`, and what could not be judged from stills and words.
9. **Deleting.** See below.

## Other finds

Only what is really there. Each with its second, and in one line:

- **Openings**: a line of under 3 seconds that would make somebody stop.
- **Pictures** for a thumbnail or a cover.
- **A long video**: if five or more clips make one point, the point in one sentence and the clips in order.
- **What Alex thinks** of the game, said in passing, above all as a game developer: models, menus, controls. That is the narration nobody has to write.
- **Our own products**: anything said about Muck In or another of ours, and what a game does well or badly that we could learn from.
- **Running jokes** that come back in other recordings.
- **For the tools**: a new voice for `people.py`, a new game for `games/`, a word that is always heard wrong.
- **Keep out**: bank details, health, family, real names, home towns, slurs, strangers' names on the screen, with their seconds. Do not repeat the private thing itself, only where it is.

## Deleting the big file

- Only after every clip is OK and the owner has seen the list. Then ask, with the names of the files and what is freed. A yes is for those files only.
- Say what is lost: a video from it that was posted in the last weeks may do well, and more of that session is then gone. Filed edits point at the big file: `clips.json` has the second at which each clip starts (`starts`), which is before the pick for an .mkv and the pick itself for an .mp4.
- The work folder stays: the words and the sound of the whole session.
- It is not the recycle bin. Look at the folder just before and just after.

## Private

This repo is public. Names, picks, lists and clips stay beside the recordings, never in the repo.
