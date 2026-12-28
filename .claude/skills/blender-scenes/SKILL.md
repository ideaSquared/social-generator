---
name: blender-scenes
description: Build and film a scene in Blender for a video - a set with real surfaces, the Muck In animals and people as actors with faces, hats and other things they wear, lights, framing that leaves room for captions, and the finished clips. Use for a parody shot, a sketch, a gag, a set (press conference, news desk, courtroom, advert, kitchen), an evidence photo, a character reacting, or any custom shot that is not the game itself, even if nobody says "Blender". Not for making a new model (blender-models), a still pose for a thumbnail (pose-characters), or footage of the game (Unity).
---

# Filming a scene in Blender

`scene.py` has the parts. A video's own `set.py` says only what is its own. `example.py` is a whole one, with every face on every person.

Blender is for sets and gags. **Anything that shows the game itself is filmed in Unity** (`unity-film` skill), never faked here (Alex, 25 Dec 2026).
Here too, **whatever moves faces the way it moves**, and starts the shot already facing it. The game's files are only ever read.

## Steps

1. **Start from the voice.** Know when each word is said (`hear.py` in the voiceover skill). The joke lands on a word, so the shots are cut to words.
2. Write the shots down first: what each one is for, and the one thing to look at. A shot that adds nothing to the line comes out.
3. Copy `example.py` to `out/1-review/<name>/set.py`. Write `SHOTS` and `build`.
4. **Stills**, at the times that matter (before, during and after each move):
   `sh .claude/skills/blender-scenes/film.sh out/1-review/<name>/set.py two,reg 0,1.3,1.6`
   Stills go through the render queue as well, several shots in one job: nothing that takes up room on the PC runs outside it (Alex, 28 Dec 2026).
   It prints where each actor is in the picture and shouts about a cut-off head, feet in the floor, and **INSIDE**: a part of somebody that is in the furniture. Fix every INSIDE that is not meant (standing in mud is).
   **UNDER** means that a hand or forearm is under something worn, such as a vest: move the arm further out or forward.
   With `check` after the times it only checks: a few seconds a shot, no pictures. Then open the stills **full size** and look. Numbers do not see an ugly pose.
5. **Clips**, in the background: the same command with `all` and no times. They land in `clips/<shot>-tall.mp4`, ready for `CUTS` in `build.py`. For a parody, `make.py` in the `elevenlabs` skill does this, the build and the checks together. It carries on where it stopped, and starts again if a script has changed.
6. Watch the frames around every move in the finished clip, not only the stills.

Tell Alex how long it will take: about 1 second a frame, so a 20 second video is about 20 minutes. Films wait for each other by themselves: four at once filled the graphics card and went about 9 times slower. Do not film in Blender and Unity at the same time.

**Time a frame before you queue a film, or say how long it takes.** Render one still of the heaviest moment (fire, smoke, glass, a crowd) at the size, samples and motion blur of the film, and time it. Seconds a frame times the number of frames is the `-m` for the queue, and what you tell Alex. A half-size still does not count, and neither does a frame from before the heavy part starts.
If that is more than about 3 minutes a turn, queue fewer frames a turn. If it is much more than 1 second a frame, make it lighter first and time it again: changed halfway through a shot, it shows as a jump.

## The parts

