---
name: unity-film
description: Film Muck In itself in Unity for a video, and check that what moves in it moves properly - nothing drives sideways, slides, jumps, stutters or is greyed out, and no cut lands inside a shot. Use for every shot of the game (field.cs, clips/field), when Alex says that a vehicle, robot, animal or person slides, drives sideways or looks frozen, or that a video has a weird cut, and before showing any video with game footage. Not for custom sets and gags (blender-scenes).
---

# Filming the game in Unity

Alex, 26 Dec 2026: "everybody-but-me has a weird cut AND a vehicle is driving sideways. Make sure you put this into a skill and it never happens again."
It had happened before, and the fix was left in that one video's file. **A fix found in one video goes in here**, as a check if a machine can see it.

## Steps

1. **Ask first.** Unity is shared: ask the sessions that work on the game, and wait for their yes. Film on a scratch save, never on Alex's own. Leave the branch as it is.
2. **Hold the render queue only while Unity is filming** (Alex, 27 Dec 2026, after one session booked 45 minutes and kept it while it read code). Queue each batch of takes as its own job, when it is ready to run: `render.py -n "<video, shots>" -m <minutes> --with Unity sh .claude/skills/unity-film/take.sh ...`, about 3 minutes a batch. The turn then ends with the takes. Stills are a job of their own too, all the shots in one: nothing that takes up room on the PC runs outside the queue, however short (Alex, 28 Dec 2026). Write shots and look at frames **without** a turn. `hold` is only for filming that cannot be one command, for the few minutes it takes: let go before you look at the result, and never book time just in case.
3. Write the shots in `out/1-review/<name>/field.cs`: `if (Wants("team")) await film.Take("team", 3f, s => act(s), s => camera(s), ...)`. Copy a video that is like yours.
4. **Stills**: `sh .claude/skills/unity-film/take.sh out/1-review/<name> "all?"`. Open them full size: heads whole, faces not hidden behind somebody, the lower quarter free for captions.
5. **Takes**: the same without the `?`, or with the names of the shots. `guard.cs` watches every machine and person in the picture, frame by frame, and its verdict is printed and kept in `clips/field/motion.txt`. Anything but "fine" is filmed again.
6. Look at a sheet of frames of each clip as well, **the first ones above all**: the guard does not see animals, a pose that is ugly, or somebody inside a fence.
7. Hand back: stop Play, open the scene that was open, check that the real saves and the game repo have not changed, and tell the sessions.

`make.py` (elevenlabs skill) asks `motion.py` before it builds, and **stops** for a clip with a fault, a clip that nobody watched, or a jump in the picture. For a clip that you have looked at and that is meant to be so, write in `field.cs`: `// motion ok: <take> <why>`. Never to get past a real fault.

## What it says, and what to do

| It says | Why | Do |
|---|---|---|
| SIDEWAYS | A robot points along the way the game has planned. Near the edge of a field that way is bent, so it drives one way and looks another | `Guard.Straight(kind, i, robot, metres)` after setting `At` and `To` |
| STARTS TURNING | It turns at a limited speed, and was put down facing somewhere else | Give it time before the take: wait until the worst is under 1 degree, and refuse to film over 3 |
| JUMPS | It was moved, or put back, during the take | Set places before the take, never in it |
| STUTTERS | It takes one step and stops: its work ran out | Give it a leg longer than the shot, and hold the simulation off it |
| GREY | The game greys a worker who has nothing to do. If it comes and goes, the picture flashes, and looks like a bad cut | Give them work, or take them out of the picture. Over 40 m away does not count |
| JUMP at n s | One frame changes the whole picture | Look at the frames on both sides of it. Film again, or cut before it |
| The same villager many times over, like a trail | The save has that order marked as done, so the game sends somebody to the door again in every frame. Each new order that `field.cs` sets does it | Take the mark off when the order is set: `vs.Done &= ~(1UL << order)`. Put it back before a shot of that building, or it is boarded up again |
| `take.sh` timed out | Only the wait ended: **the takes are still running in the editor**. A second start films over the first | Do not start it again. Wait until the last clip is written and its size stays the same, then look at `motion.txt`. Next time, fewer shots in one go |
| NOT WATCHED, NOT CHECKED | The guard and the takes do not match, or the clip is newer than its check | Film with `take.sh`, not by hand |

A person or animal must also **face the way it walks**, and its legs must fit its speed. Two people in a row, one at work and one who watches: put them on different sides of the frame, or a big head hides the other one.

## The files

- `take.sh` joins the game's Film class (`FILM_HEAD`, made by the game repo's film tool, kept out of git), `guard.cs` and the video's `field.cs`, and runs them in the open editor.
- `guard.cs`: `Guard.Straight`, and the checks. `cuts.py`: jumps in a clip. Use it on clips, not on finished videos: captions, press flashes and lights going on set it off.
- `motion.py`: the question that `make.py` asks. `python motion.py out/1-review/<name>` asks it alone.
