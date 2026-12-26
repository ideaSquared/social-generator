"""The Muck In world for thumbnails: the game's own models, land that can stop, muddy lettering, light and camera. Runs in Blender; muckin_example.py shows how it is used.
Game files are only read, and stay on this PC. Set MUCKIN_ART or THUMBNAIL_KIT if the folders move."""
import sys, os, math, random, importlib.util
from pathlib import Path
SKILL = Path(__file__).resolve().parent
sys.path.insert(0, os.environ.get("THUMBNAIL_KIT", "G:/ideasquared/tools/thumbnails"))          # kit.py: materials, lights, rendering
from kit import *
A = os.environ.get("MUCKIN_ART", "B:/GameDev/game-muck-in/Assets/MuckIn/"); R = A + "Game/Resources/Models/"; FONT = A + "Game/Resources/Fonts/Fredoka-SemiBold.ttf"
_s = importlib.util.spec_from_file_location("pose", SKILL.parent / "pose-characters" / "pose.py"); P = importlib.util.module_from_spec(_s); _s.loader.exec_module(P)
start(); rnd = random.Random(4); rad = math.radians


def bring(path, loc=(0, 0, 0), turn=0, scale=1., tip=(0, 0), only=None):
    old = set(bpy.data.objects); bpy.ops.import_scene.fbx(filepath=path); new = [o for o in bpy.data.objects if o not in old]
    if only:
        for o in [o for o in new if o.type == "MESH" and o.name.split(".")[0] != only]: new.remove(o); bpy.data.objects.remove(o)
        for o in new: o.location = (0, 0, 0)
    return hold(new, loc, turn, scale, tip)


def hold(new, loc, turn, scale=1., tip=(0, 0)):
    e = add("hold", None)
    for o in new:
        if not o.parent: o.parent = e
    e.location = loc; e.scale = (scale,) * 3; e.rotation_euler = (rad(tip[0]), rad(tip[1]), rad(turn)); return e


def farmer(loc, turn, name="Farmer", pose="shock", face=True, look=(0, 0, 0)):
    old = set(bpy.data.objects); bpy.ops.import_scene.fbx(filepath=A + f"Art/Made/Farmers/{name}.fbx"); new = lambda: [o for o in bpy.data.objects if o not in old]
    rig = next(o for o in new() if o.type == "ARMATURE")
    for m in {m for o in new() if o.type == "MESH" for m in o.data.materials if m}:
        for n in m.node_tree.nodes:
            if n.type == "BSDF_PRINCIPLED": n.inputs["Roughness"].default_value = .55
            if n.type == "TEX_IMAGE": n.interpolation = "Closest"; n.image = bpy.data.images.load(A + "Art/Made/Farmers/Farmers.png", check_existing=True)
    if face: P.shocked(rig)
    for side, s in (("l", 1), ("r", -1)):
        for bones, (x, f, up) in zip((("upper",), ("fore",), ("wrist", "hand")), P.ARMS[pose]):
            for b in bones: P.aim(rig, P.BONES[b] + side, (s * x, -f, up))
    P.turn_head(rig, *look); print("POSE", P.check(rig, *look) or "fine")
    done = new()
    for o in done: o.name = "done " + o.name + " done"          # pose.py finds the head by its name, so hide this one from it before the next farmer
    return hold(done, loc, turn)


grass = [material(f"grass{i}", colour=c, rough=(.9, .9)) for i, c in enumerate(((.13, .36, .03),) * 3)]
soil = [material(f"soil{i}", colour=c, rough=(1, 1)) for i, c in enumerate(((.30, .14, .055), (.24, .11, .045)))]


def slab(h, top, mat):
    """a square of land with soft edges, made once and shared"""
    import bmesh
    b = bmesh.new(); bmesh.ops.create_cube(b, size=1); bmesh.ops.scale(b, vec=(1, 1, h), verts=b.verts); bmesh.ops.translate(b, vec=(0, 0, top - h / 2), verts=b.verts)
    m = bpy.data.meshes.new("slab"); b.to_mesh(m); b.free(); m.materials.append(mat); return m


turf = [slab(.22, 0, m) for m in grass]; earth = [slab(1.5, -.2, m) for m in soil]


def block(x, y, z=0, tip=(0, 0, 0), deep=1.6):
    """one square of land: turf on soil, top at z"""
    for me, k in ((rnd.choice(turf), 1), (rnd.choice(earth), deep / 1.5)): o = add("block", me); o.location = (x, y, z); o.rotation_euler = [rad(t) for t in tip]; o.scale.z = k


def void(checker=.62, light_=(.80, .82, .86), dark=(.22, .24, .30), low=-3.2):
    """The grey checks that mean "nothing here". Dark ones behind a white cow, or words."""
    bpy.ops.mesh.primitive_plane_add(size=600, location=(0, 200, low)); m = material("void", rough=(1, 1)); bpy.context.object.data.materials.append(m); t = m.node_tree
    c, x = t.nodes.new("ShaderNodeTexCoord"), t.nodes.new("ShaderNodeTexChecker"); x.inputs["Scale"].default_value = checker; x.inputs[1].default_value, x.inputs[2].default_value = (*light_, 1), (*dark, 1)
    t.links.new(c.outputs["Object"], x.inputs[0]); t.links.new(x.outputs[0], t.nodes["Principled BSDF"].inputs["Base Color"])