| Need | Use |
|---|---|
| A floor, a wall, a curtain | `room("dark boards", "white brick")`; `drape(-8, 8, 1.5, 0, 6, look("red velvet"), .5, .09)` |
| A surface | `look("oak")`. All of them are in `LOOKS`: add yours there. `plain()` is for small things only: paper, ink, brass |
| Things | `box`, `rod`, `ball`, `words`, `picture` (a sign or photo drawn with Pillow), `drape` (a table skirt too) |
| Somebody | `Actor("Cow", (x, y, 0), turn)`, or `"Farmhand"`, `"FarmerBeard"`, `"Hen"`... Then in `frame(t)`: `play("Idle", t)`, `turn(yaw, tilt, nod)`, `face(sad=1)` |
| A hat on a person | `actor.hat([objects])`. Never `wear()`: see "Hats" |
| Somebody sitting | `actor.sit((x, y, z))` after `play()`, every frame: the middle of the seat's front edge, at its top. See "Sitting" |
| A bell, a tag, a headset, a hat on an animal | `actor.wear([objects], where, ...)`, after posing them |
| Somebody realistic, in real clothes and kit | `Person(...)` from `people.py` in the `pose-characters` skill: shading, fit, crouching, aiming, hands that hold |
| Fur | `play = fur(at, r, m, seconds, mouth, puffs)`, then `play(t)`. Real hair physics (Hair Dynamics, Blender 5.2 and later), about 20 s to work out per shot. It hangs still and moves only for a cause: `puffs=[(when, strength, seconds)]`, .1 a whisper, .3 a strong breath, put on the words. No puff in a shot where nobody speaks into it: Alex noticed at once. Never sway fur, cloth or hair with a sine wave: it looks like jelly |
| Faces | `sad`, `shocked`, `smug`, `suspicious`, `bliss` (eyes shut), 0 to 1. They can grow: `face(sad=ease(t, 1.6, 1.8))`. People only. Beards hide the mouth, so let the brows and the head do it |
| An explosion, a burning wreck | `fire.py`: worked out once with Blender's gas simulation, then `Fire(folder, at, start)` and `show(t)` in every frame. Sounds for it: `effects.py` in the `gaming-short` skill |
| Sweat | `sweat.py`: `drip = sweat(actor, beads, runs)` after posing them, then `drip(t)` in every frame. See "Liquids" |
| An audience | `crowd([...])`, backs to the camera, low in the picture |
| Light | `light("press")`, `"photo"`, `"advert"`, `"night"`; `lamp()` for one more; `bursts()` for press cameras |
| The camera | `Shot(length, box)`: say what must be in the picture and it is fitted above the captions |

## High quality, low poly (Alex, 25 Dec 2026)

- Shapes stay as simple as the game's. Surfaces are real: grain, weave, bricks, boards. **No bare coloured boxes.**
- Build things as they are built: a trough is planks and legs, a table has a cloth that hangs, a name plate stands in a wooden base.
- Colours in a surface stay close together. Strong pairs looked blotchy: velvet turned into denim.
- No fine threads or thin stripes: they shimmer as soon as the camera moves.
- White paper is about .74, not 1, or the lamps burn it out. Black ink is rough, or it shines grey.
- If a model or prop is missing, look for it in the game first (`B:/GameDev/game-muck-in/Assets/MuckIn/Art`, and `Tools/models/build_*.py` that made them). Then `B:/models` (`docs/models.md`), then the `blender-models` skill. Soft things: the game's `cloth` skill. Hands and gestures: `pose-characters`, and the game's `posing` skill.

## Hats

People have big hair, wider than their skull. A hat put on top of it sits there like a lid, with hair out past the brim: Alex noticed in two finished videos (25 Dec 2026).
`actor.hat([objects])` hides the hair on top, tucks the sides in under the hat, seats it on the skull and makes it follow the head.

- **The game's hats** (`HATS`): `new, _ = scene._load(HATS / "BobbleHat.fbx"); who.hat(new)`. `FlatCap` and `HardHat` need `turn=180`, or the peak is at the back.
- **Your own hat**: build it around 0, 0, 0 with the opening at z = 0, .5 to .54 from the middle to the inside of the band and at least .27 high inside, for somebody of size 1. Then `who.hat([parts], size=1)`.
- `up` is how high the rim is: 1.84 is just above the brows. `nod` tips it: -6 is pushed back a little, 3 is low over the eyes, for a detective.
- Look at a still from the front **and** one with the head turned or bowed. No hair through the hat, no gap under the rim, both eyes and brows showing (a peak may hide a bit of one), peak at the front, and the whole hat in the picture: a brim is wider than the head, so give the `Shot` box room.
- Glasses, headsets and masks are not hats: they go on with `wear()`, over the hair, and need the same two stills.

## Sitting

Two farmers sat with their legs in the sofa, and Alex saw it at once (25 Dec 2026): the seat height had been a guess. Their legs are short, about .4 from the seat to the hip on somebody of size 1, so their feet hang clear of the floor. That is right for them.

- `who.sit((x, front edge y, seat top z))` puts them on the seat with their shins in front of it. Never sink the root by hand until it looks right.
- Getting up: `home = who.sit(seat, 1 - up)` bends only the legs. Move `root` yourself, from `home` to where they stand.
- They sit higher than you expect: check the `Shot` box, and what hangs on the wall behind their heads.
- INSIDE cannot judge cloth, pictures, or two actors in each other. Look at the still for those. For realistic people (`people.py`), THROUGH does see them in each other.

## Liquids

White balls stuck on a forehead for sweat looked terrible, and Alex saw it at once (28 Dec 2026).

