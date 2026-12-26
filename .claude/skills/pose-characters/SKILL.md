---
name: pose-characters
description: Pose a rigged 3D character so it stands, reacts and gestures the way a person does, then check the joints and render it on a clear background. Use whenever a character needs a pose, a reaction or a gesture - a shocked farmer for a thumbnail, someone waving, pointing, shrugging or with hands on hips - and whenever someone says arms, elbows, hands or a stance look odd, stiff, broken or wrong, even if they do not say "pose".
---

# Posing characters like people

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
- **Start from the shoulder.** Aim the upper arm, then the forearm, then the hand. Do not drag the hand to a target (IK) and accept what the elbow does: that is what put a forearm through a farmer's cheek in the first 0.6 thumbnail.
- **Nothing passes through anything.** These farmers have huge heads and short arms: they cannot hold their cheeks or touch the top of their head. Hands go beside the head instead.
- **Never dead straight, never mirrored.** A resting arm has a small bend with the hand slightly forward. Different arms look alive; identical ones look like a doll. Shock is the exception.
- **Hands carry on the line of the forearm.** A wrist bends about 70 degrees at most, and rarely does.
- **The head leads.** Eyes go first, then the head, then the body. Past about 70 degrees of head turn the shoulders turn too. A small tilt (5 to 10 degrees) reads as thinking or friendly.
- **Weight sits on a foot.** Standing people rest on one leg: that hip rises and that shoulder drops. The middle of the body stays over the feet, unless they are falling or walking.
- **Whole body, one feeling.** Shock leans back with the shoulders up. Guilt looks at you a little too calmly with the arms down. Pointing leans in.
- **Read it as a shadow.** Filled in black, the pose should still be clear, so keep the hands out from the body.

`pose.py` moves arms and head only. For legs, hips and leaning, use `aim()` on those bones, and check by eye.

**In a lit scene**, use `farmer()` from the `thumbnails` skill (`muckin.py`), which calls this script. `shocked()` and `check()` take the first head they find by name, so with several characters rename each one's parts before bringing in the next; `farmer()` does.

## Check

1. The script prints `pose is fine`, or `WRONG:` and what is wrong, and exits with 1. It knows elbows, wrists, the head's limits, and arms inside the head or body. Fix every one.
2. **Look at the picture**, at full size and small. The check knows joints, not acting: it cannot see a pose that is stiff or says the wrong thing.
3. Look at where the picture will be cropped. A hand cut off at the edge, or behind someone else, looks like a mistake.

## A new pose, or another model

Add a line to `ARMS`: where the upper arm, forearm and hand point, as (out from the body, forward, up). Then run it on a slim and a wide character (`Farmer` and `FarmerPop`).
Another model needs a T-pose, facing -Y, and its bone names in `BONES`. If it has no meshes ending in `head` and `body`, the script says it could not check for arms going through them.
For walking and other movement, or building a model, use the `blender-models` skill.