_wild = {}
def plant(kind, x, y, z=0, s=1.):
    """Tuft 1, Tuft 2, Tuft 3, Daisies, Buttercups, Clover, Bush, Gorse, Log, Rock 1 ... from the game's WildPieces"""
    if not _wild:
        old = set(bpy.data.objects); bpy.ops.import_scene.fbx(filepath=A + "Art/Made/Map/WildPieces.fbx"); bpy.context.view_layer.update()
        for o in [o for o in bpy.data.objects if o not in old and o.type == "MESH"]: _wild[o.name.split(".")[0]] = (o.data, o.matrix_world.to_3x3().to_4x4()); o.hide_render = True
    me, turn = _wild[kind]; add(kind, me).matrix_world = Matrix.Translation((x, y, z)) @ Matrix.Rotation(rnd.uniform(0, 6), 4, "Z") @ Matrix.Scale(s, 4) @ turn


def trees(spots):
    for i, (x, y, s) in enumerate(spots): bring(A + f"Art/QuaterniusNature/CommonTree_{i % 5 + 1}.fbx", (x, y, 0), i * 70, s)


def flat(name, colour, rough=.8): m = material(name, colour=colour, rough=(rough, rough)); m.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = .1; return m


def muddy(name, top, low, mud=.15):
    """letter faces: a colour that warms towards the bottom, standing in mud with a ragged splashed edge"""
    m = material(name, rough=(.6, .6), glow=.46); t = m.node_tree; L = t.links.new; N = lambda k: t.nodes.new("ShaderNode" + k); b = t.nodes["Principled BSDF"]; b.inputs["Specular IOR Level"].default_value = .25
    c, x, g, i, n, d, e, mix = N("TexCoord"), N("SeparateXYZ"), N("ValToRGB"), N("ObjectInfo"), N("TexNoise"), N("Math"), N("ValToRGB"), N("Mix")
    L(c.outputs["Object"], x.inputs[0]); L(x.outputs[1], g.inputs[0]); q = g.color_ramp.elements; q[0].position, q[1].position = .12, .62; q[0].color, q[1].color = (*low, 1), (*top, 1)
    n.noise_dimensions = "4D"; n.inputs["Scale"].default_value = 7; n.inputs["Detail"].default_value = 1; L(c.outputs["Object"], n.inputs["Vector"]); r_ = N("Math"); r_.operation = "MULTIPLY"; r_.inputs[1].default_value = 40; L(i.outputs["Random"], r_.inputs[0]); L(r_.outputs[0], n.inputs["W"])
    d.operation = "MULTIPLY_ADD"; d.inputs[1].default_value = -.27; L(n.outputs[0], d.inputs[0]); L(x.outputs[1], d.inputs[2])                      # height less noise: mud where it is low
    q = e.color_ramp.elements; q[0].position, q[1].position = max(0, mud - .15 - .004), mud - .15 + .012; h = N("Math"); h.operation = "ADD"; h.inputs[1].default_value = .06; L(d.outputs[0], h.inputs[0]); L(h.outputs[0], e.inputs[0])
    mix.data_type = "RGBA"; mix.inputs[6].default_value = (.055, .019, .005, 1); L(e.outputs[0], mix.inputs[0]); L(g.outputs[0], mix.inputs[7])
    for k in ("Base Color", "Emission Color"): L(mix.outputs[2], b.inputs[k])
    return m


GOLD = muddy("Gold", (.80, .47, .0), (.85, .20, .0)); CREAM = muddy("Cream", (.80, .74, .62), (.80, .62, .38)); INK = flat("Ink", (.012, .0045, .0015))