- What pours, splashes or pools gets Blender's liquid simulation.
- Drops as small as sweat or tears do not: surface tension holds them, which the simulation does not do well. `sweat.py` builds clear beads that sit on the skin, swell, run down in fits and starts and leave a thin wet trail.
- Clear water disappears on a phone. It needs a sharp light at the top left and a bright lower edge; `water()` has both.
- Look at a full-size still before filming, and at one with the head turned.

## Making it funny

- **Hold still, then move.** The still moment before is the joke. One thing moves at a time.
- The reaction is worth more than the event. Cut to the face, or let the animal turn its head slowly 0.3 s after it is over.
- Do not give it away: no name plate in the empty shot, no second person at the edge of the first one's close-up.
- A snap is 0.2 to 0.4 s and lands with `settle()`. A look is 0.3 to 0.4 s. A slow turn of doom is over 1 s.
- Everybody breathes. Something alive that does not move looks stuffed: give everyone an idle, each at a different moment.
- Things fall as fast as they really do, whatever they weigh: 25 cm takes 0.23 s, 1 m takes 0.45 s, 2 m takes 0.64 s. Slower looks like the moon.
- When a body moves, the head follows a little later (0.1 s), and hats, bells and ears later still. Not all by the same amount.
- Stop the camera just before a cut, or keep it moving through. Do not let it land exactly on the cut.
- **Never more than 3 flashes in any second**, all lamps together: more can give somebody a seizure. Drive every flash lamp from one `bursts()`. Count them in the finished video: `python .claude/skills/blender-scenes/flashes.py <video>`.
- A sound on every contact: plate, thud, click. Put it where the picture touches, not where the move begins.

## What went wrong before

| Seen | Why, and what to do |
|---|---|
| The cow was hidden by the table | Stand short actors on something nobody sees (z = .35) |
| Something worn was inside the body | Measure in the world, not from the actor's feet, and look at the still |
| A piece has the wrong place or size | Call `bpy.context.view_layer.update()` before reading where anything is |
| A thing fixed to a bone jumps away | Blender fixes to the bone's far end. `wear()` handles it |
| Legs are in the sofa | The seat height was a guess. Use `sit()`, and read INSIDE in what the stills print |
| Hands are inside the vest | A vest is wider than the body, so the usual arm poses go through it. Hold the arms further out, and read UNDER in what the stills print |
| Black sleeves, mottled faces, a helmet in two halves | A packed normal map was read as an ordinary one. Use `bent()` in `pose-characters/people.py` |
| Kit floats off, or the shirt shows through the vest | Weights guessed by distance. Use `Person` in `pose-characters/people.py` |
| A hand is open beside what it holds | It was only pointed there. Use `grip()` and `hold()` in `pose-characters/people.py` |
| A gun is in somebody's face, or in the next person | Its place was typed in. Use `Rifle` in `pose-characters/people.py`, and read THROUGH in what the stills print |
| A hat sits on the hair like a lid | It was put on with `wear()`. Use `hat()` |
| Two flat things flicker | They lie in the same plane. Move one 2 mm |
| Light comes through a wall | It is too thin. 10 cm or more |
| A check says all is well, and it is not | It measured nothing. Break something on purpose once and see that it shouts |
| A turn of 3 minutes took over 40 | Fire and smoke at 2560x1440: 0.6 s a frame before the fire, 20 to 80 s with it. The volume was very fine (`volumetric_tile_size` 2, `volumetric_samples` 160, with volume shadows) and about 3 GB did not fit on the 8 GB graphics card. Only half-size stills had been made. Time a full-size frame of the fire, and look at the "shared" graphics memory in Task Manager. Tile size 4 is the answer: 1.5 s in place of 29 s for the same frame, and side by side they look the same. Fewer samples hardly matter |
| An explosion looks cheap | It was flat pictures of fire: they show outlines and straight edges. Use `fire.py` |
| Blender failed and nobody noticed | `film.sh` shows errors. Read what it prints |

Ideas taken from others, in our own words: checking the picture's edges over the whole move
([EL4CTEO/blender-skills](https://github.com/EL4CTEO/blender-skills)), distrusting your own checks
([aaddrick/scripting-blender-scenes](https://github.com/aaddrick/scripting-blender-scenes)), fall times and late followers
([DisturbedMediaGroup/claude-animation-skill](https://github.com/DisturbedMediaGroup/claude-animation-skill)). All MIT.
