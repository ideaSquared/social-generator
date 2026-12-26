"""The 0.5 and 0.6 devlogs' thumbnails, as an example. Copy it into the video's folder as thumbs3d.py, and change the scenes.
    blender -b --factory-startup -P muckin_example.py -- oops|delete|who|floats|before|after|words OUT.png [final]
A split is three pictures with the same start of the name, joined by split.py: P-before.png, P-after.png and P-words.png."""
import sys, pathlib
sys.path.insert(0, str(next(q for p in pathlib.Path(__file__).resolve().parents for q in (p, p / ".claude/skills/thumbnails") if (q / "muckin.py").exists())))
from muckin import *
shot, out = sys.argv[sys.argv.index("--") + 1:][:2]; final = sys.argv[-1] == "final"
COW, SHEEP, TRACTOR, HOUSE = A + "Art/Animals/Cow.fbx", A + "Art/Animals/Sheep.fbx", R + "Machines/Tractor.fbx", R + "Yard/Farmhouse.fbx"


def eye_level():
    """Standing in the field, the land stopping on the right: one hero close on one side, words above."""
    edge = (lambda y: 40) if shot == "floats" else (lambda y: .35 + .05 * (y + 4) + (3.2 if shot == "who" and y < -1 else 0))
    for y in range(-5, 34):
        for x in range(-30, 14):
            d = x - edge(y)
            if d < 0 or (d < 1.1 and rnd.random() < .4): block(x, y, deep=rnd.uniform(1.2, 2.6))
    if shot != "floats":
        for x in (3, 4):                                                                             # the cow has not noticed
            for y in (2, 3, 4): block(x, y, .1, deep=rnd.uniform(1, 2))
        bring(COW, (3.4, 2.9, .1), -38, 1.5); void()
    if shot == "oops":
        farmer((-.71, -4.05, .18), 15, look=(6, 5, 0))
        letters("OOPS", 3.95, (1.80, .2, 2.55), lambda i, n: ((7, .0, 1.08), (-5, .05, 1.0), (4, .03, 1.0), (-24, -.17, 1.0))[i])      # the S goes over the edge
    if shot == "who":
        farmer((-1.42, -2.75, .1), 16, look=(10, 4, 0)); farmer((0, -3.0, .1), 0, "FarmerPop", "relaxed", False, (0, -6, 0)); farmer((1.42, -2.75, .1), -16, "FarmerCurls", look=(-10, -4, 0))
        letters("WHO DID", 3.35, (-1.95, .2, 2.95), lambda i, n: ((3, -2, 2, 0, -3, 2, -2)[i], 0, 1)); letters("THIS?", 3.45, (1.88, .2, 2.72), lambda i, n: ((-4, 3, -2, 4, -9)[i], (0, .02, 0, .02, .05)[i], 1))
    if shot == "floats":
        farmer((.98, -3.95, .16), -17, look=(-6, -5, 0)); bring(TRACTOR, (-2.35, 5.0, .55), 52, .84, (-3, 2)); bpy.ops.mesh.primitive_plane_add(size=600, location=(0, 200, -.02)); bpy.context.object.data.materials.append(grass[0])
        letters("IT FLOATS?!", 5.35, (-.88, .2, 2.86), lambda i, n: (0, 0, .9) if i < 2 else ((5, -6, 4, -5, 7, -4, 6, -7)[i - 3], .02 + .028 * (i - 3) + (.05 if i % 2 else 0), 1), front=CREAM)      # drifting up; cream, because the tractor is gold
    if shot == "delete":
        white, red, x, z = glow("White", (.62, .58, .50), (1, .95, .86)), glow("Red", (.62, .012, .008), (1, .03, .02), .25), -.95, 2.42
        card(4.95, 2.6, x, .35, z, INK, .3, .34); card(4.7, 2.35, x, .2, z, white, .2, .24); title("Are you sure?", 3.9, (x, .06, z + .36), INK, .04, font=FONT)
        card(3.7, 1.18, x, .06, z - .42, INK, .2, .26); card(3.5, .98, x, -.08, z - .42, red, .2, .2); title("DELETE", 2.95, (x, -.22, z - .79), white, .06, font=FONT)
        for m, y, grow in ((INK, -.42, .06), (white, -.5, 0)): shape([(u * 1.1, v * 1.1) for u, v in CURSOR], x + 1.3, y, z - .55, m, .1, grow, .01)
    bring(HOUSE, (3.5 if shot == "floats" else -3.9, 26, 0), 6, .8); trees(((-9.4, 20, 1.9), (.2, 31, 2.2), (-9.6, 25, 2.4), (-9.5, 22, 2.2), (-12, 19, 2), (-11, 27, 2.6)))
    for _ in range(420): y = rnd.uniform(-3, 24); plant(rnd.choice(["Tuft 1", "Tuft 2", "Tuft 1", "Daisies", "Buttercups"]), rnd.uniform(-2 - .62 * (y + 7), min(edge(y) - .6, 2 + .62 * (y + 7))), y, 0, rnd.uniform(.6, 1.1))
    sky(); daylight(); camera((0, -7, 2.2), (.05, 0, 1.72), 32, focus={"delete": 7, "who": 4.2}.get(shot, 3.3), fstop=5.6)


