"""blender -b -P sheet.py -- OUT.png MESH [MESH ...]   Look at models before using them: each mesh, grey, scaled to fit, seen from front left, with sizes."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import *
out, *pats = sys.argv[sys.argv.index("--") + 1:]; start(); cols = 5; cols_ = [material(f"p{i}", colour=c) for i, c in enumerate(((.55, .55, .55), (.6, .25, .15), (.15, .35, .6), (.2, .5, .2), (.6, .5, .1)))]
for i, p in enumerate(pats):
    o = model(p, cols_); print("PART", i, os.path.basename(one(p))[:60], [round(x, 2) for x in o.dimensions], "parts", len(o.data.materials), "verts", len(o.data.vertices))
    s = 1.5 / max(o.dimensions); o.scale = (s,) * 3; o.location = (i % cols * 1.9, 0, -(i // cols) * 1.7); o.rotation_euler.z = .5
rows = (len(pats) + cols - 1) // cols; c = Vector(((cols - 1) * .95, 0, -(rows - 1) * .85)); world((.5, .5, .55), .8); light("SUN", (-3, -5, 6), 3)
k = camera(c + Vector((0, -30, 6)), c, 50); k.data.type = "ORTHO"; k.data.ortho_scale = 9.8; render(out, res=(1500, round(1500 * rows * 1.75 / 9.8)), samples=16)