def letters(text, width, loc, act=lambda i, n: (0, 0, 1), tight=.95, face=0, front=None):
    """A word as separate letters, spaced by the font's own kerning. act gives each letter (tilt in degrees, lift, size); width in metres, bottom middle at loc."""
    def glyph(body, off=0, deep=.1, round_=.03):
        c = bpy.data.curves.new(body, "FONT"); c.body = body; c.font = bpy.data.fonts.load(FONT, check_existing=True); c.extrude = deep; c.bevel_depth = round_; c.bevel_resolution = 4; c.offset = off; o = add(body, c); bpy.context.view_layer.update(); return o
    def span(body): o = glyph(body, 0, 0, 0); v = [p[0] for p in o.bound_box]; bpy.data.objects.remove(o); return min(v), max(v)
    spots = []; at = 0; n = len(text)
    for i, ch in enumerate(text):
        if ch == " ": at += .30; continue
        lo, hi = span(ch); size = act(i, n)[2]
        if spots and text[i - 1] != " ": pair = span(text[i - 1:i + 1]); a0 = span(text[i - 1]); gap = (pair[1] - pair[0]) - (a0[1] - a0[0]) - (hi - lo); at += (gap + .10) * tight
        spots.append((i, ch, lo, at, size)); at += (hi - lo) * size
    k = width / at; frame = Matrix.Translation(loc) @ Matrix.Rotation(rad(face), 4, "Z") @ Matrix.Rotation(rad(90), 4, "X") @ Matrix.Scale(k, 4) @ Matrix.Translation((-at / 2, 0, 0))
    for i, ch, lo, x, size in spots:
        tilt, lift, _ = act(i, n); wide = span(ch); mid = Vector(((wide[1] - wide[0]) / 2 * size, .33 * size, 0))
        spin = Matrix.Translation(Vector((x, lift, 0)) + mid) @ Matrix.Rotation(rad(tilt), 4, "Z") @ Matrix.Translation(-mid) @ Matrix.Scale(size, 4) @ Matrix.Translation((-lo, 0, 0))
        for mat, off, deep, rnd_, back in ((front or GOLD, .010, .05, .035, 0), (INK, .088, .06, .012, -.15)):
            o = glyph(ch, off, deep, rnd_); o.data.materials.append(mat); o.matrix_world = frame @ Matrix.Translation((0, 0, back)) @ spin


def shape(pts, x, y, z, mat, deep, grow=0, bevel=.02):
    """a flat outline (points anticlockwise) as a solid facing the camera: panels, arrows, cursors"""
    c = bpy.data.curves.new("shape", "CURVE"); c.dimensions = "2D"; c.fill_mode = "BOTH"; c.extrude = deep / 2; c.bevel_depth = bevel; c.offset = grow; q = c.splines.new("POLY"); q.use_cyclic_u = True; q.points.add(len(pts) - 1)
    for p, (u, v) in zip(q.points, pts): p.co = (u, v, 0, 1)
    o = add("shape", c); o.location = (x, y, z); o.rotation_euler.x = rad(90); c.materials.append(mat); return o


def card(w, h, x, y, z, mat, deep, corner=.2):
    """a rounded box facing the camera, middle at x, z"""
    pts = [(a * (w / 2 - corner) + corner * math.cos(rad(t + k * 11.25)), b * (h / 2 - corner) + corner * math.sin(rad(t + k * 11.25))) for a, b, t in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)) for k in range(9)]
    return shape(pts, x, y, z, mat, deep)


ARROW = [(-.72, -.16), (.08, -.16), (.08, -.42), (.72, 0), (.08, .42), (.08, .16), (-.72, .16)]
CURSOR = [(.82, -.68), (.47, -.70), (.64, -1.10), (.45, -1.18), (.27, -.77), (0, -1.0), (0, 0)]


def glow(name, colour, light_, much=.38):
    m = material(name, colour=colour, rough=(.6, .6), glow=much); m.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (*light_, 1); return m


def sky():
    w = world((1, 1, 1), 1); t = w.node_tree; tc, sx, rp = (t.nodes.new("ShaderNode" + k) for k in ("TexCoord", "SeparateXYZ", "ValToRGB")); b = t.nodes["Background"]
    t.links.new(tc.outputs["Generated"], sx.inputs[0]); mr = t.nodes.new("ShaderNodeMapRange"); mr.inputs[1].default_value, mr.inputs[2].default_value = -.35, .4; t.links.new(sx.outputs[2], mr.inputs[0]); t.links.new(mr.outputs[0], rp.inputs[0]); t.links.new(rp.outputs[0], b.inputs[0])
    e = rp.color_ramp.elements; e[0].color = (.012, .02, .07, 1); e[1].color = (.02, .16, .62, 1)
    for p, c in ((.28, (.03, .07, .22, 1)), (.44, (.45, .55, .62, 1)), (.50, (.75, .80, .85, 1)), (.66, (.05, .28, .78, 1))): e.new(p).color = c
    b.inputs[1].default_value = .75


def daylight():
    """warm low sun from behind, soft light on the faces and on whatever stands at the right"""
    light("SUN", (9, 9, 7), 5.5, (1, .68, .36), .03); light("AREA", (-3.6, -7.2, 3.4), 210, (1, .93, .85), 2, (-1, -3.5, 1.4)); light("AREA", (.8, -1.6, 2.6), 130, (1, .5, .2), 1, (-1, -3.5, 1.5))
    light("SUN", (-4, -9, 6), 1.5, (1, .95, .88), .2); light("AREA", (2.2, -1.2, 2.6), 90, (1, .96, .9), 1.5, (3.4, 2.7, .9))


def shoot(path, final=False):
    def plain(*_): v = bpy.context.scene.view_settings; v.view_transform = "Standard"; v.look = "Medium High Contrast"; v.exposure = 0     # AgX washes out cartoon colours
    bpy.app.handlers.render_pre.append(plain); render(path, final, look="None")