def from_above():
    """One place twice, for a split: the camera is the same, so the cow is in the same spot in both halves."""
    keep = sorted((x, y) for x in (-1, 0, 1) for y in (-4, -3, -2, -1)); full = shot == "before"
    for x in range(-14, 15):
        for y in range(-10, 24):
            if full or (x, y) in keep: block(x, y, deep=rnd.uniform(1, 2.2))
    bring(COW, (.1, -2.4, 0), -38, 2.0)
    if full:
        bring(HOUSE, (-1.2, 6.6, 0), 10, .62); bring(TRACTOR, (3.1, .9, 0), -38, .95)
        for x, y, t in ((-3.5, -.6, 50), (-2.6, 1.0, 110), (-3.2, -4.0, 20)): bring(SHEEP, (x, y, 0), t, 1.7)
        trees(((-5.2, 3.4, 1.4), (4.4, 7.5, 1.8), (6, 5.5, 1.5), (-6.4, 7.5, 1.6), (5.2, 12, 1.8), (-5.5, 12, 1.8), (0, 14.5, 1.8), (-6.6, -1.6, 1.3), (6.4, -1, 1.3)))
    else:
        void(.8, (.21, .24, .33), (.105, .12, .18), -3.4)
        for x, y, z, t in ((-3.0, -.4, -1.2, (22, 18, 10)), (2.9, -1.0, -1.4, (25, -20, 5)), (3.3, -4.6, -1.5, (-20, 25, 15)), (-2.9, -4.4, -1.3, (15, -25, 40))): block(x, y, z, t, .8)
    for _ in range(520 if full else 26):
        a, b = rnd.choice(keep); x, y = (rnd.uniform(-8, 8), rnd.uniform(-7, 14)) if full else (a + rnd.uniform(-.4, .4), b + rnd.uniform(-.4, .4)); plant(rnd.choice(["Tuft 1", "Tuft 2", "Daisies", "Buttercups"]), x, y, 0, rnd.uniform(.7, 1.2))
    world((.62, .78, 1), .7); light("SUN", (9, 3, 9), 4.2, (1, .84, .6), .03); light("SUN", (-4, -9, 6), 1.4, (1, .95, .88), .2)
    camera((0, -16.5, 11.5), (0, .7, .4), 40).data.shift_x = .235 if full else -.235                  # puts the cow in the middle of its half


def words():
    """The lettering and the arrow alone, on nothing: they lie over both halves, the words in the emptier one."""
    letters("1 TINY", 2.75, (2.1, 0, 1.64), lambda i, n: ((-5, 0, 3, -3, 2, -4)[i], 0, 1.45 if i == 0 else 1)); letters("CHANGE", 3.3, (2.1, 0, .85), lambda i, n: ((3, -2, 2, -3, 2, -3)[i], 0, 1))
    for m, grow, y, deep in ((flat("Red", (.75, .015, .008)), 0, -.05, .12), (INK, .085, .14, .16)): shape(ARROW, -.12, y, -.62, m, deep, grow)
    world((1, 1, 1), .8); light("SUN", (-3, -6, 7), 2.2); k = camera((0, -12, .55), (0, 0, .45), 50); k.data.type = "ORTHO"; k.data.ortho_scale = 8; bpy.context.scene.render.film_transparent = True


{"before": from_above, "after": from_above, "words": words}.get(shot, eye_level)()
shoot(out, final)
