---
name: pose-characters
description: Pose 3D people so they stand, crouch, sit, aim, hold things, react and gesture the way a person does, with right shading and clothes and kit that fit. Covers the cartoon farmers (a still on a clear background) and realistic people (soldiers, game operators, anyone in real clothes) in a filmed scene. Use whenever a character needs a pose, a reaction, a gesture or a rifle or tool in the hands, when realistic people go into a Blender scene, and whenever someone says that arms, hands, a stance, kneeling, shading, a helmet, a vest or clothes look odd, stiff, floating, broken or wrong, even if they do not say "pose".
---

# Posing characters like people

Two kinds of people, two scripts. The rules below are for both.

- **Cartoon farmers**, one still on a clear background: `pose.py`, next.
- **Realistic people** in a filmed scene, from clothes and kit that often have no skeleton: `people.py`, see "Realistic people".

`pose.py` poses a character, measures it against what joints can do, and renders it. Its first use was the Muck In farmers, for thumbnails.

```
"C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --factory-startup -P .claude/skills/pose-characters/pose.py -- <model.fbx> <out.png> \
    --pose shock --face shocked --yaw 14 --skin <Farmers.png>
```

- Poses: `relaxed`, `shock`, `wave`, `hips`, `shrug`, `point`. `--left` and `--right` (the character's own) change one arm: `--pose relaxed --left wave`.
- `--turn`, `--tilt`, `--nod` move the head, `--yaw` the camera. `--check` measures without rendering. A render takes about 20 seconds; use `--samples 24` for a test.
- Farmers: `<game repo>/Assets/MuckIn/Art/Made/Farmers/*.fbx`, with `Farmers.png` beside them as `--skin`. The game repo is read only: write pictures elsewhere.
- `--face shocked` works only on the farmers, and is proven on `Farmer`, `FarmerBeard` and `FarmerCurls`. The game has no such face, so say so when you hand the picture over. Look closely at `FarmerPop` (lashes) and `FarmerBob` (glasses): it has not been tried on them.

## The rules, and why

People spot a wrong arm at once, even on a cartoon, because they know how their own feels. **Act the pose out yourself first**: where does the elbow go?

- **Elbows are hinges.** They bend one way, up to about 150 degrees. With the hands raised, elbows point down and out. An elbow higher than the hand hanging from it looks like a puppet.
- **Start from the shoulder.** Aim the upper arm, then the forearm, then the hand. Do not drag the hand to a target (IK) and accept what the elbow does: that is what put a forearm through a farmer's cheek in the first 0.6 thumbnail. A hand that holds something has to be placed, so there you say where the elbow goes as well (`poles` in `hold()`).
- **Nothing passes through anything.** These farmers have huge heads and short arms: they cannot hold their cheeks or touch the top of their head. Hands go beside the head instead.
- **Never dead straight, never mirrored.** A resting arm has a small bend with the hand slightly forward. Different arms look alive; identical ones look like a doll. Shock is the exception.
- **Hands carry on the line of the forearm.** A wrist bends about 70 degrees at most, and rarely does.
- **The head leads.** Eyes go first, then the head, then the body. Past about 70 degrees of head turn the shoulders turn too. A small tilt (5 to 10 degrees) reads as thinking or friendly.
- **Weight sits on a foot.** Standing people rest on one leg: that hip rises and that shoulder drops. The middle of the body stays over the feet, unless they are falling or walking.
- **Whole body, one feeling.** Shock leans back with the shoulders up. Guilt looks at you a little too calmly with the arms down. Pointing leans in.
- **Read it as a shadow.** Filled in black, the pose should still be clear, so keep the hands out from the body.

`pose.py` moves arms and head only. For legs, hips and leaning, use `aim()` on those bones, and check by eye.

**In a lit scene**, use `farmer()` from the `thumbnails` skill (`muckin.py`), which calls this script. `shocked()` and `check()` take the first head they find by name, so with several characters rename each one's parts before bringing in the next; `farmer()` does.

## Realistic people

Alex saw it at once in a first try (26 Dec 2026): "The shading looks weird on some, things aren't sat properly on them, kneeling is unlike the game". `people.py` holds what fixed it, so use it and do not start again. It builds on `scene.py` in the `blender-scenes` skill.

```python
sys.path.insert(0, "<repo>/.claude/skills/pose-characters"); from people import *          # brings scene.py with it

who = Person("guard", [top, trousers, head], kit=[vest], hats=[helmet], at=(0, 0, 0), turn=30, fingers=FINGERS, share=share)
crouch = who.plant(**CROUCH)                                       # both boots on the floor; once, before frame()
grips = {"r": who.grip("r", at, bar, fingers, face, thick, trigger=True), "l": who.grip("l", ...)}          # once

def frame(t):
    who.pose(ground=False, **crouch); gun.matrix_world = ...; who.hold(gun, grips); who.look((0, -1, 0), nod=8)
```

The meshes are in metres, facing -y, in their shared resting place, with their materials on. `BONES` fits a body of about 1.8 m that rests with its arms out in front: for another resting pose, change `BONES` until every bone lies inside the body.

**Shading**
- Connect normal maps with `bent()`. Unity saves them packed: x in alpha, y in green, red all white. Read as an ordinary map, that gives black sleeves, split helmets and mottled faces. A pink or red picture is a packed one.
- Colour pictures are sRGB, normal and gloss pictures are Non-Color. Gloss is the opposite of roughness.
- Skin or gloves in a strange place: first look at the colour picture. Some tops really have bare skin at the elbow that shows only when the arm bends. Take another top.

**Clothes and kit that fit**
- Load every piece at its own origin. Never centre one.
- Everything worn copies its weights from one closed body. Weights guessed by distance to a bone made vests drift and necks open.
- Pouches and holsters are stiff and move as one piece. Helmets follow the head only. `Person` does both.
- Cloth under kit is tucked in by 14 mm (`tuck()`), or the shirt shows through the shoulders of the vest.

**Stances**, in `STAND`, `CROUCH` and `SIT`
- A shooter's crouch is a low squat: front foot flat, back foot on its toes, back knee off the floor, body leaning in and turned about 25 degrees (`twist`). Both knees forward with a straight back looks like praying.
- For a game's character, look at the game first: footage or a screenshot of that stance. People who play it know how it stands.
- `plant()` every crouch. One boot hung 7 cm in the air, and only a view from the side showed it.

**Holding something**
- An open hand beside a rifle is the first thing people see. It needs finger bones: use the model's own, or borrow them from another body with the same resting pose. `share(point, side)` gives the weights of a point on the hand, such as `{"hand.l": .3, "digit.l.21": .7}`.
- `grip()` closes each finger until it touches, once, in the space of the thing held. `hold()` then keeps the hands there, so move the **thing** and the arms follow. The hands cannot slide.

**A rifle**

Alex caught three in one evening (26 Dec 2026): a stock inside a man's jaw, a barrel inside the next man's back, and a rifle held far too high. So the place of a rifle is searched for and measured, never typed in.

```python
gun = Rifle(who, thing, sight, right, left)                        # the empty its parts hang from; its rear sight; what grip() needs for each hand
who.pose(ground=False, **crouch); gun.rest()                       # once, posed: finds the shoulder. Lowered as well: pose, then gun.rest(low=1)
def frame(t): who.pose(ground=False, **crouch); who.look(way, *gun.aim(way))
```

**Anything with a firearm follows a source about handling firearms, not a guess** (Alex, 26 Dec 2026). For a position that is not below, look it up first, then pose. What the sources say, and `Rifle` does:

| Part | How it is held | Source |
|---|---|---|
| Butt | In the pocket of the shoulder, about its top quarter above the shoulder. Lifted to the chin is "far too high" (Alex) | 1, 2 |
| Head | Upright, cheek resting on the stock, eye behind the sights. The neck goes forward (`crane`), with only a small nod | 1, 2, 3 |
| Front arm | Handguard in the V of thumb and fingers, elbow **under** the rifle, not out to the side | 1 |
| Back arm | Hand on the pistol grip pulling the butt in, elbow low | 1, 2 |
| Standing | Feet about as wide as the shoulders, front knee bent, leaning in, chest nearly square to the target | 2, 3 |
| Kneeling | Knee of the trigger side down, other foot flat, front elbow on the front of the raised knee, never bone on bone | 4 |
| Sitting | As kneeling: the front arm is supported by the raised knee | 4 |
| Waiting | Muzzle down (low ready), or up if down is not safe, and never at another person | 5 |

1 [FM 3-22.9](https://archive.org/details/milmanual-fm-3-22.9-rifle-marksmanship-m16a1-m16a2-3-m16a4-and-m4-carb), US Army, pages 4-12 and 4-13. 2 [Everyday Marksman, standing](https://www.everydaymarksman.co/?p=647). 3 [UF PRO, stance and grip](https://ufpro.com/blog/shooting-stance-grip).
4 [American Rifleman, positions](https://www.americanrifleman.org/content/ar-basics-shooting-positions/). 5 [Firearms History, ready positions](https://firearmshistory.blogspot.com/2012/03/shooting-positions-ready-positions.html).
Not found in a source yet: carries other than low and high ready, squatting, and how an AK differs. The newer manual, [TC 3-22.9](https://irp.fas.org/doddir/army/tc3-22-9.pdf), should have the first two, but has not been read.
`CROUCH` is a game's crouch, knee off the floor, so it is not the kneeling in the table. For a real soldier, put the knee down.

- `look()` turns the head to what they aim at. With `turn()`, somebody who stands side on looks past it.
- If the front hand is `SHORT`, turn the body (`twist`): side on brings that shoulder forward.
- Waiting in a queue: across the chest, muzzle down and to their left, `aim((.6, -1, 0), 1.7)` with `twist=4`, and about 70 cm from back to back.
- Somebody seated has their thighs in the way: keep the muzzle above the knees (`low=.35`).
- Use it for an aimed tool as well, such as a drill or a camera. Something held in one hand needs only `grip()` and `hold()`.

**What it shouts**: `WEIGHTS` (the body did not close, or a bone is outside it), `FLOATS` (a boot is off the floor), `GRIP` (a finger does not touch), `SHORT` (the arm does not reach), `WRIST` (bent past 70 degrees), `THROUGH` (something held, or a person, is inside a person: themselves or anybody else). Fix each one. `THROUGH` is measured only for stills, so give the times where people or guns are nearest to each other. It does not see cloth through cloth, or a stance that is wrong for the game: for those, open stills of every person from the front **and** the side, and the hands close up, before filming.

A film that was stopped carries on with its old frames unless `set.py` or `scene.py` changed. After a change to `people.py`, or to your own helper file, delete `clips/frames-<shot>` first.

## Check

For `pose.py`:

1. The script prints `pose is fine`, or `WRONG:` and what is wrong, and exits with 1. It knows elbows, wrists, the head's limits, and arms inside the head or body. Fix every one.
2. **Look at the picture**, at full size and small. The check knows joints, not acting: it cannot see a pose that is stiff or says the wrong thing.
3. Look at where the picture will be cropped. A hand cut off at the edge, or behind someone else, looks like a mistake.

## A new pose, or another model, for `pose.py`

Add a line to `ARMS`: where the upper arm, forearm and hand point, as (out from the body, forward, up). Then run it on a slim and a wide character (`Farmer` and `FarmerPop`).
Another model needs a T-pose, facing -Y, and its bone names in `BONES`. If it has no meshes ending in `head` and `body`, the script says it could not check for arms going through them.
For walking and other movement, or building a model, use the `blender-models` skill.
