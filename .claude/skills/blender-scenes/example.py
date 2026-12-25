"""Eight people try every face on, in front of a barn wall. Copy this file to out/1-review/<name>/set.py and change it."""
import sys; from pathlib import Path
sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents if (p / "voice.py").is_file()) / ".claude/skills/blender-scenes"))
from scene import *

WHO = ["Farmhand", "Farmer", "FarmerBeard", "FarmerCurls", "FarmerPop", "FarmerBob", "Stockhand", "Hauler"]
SHOTS = {"faces": Shot(5, (-2.6, 2.6, 0, 4.6, -.5), push=0), "table": Shot(2, (-1.2, 1.2, .5, 2.3, -.9), side=8)}

def build(shot):
    if shot == "faces":
        room("pale boards", "white brick"); light("advert"); [box((0, 0, 1.1), (5.4, 1, 2.2), look("oak"))]; them = [Actor(n, ((k % 4 - 1.5) * 1.3, -.7 if k > 3 else 0, 0 if k > 3 else 2.2)) for k, n in enumerate(WHO)]
        def frame(t):
            for a in them: a.play("Idle_A", t); a.face(**{["none", "sad", "shocked", "smug", "suspicious"][min(4, int(t))]: 1})
        return frame
    room("dark boards"); drape(-8, 8, 1.5, 0, 6, look("red velvet"), .5, .09); light("press"); who = Actor("Farmer", (.6, -.6, 0), -6); cow = Actor("Cow", (-.6, -.2, .35), 8)
    box((0, -1.5, .78), (2.6, .6, .06), look("red gingham")); drape(-1.3, 1.3, -1.78, .3, .8, look("red gingham"), .19, .018); [box((x, y, .38), (.09, .09, .76), look("oak")) for x in (-1.2, 1.2) for y in (-1.3, -1.7)]
    press = crowd([("Hen", -.5, -3, 185, 1.3), ("Pig", .5, -3, 176, .7)])
    def frame(t): press(t); cow.play("Idle", t); who.play("Idle_A", t); k = ease(t, .8, 1); who.turn(yaw=-35 * k); who.face(suspicious=k)
    return frame

film(__file__, SHOTS, build)
