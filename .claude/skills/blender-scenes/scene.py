"""Parts for a filmed scene in Blender: surfaces, building pieces, actors from the game, faces, lights, framing, rendering.
A video's own set.py says only what is its own. example.py is a whole one. Run it with film.sh, or:
    blender -b --factory-startup -P set.py -- <shot,shot|all> [still times, 0.5,1.2]
Units are metres. Actors face -y, towards the camera. Up is z. Everything of the game is only ever read."""
import hashlib, math, os, random, subprocess, sys, time
from pathlib import Path
import bpy, bmesh
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector as V

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "voice.py").is_file())
GAME = Path("B:/GameDev/game-muck-in/Assets/MuckIn"); ART = GAME / "Art"; FARMERS = ART / "Made/Farmers"; HATS = GAME / "Game/Resources/Models/Hats"; CLIPS = ART / "KayKitCharacterAnimations"
FPS, W, H = 60, 1080, 1920        # tall only: these are shorts
TOP, BOTTOM = .10, .64            # captions and the apps' buttons cover the rest

def ease(t, a, b): t = min(1, max(0, (t - a) / (b - a))); return t * t * (3 - 2 * t)       # 0 before a, 1 after b, smooth between
def settle(t, at, speed=34, fall=9): return math.sin((t - at) * speed) * math.exp(-(t - at) * fall) if t > at else 0      # the wobble of something that has just landed
def bursts(t, seed, every=.8, length=.09):
    """Press cameras: 0, and now and then 1 falling back to 0. Never more than 3 flashes in any second, all lamps together: more can give somebody a seizure."""
    assert every >= .7, "too many flashes a second"
    r = random.Random(seed); f = 0
    for k in range(int(t / every) + 2):
        at = k * every + r.random() * every * .4
        if 0 <= t - at < length: f = max(f, 1 - (t - at) / length)
    return f

# ---- surfaces
def plain(name, rgb, rough=.6, metal=0, glow=0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    if glow: b.inputs["Emission Color"].default_value = (*rgb, 1); b.inputs["Emission Strength"].default_value = glow
    return m
def brass(): return plain("brass", (.75, .5, .16), .35, 1)
def paper(): return plain("paper", (.74, .72, .67), .9)       # plain white is burnt out by the lamps
def ink(): return plain("ink", (.006, .006, .01), .95)

LOOKS = {     # name: (kind, dark, light, roughness, size, bump). Close pairs of colours: strong ones look blotchy
    "oak": ("wood", (.09, .035, .012), (.33, .16, .065), .55, 1, .3), "pine": ("wood", (.36, .2, .09), (.62, .41, .21), .6, 1, .3), "barn red": ("wood", (.16, .02, .012), (.3, .045, .03), .75, 1, .4),
    "dark boards": ("boards", (.05, .022, .01), (.1, .048, .022), .42, 1, .6), "pale boards": ("boards", (.2, .15, .1), (.3, .23, .16), .6, 1, .6),
    "white brick": ("brick", (.4, .4, .36), (.5, .49, .44), .85, 1, .7), "red brick": ("brick", (.2, .055, .032), (.33, .1, .06), .9, 1, .8), "tiles": ("tiles", (.62, .68, .68), (.7, .75, .75), .2, 1, .4),
    "blue velvet": ("velvet", (.013, .05, .19), (.018, .068, .24), .85, 1.5, .25), "red velvet": ("velvet", (.16, .008, .01), (.22, .014, .016), .85, 1.5, .25), "green cloth": ("cloth", (.022, .078, .048), (.03, .098, .06), .9, 1, .3),
    "white cloth": ("cloth", (.62, .61, .57), (.72, .71, .67), .9, 1, .3), "red gingham": ("gingham", (.5, .022, .02), (.82, .78, .7), .8, 1, .4), "plaster": ("plaster", (.45, .43, .38), (.54, .52, .46), .9, 1, .4),
    "steel": ("metal", (.38, .4, .42), (.55, .57, .6), .32, 1, .15)}

def look(name):
    """A material that has a real surface. LOOKS has the names: add yours there."""
    if name in bpy.data.materials: return bpy.data.materials[name]
    kind, dark, light, rough, size, bump = LOOKS[name]; m = plain(name, light, rough, kind == "metal"); t = m.node_tree; bs = t.nodes["Principled BSDF"]; link = t.links.new
    def node(k, **v):
        n = t.nodes.new("ShaderNode" + k)
        for a, b in v.items(): setattr(n, a, b)
        return n
    co = node("TexCoord").outputs["Object"]
    def at(scale=(1, 1, 1), turn=(0, 0, 0)): n = node("Mapping"); link(co, n.inputs[0]); n.inputs["Scale"].default_value = [s / size for s in scale]; n.inputs["Rotation"].default_value = turn; return n.outputs[0]
    def noise(vec, scale, detail=6, r=.6):
        n = node("TexNoise"); link(vec, n.inputs["Vector"])
        for k, v in (("Scale", scale), ("Detail", detail), ("Roughness", r)): n.inputs[k].default_value = v
        return n.outputs[0]
    def sum_(op, a, b=0.0):
        n = node("Math", operation=op)
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: link(v, n.inputs[i])
        return n.outputs[0]
    def ramp(fac, lo, hi):
        n = node("ValToRGB"); a, b = n.color_ramp.elements; a.color, b.color = (*dark, 1), (*light, 1); a.position, b.position = lo, hi; link(fac, n.inputs[0]); return n.outputs[0]
    def bricks(width, high, gap, gap_colour, turn=(0, 0, 0)):
        n = node("TexBrick"); link(at(turn=turn), n.inputs["Vector"]); n.offset = .5
        for k, v in (("Scale", 1), ("Brick Width", width), ("Row Height", high), ("Mortar Size", gap), ("Mortar Smooth", .3), ("Color1", (*dark, 1)), ("Color2", (*light, 1)), ("Mortar", (*[c * gap_colour for c in dark], 1))): n.inputs[k].default_value = v
        return n
    upright = (-math.pi / 2, 0, 0)
    if kind == "wood": height = noise(at((.7, 9, 9)), 2.2, 9, .68); colour = ramp(height, .34, .68)                # the grain runs along the piece's own x
    elif kind == "boards":
        g = noise(at((.7, 9, 9)), 2.2, 9, .68); b = bricks(2.4, .22, .006, .25); mix = node("Mix", data_type="RGBA", blend_type="OVERLAY"); mix.inputs[0].default_value = .8
        link(b.outputs["Color"], mix.inputs[6]); link(ramp(g, .34, .68), mix.inputs[7]); colour = mix.outputs[2]; height = sum_("SUBTRACT", sum_("MULTIPLY", g, .3), b.outputs["Fac"])
    elif kind == "brick": b = bricks(.44, .15, .012, .7, upright); colour = b.outputs["Color"]; height = sum_("SUBTRACT", sum_("MULTIPLY", noise(at(), 14), .5), b.outputs["Fac"])
    elif kind == "tiles": b = bricks(.3, .3, .01, .6, upright); b.offset = 0; colour = b.outputs["Color"]; height = sum_("MULTIPLY", b.outputs["Fac"], -1)
    elif kind == "gingham":
        xyz = node("SeparateXYZ"); link(at(), xyz.inputs[0]); st = [sum_("GREATER_THAN", sum_("FRACT", sum_("MULTIPLY", v, 6)), .5) for v in (xyz.outputs[0], sum_("ADD", xyz.outputs[1], xyz.outputs[2]))]
        colour = ramp(sum_("MULTIPLY", sum_("ADD", *st), .5), 0, 1); height = noise(at(), 45)
    elif kind == "metal": height = noise(at((1, 30, 30)), 4, 5); colour = ramp(height, .3, .7)                      # brushed
    else: colour = ramp(noise(at(), 5, 4), .3, .7); height = noise(at(), 45 if kind != "plaster" else 12)           # never draw threads: they shimmer when the camera moves
    if kind in ("cloth", "velvet", "gingham"): bs.inputs["Sheen Weight"].default_value = .6 if kind == "velvet" else .25; bs.inputs["Sheen Roughness"].default_value = .4
    bp = node("Bump"); bp.inputs["Strength"].default_value = bump; bp.inputs["Distance"].default_value = .01 if kind in ("boards", "brick", "tiles") else .003
    link(colour, bs.inputs["Base Color"]); link(height, bp.inputs["Height"]); link(bp.outputs[0], bs.inputs["Normal"]); return m

# ---- building pieces. m is a material: look("oak"), plain(...)
def put(name, data, at=(0, 0, 0), parent=None):
    o = bpy.data.objects.new(name, data); bpy.context.collection.objects.link(o); o.location = at; o.parent = parent; return o
def empty(at=(0, 0, 0), parent=None): return put("e", None, at, parent)
def box(at, size, m, bevel=.01, parent=None):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1); bmesh.ops.scale(bm, vec=size, verts=bm.verts); me = bpy.data.meshes.new("box"); bm.to_mesh(me); bm.free(); me.materials.append(m); o = put("box", me, at, parent)
    if bevel: b = o.modifiers.new("b", "BEVEL"); b.width = bevel; b.segments = 3
    return o
def rod(a, b, r, m, parent=None, sides=24):
    a, b = V(a), V(b); bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=sides, radius1=r, radius2=r, depth=(b - a).length)
    for f in bm.faces: f.smooth = len(f.verts) == 4
    me = bpy.data.meshes.new("rod"); bm.to_mesh(me); bm.free(); me.materials.append(m); o = put("rod", me, (a + b) / 2, parent); o.rotation_euler = (b - a).to_track_quat("Z", "Y").to_euler(); return o
def ball(at, r, m, parent=None, squash=(1, 1, 1)):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=r)
    for f in bm.faces: f.smooth = True
    me = bpy.data.meshes.new("ball"); bm.to_mesh(me); bm.free(); me.materials.append(m); o = put("ball", me, at, parent); o.scale = squash; return o
def words(s, at, size, m, turn=(90, 0, 0), parent=None):
    c = bpy.data.curves.new(s, "FONT"); c.body = s; c.size = size; c.align_x = c.align_y = "CENTER"; c.extrude = .002; c.font = bpy.data.fonts.load(str(ROOT / "fonts/inter-tight-latin-700-normal.woff2"), check_existing=True)
    c.materials.append(m); o = put(s, c, at, parent); o.rotation_euler = [math.radians(a) for a in turn]; return o
def picture(path, w, h, at=(0, 0, 0), turn=(0, 0, 0), parent=None, dim=.85, rough=.85):
    """A flat picture, such as a sign or a photo drawn with Pillow. See-through parts stay so. It faces the camera. dim: white paper is burnt out by the lamps at 1."""
    me = bpy.data.meshes.new("picture"); me.from_pydata([(-w / 2, 0, -h / 2), (w / 2, 0, -h / 2), (w / 2, 0, h / 2), (-w / 2, 0, h / 2)], [], [(0, 1, 2, 3)])
    for l, c in zip(me.uv_layers.new().data, ((0, 0), (1, 0), (1, 1), (0, 1))): l.uv = c
    m = plain(Path(path).stem, (1, 1, 1), rough); t = m.node_tree; b = t.nodes["Principled BSDF"]; im = t.nodes.new("ShaderNodeTexImage"); im.image = bpy.data.images.load(str(path), check_existing=True)
    mx = t.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs[0].default_value = 1; mx.inputs[7].default_value = (dim, dim, dim, 1)
    t.links.new(im.outputs[0], mx.inputs[6]); t.links.new(mx.outputs[2], b.inputs["Base Color"]); t.links.new(im.outputs[1], b.inputs["Alpha"]); me.materials.append(m); o = put("picture", me, at, parent); o.rotation_euler = [math.radians(a) for a in turn]; return o
def fur(at, r, m, seconds, mouth=None, puffs=(), long=.45, strands=5000, thick=.02, squash=1.15, bend=.05, seed=2):
    """A ball of real fur: Blender's own hair physics (the Hair Dynamics node), worked out here once and then only played. It hangs still, and moves for a reason:
    puffs = [(when, how strong, how many seconds)], each a breath from mouth, a point in the world. Gives back play(t). at is where it stands in the world and stays."""
    import numpy as np
    sc = bpy.context.scene; sc.render.fps = FPS; rr = np.random.default_rng(seed); at = V(at); P, before = 9, 120          # points in a strand; frames to come to rest in
    bm = bmesh.new(); bm.loops.layers.uv.new("UVMap"); bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=r * .8, calc_uvs=True); bm.transform(Matrix.Diagonal((1, 1, squash, 1))); me = bpy.data.meshes.new("skin"); bm.to_mesh(me); bm.free(); me.materials.append(m); skin = put("skin", me, at); layer = me.uv_layers[0]
    # the groom: strands stand up from the skin, lie over a little, and their tips gather in tufts
    k = np.arange(strands); z = 1 - 2 * (k + .5) / strands; a = k * 2.39996; q = np.sqrt(1 - z * z); d = np.stack((q * np.cos(a), q * np.sin(a), z), 1); root, uv = np.zeros((strands, 3)), np.zeros((strands, 2)); me.calc_loop_triangles()
    from mathutils.bvhtree import BVHTree; from mathutils.interpolate import poly_3d_calc
    tree = BVHTree.FromPolygons([v.co for v in me.vertices], [p.vertices for p in me.polygons])
    for i in range(strands):
        hit, normal, face, _ = tree.ray_cast(V((0, 0, 0)), V(d[i] * (1, 1, squash))); w = poly_3d_calc([me.vertices[v].co for v in me.polygons[face].vertices], hit); root[i] = hit; uv[i] = sum((V(layer.data[l].uv) * x for l, x in zip(me.polygons[face].loop_indices, w)), V((0, 0)))
    L = r * long * rr.uniform(.8, 1.15, strands); tufts = rr.choice(strands, strands // 14, False); mine = tufts[np.argmax(d @ d[tufts].T, 1)]; lay = rr.normal(0, .16, (strands, 3)); lay[:, 2] -= .35; f = np.linspace(0, 1, P)[None, :, None]
    co = root[:, None] + d[:, None] * (L[:, None, None] * f) + lay[:, None] * (L[:, None, None] * f ** 2); tip = co[mine]; co = co + (tip - co) * .45 * f ** 1.5
    def curves(name):
        c = bpy.data.hair_curves.new(name); c.add_curves([P] * strands); c.attributes["position"].data.foreach_set("vector", co.astype("f").ravel()); c.materials.append(m)
        c.attributes.new("radius", "FLOAT", "POINT").data.foreach_set("value", np.tile(r * thick * (1 - .9 * f[0, :, 0] ** 1.5), strands).astype("f")); return c
    c = curves("groom"); c.surface = skin; c.surface_uv_map = layer.name; c.attributes.new("surface_uv_coordinate", "FLOAT2", "CURVE").data.foreach_set("vector", uv.astype("f").ravel()); hair = put("groom", c, at)
    with bpy.data.libraries.load(str(Path(bpy.utils.system_resource("DATAFILES")) / "assets/nodes/geometry_nodes_dynamics_assets.blend")) as (_, b): b.node_groups = ["Hair Dynamics", "Custom Force"]
    g = bpy.data.node_groups.new("fur", "GeometryNodeTree"); g.is_modifier = True; g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry"); g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry"); new, link = g.nodes.new, g.links.new
    def group(name): n = new("GeometryNodeGroup"); n.node_tree = bpy.data.node_groups[name]; return n
    def maths(op, a, b, kind="Vector"):
        n = new(f"ShaderNode{kind}Math"); n.operation = op
        for i, x in enumerate((a, b)): link(x, n.inputs[3 if op == "SCALE" and i else i]) if hasattr(x, "links") else setattr(n.inputs[3 if op == "SCALE" and i else i], "default_value", x)
        return n.outputs["Value" if kind == "" else "Vector"]
    solve, push = group("Hair Dynamics"), group("Custom Force"); way = new("GeometryNodeInputPosition").outputs[0]; blow = new("ShaderNodeValue"); clock = new("GeometryNodeInputSceneTime"); uneven = new("ShaderNodeTexNoise"); uneven.noise_dimensions = "4D"; uneven.inputs["Scale"].default_value = 1.6 / r
    away = V(at) - V(mouth or (at.x, at.y - 1, at.z)); ahead = away.normalized(); link(maths("MULTIPLY", clock.outputs["Seconds"], 5.0, ""), uneven.inputs["W"]); link(way, uneven.inputs["Vector"])
    near = new("ShaderNodeVectorMath"); near.operation = "DOT_PRODUCT"; link(maths("SUBTRACT", way, at), near.inputs[0]); near.inputs[1].default_value = -ahead / r          # 1 on the side that faces the mouth, 0 in the middle, less than 0 in its lee
    face = new("ShaderNodeMapRange"); link(near.outputs["Value"], face.inputs["Value"]); face.inputs["From Min"].default_value = -.5; face.inputs["From Max"].default_value = 1; much = maths("MULTIPLY", maths("MULTIPLY", face.outputs[0], blow.outputs[0], ""), uneven.outputs[0], "")
    link(maths("SCALE", ahead, much), push.inputs["Force"]); link(new("NodeGroupInput").outputs[0], solve.inputs["Hair"]); link(push.outputs[0], solve.inputs["Effectors"]); link(solve.outputs["Hair"], new("NodeGroupOutput").inputs[0])
    for name, x in (("Mode", "Physics (Experimental)"), ("Bendiness", bend), ("Root Bendiness", bend), ("Linear", 12.0), ("Angular", 12.0), ("Substeps", 6)): solve.inputs[name].default_value = x
    n = round(seconds * FPS) + 1
    for i in range(-before, n): blow.outputs[0].default_value = sum(p * math.sin(math.pi * min(1, max(0, (i / FPS - t0) / s)) ** .6) for t0, p, s in puffs); blow.outputs[0].keyframe_insert("default_value", frame=i + before + 1)
    hair.modifiers.new("fur", "NODES").node_group = g; sc.frame_start, sc.frame_end = 1, n + before + 1; film_ = np.zeros((n, strands * P * 3), "f"); began = time.time()
    for i in range(-before, n):
        sc.frame_set(i + before + 1)
        if i >= 0: hair.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.attributes["position"].data.foreach_get("vector", film_[i])
    move = np.linalg.norm((film_ - film_[0]).reshape(n, -1, P, 3)[:, :, -1], axis=2); print(f"fur: {strands} strands, {n} frames in {time.time() - began:.0f} s. Sag {np.linalg.norm(film_[0].reshape(-1, P, 3)[:, -1] - co[:, -1], axis=1).mean() / L.mean():.2f} of a strand. Tips move at most {move.max() / L.mean():.2f}, on average", " ".join(f"{x / L.mean():.2f}" for x in move.mean(1)[::12]), flush=True)
    bpy.data.objects.remove(hair); sc.frame_set(1); shown = curves("fur"); put("fur", shown, at); sc.render.hair_type = "CYLINDER" if "CYLINDER" in {e.identifier for e in sc.render.bl_rna.properties["hair_type"].enum_items} else "STRIP"
    def play(t): shown.attributes["position"].data.foreach_set("vector", film_[min(n - 1, max(0, round(t * FPS)))]); shown.update_tag()
    play(0); return play
def drape(x0, x1, y, z0, z1, m, fold=.11, deep=.022, hem=1.0, parent=None):
    """Cloth hanging in pleats along x: a table skirt, or a stage curtain with fold=.5, deep=.09. The folds are fuller at the hem."""
    bm = bmesh.new(); n = int((x1 - x0) / fold * 12); rows = []
    for j in range(7):
        k = j / 6; d = deep * (1 - .65 * hem * (1 - k)); rows.append([bm.verts.new((x0 + (x1 - x0) * i / n, y - d * (1 + math.sin(i / 12 * math.tau + .8 * math.sin(i * .05)) + .4 * math.sin(i * .19)), z1 + (z0 - z1) * k)) for i in range(n + 1)])
    for a, b in zip(rows, rows[1:]):
        for i in range(n): bm.faces.new((a[i], b[i], b[i + 1], a[i + 1])).smooth = True
    me = bpy.data.meshes.new("drape"); bm.to_mesh(me); bm.free(); me.materials.append(m); return put("drape", me, (0, 0, 0), parent)
def room(floor="dark boards", wall=None, back=1.5, sky=(.35, .45, .7), fill=.1):
    """A floor, a back wall (a look, or None for your own), and the little light that comes from everywhere."""
    w = bpy.context.scene.world = bpy.data.worlds.new("w"); w.use_nodes = True; bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (*sky, 1); bg.inputs[1].default_value = fill
    if floor: box((0, -4, -.05), (90, 24, .1), look(floor), 0)
    if wall: box((0, back + .05, 4), (90, .1, 8), look(wall), 0)

# ---- actors
_kit, _cast = {}, []
_checks = []          # more checks for stills, from other scripts: each is called as check(name, t)
def _load(path):
    had = set(bpy.data.objects); acts = set(bpy.data.actions); bpy.ops.import_scene.fbx(filepath=str(path)); new = [o for o in bpy.data.objects if o not in had]
    for o in new:
        if o.animation_data: o.animation_data_clear()
    return new, {a.name.split("|")[-1].split(".")[0]: a for a in bpy.data.actions if a not in acts}
def _curves(action):
    if action.name not in _kit:
        out = _kit[action.name] = {}
        for c in (c for l in action.layers for s in l.strips for b in s.channelbags for c in b.fcurves):
            if c.data_path.startswith("pose.bones"): out.setdefault((c.data_path.split('"')[1], c.data_path.split(".")[-1]), {})[c.array_index] = c
    return _kit[action.name]
def _people():
    """The clips every person can play: Idle_A, Idle_B, Walking_A, Interact, PickUp, Throw, Hit_A, Death_A, Working_A, Digging, Hammering, Fishing_Idle..."""
    if "people" not in _kit:
        _kit["people"] = {}
        for f in ("General", "MovementBasic", "Tools"):
            new, acts = _load(CLIPS / f"Rig_Medium_{f}.fbx"); _kit["people"].update(acts)
            for o in new: bpy.data.objects.remove(o)
    return _kit["people"]
class Actor:
    """'Cow', 'Sheep', 'Hen', 'Pig'..., or a person: 'Farmhand', 'Farmer', 'FarmerBeard', 'Stockhand'... turn 0 faces the camera."""
    def __init__(self, name, at=(0, 0, 0), turn=0, size=1):
        person = (FARMERS / f"{name}.fbx").is_file(); self.name, self.person = name, person; self.new, self.clips = _load((FARMERS if person else ART / "Animals") / f"{name}.fbx")
        self.rig = next(o for o in self.new if o.type == "ARMATURE"); self.root = empty(at); self.root.rotation_euler.z = math.radians(turn); self.root.scale = (size,) * 3; self.head = "head" if person else "Head"; self.faces = {}
        for o in self.new:
            if o.parent is None: o.parent = self.root
        if person:
            self.clips = _people()
            for m in {s.material for o in self.new if o.type == "MESH" for s in o.material_slots if s.material}:
                for n in m.node_tree.nodes:
                    if n.type == "TEX_IMAGE": n.interpolation = "Closest"; n.image = bpy.data.images.load(str(FARMERS / "Farmers.png"), check_existing=True)
                if m.name.startswith("Wellies"): m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.03, .09, .05, 1)
        bpy.context.view_layer.update(); _cast.append(self)
    def play(self, clip, t, loop=True, speed=1):
        """The clip as it is t seconds in. The game's clips are 30 frames a second. Call it before turn()."""
        act = self.clips[clip]; a, b = act.frame_range; f = a + t * 30 * speed; f = a + (f - a) % (b - a) if loop else min(max(f, a), b)
        for (bone, prop), cs in _curves(act).items():
            p = self.rig.pose.bones.get(bone)
            if not p: continue
            v = list(getattr(p, prop))
            for i, c in cs.items(): v[i] = c.evaluate(f)
            if prop == "rotation_quaternion": p.rotation_mode = "QUATERNION"
            setattr(p, prop, v)
    def turn(self, yaw=0, tilt=0, nod=0, bone=None):
        """On top of the clip. yaw + looks to the right of the picture, nod + looks down. A person's head stops near 70."""
        bpy.context.view_layer.update(); b = self.rig.pose.bones[bone or self.head]; w = self.rig.matrix_world; m = w @ b.matrix
        r = Matrix.Rotation(math.radians(yaw), 4, "Z") @ Matrix.Rotation(math.radians(tilt), 4, "Y") @ Matrix.Rotation(math.radians(nod), 4, "X")
        n = r @ m.to_3x3().to_4x4(); n.translation = m.translation; b.matrix = w.inverted() @ n; bpy.context.view_layer.update()
    def wear(self, objs, at, turn=(0, 0, 0), size=1, bone=None):
        """Fix things to a bone (the head) where it stands now, so they follow it. at is in the world. Pose the actor first."""
        e = empty(at); e.rotation_euler = [math.radians(a) for a in turn]; e.scale = (size,) * 3
        for o in objs:
            if o.parent not in objs: o.parent = e
        bpy.context.view_layer.update(); m = e.matrix_world.copy(); e.parent = self.rig; e.parent_type = "BONE"; e.parent_bone = bone or self.head; bpy.context.view_layer.update(); e.matrix_world = m; return e
    def hat(self, objs, size=.5, up=1.84, nod=-6, turn=0, back=0):
        """A hat that fits a person: down over the skull, with the hair tucked in under it. size .5 suits the game's hats (theirs are 1 across the opening), up is where the rim is on somebody of size 1.
        nod - tips it back. FlatCap and HardHat need turn=180, or the peak is at the back. objs: what to put on, its opening at 0, 0, 0."""
        bpy.context.view_layer.update(); root = self.root.matrix_world.copy(); rig = self.rig.matrix_world.copy()
        put_on = Matrix.Translation((0, back, up)) @ Matrix.Rotation(math.radians(nod), 4, "X") @ Matrix.Rotation(math.radians(turn), 4, "Z"); level = put_on.inverted(); skull, wide = V((0, -.03, 1.6)), V((.51, .53, .47))
        for o in self.new:
            part = o.name.split(".")[0].split("_")[-1]
            if part == "HairTop": o.hide_render = o.hide_viewport = True
            if part != "HairSides": continue
            there = root.inverted() @ o.matrix_world; home = there.inverted()
            for v in o.data.vertices:
                p = there @ v.co; d = p - skull; far = V(d[i] / wide[i] for i in range(3)).length; most = 1.02 + 1.2 * max(0, -(level @ p).z - .02)
                if far > most: v.co = home @ (skull + d * (most / far))
        b = self.rig.pose.bones[self.head]; moved = rig @ b.matrix @ b.bone.matrix_local.inverted() @ rig.inverted(); e = empty()
        for o in objs:
            if o.parent not in objs: o.parent = e
        e.parent = self.rig; e.parent_type = "BONE"; e.parent_bone = self.head; bpy.context.view_layer.update(); e.matrix_world = moved @ root @ put_on @ Matrix.Scale(size, 4); return e
    def aim(self, bone, way):
        """Points a bone this way, said as the actor sees it: -y is in front of them, x is their left (the picture's right when they face us)."""
        bpy.context.view_layer.update(); b = self.rig.pose.bones[bone]; w = self.rig.matrix_world; m = w @ b.matrix; want = self.root.matrix_world.to_quaternion() @ V(way).normalized()
        n = (w @ b.tail - w @ b.head).rotation_difference(want).to_matrix().to_4x4() @ m.to_3x3().to_4x4(); n.translation = m.translation; b.matrix = w.inverted() @ n
    def sit(self, seat, k=1.0):
        """Puts a person ON a seat, not in it: legs over the front, shins hanging clear of it. seat: the middle of the seat's front edge, at its top, in the world. Call it after play(), every frame.
        k 1 sits, 0 stands (the legs only: move root yourself on the way up). Gives back where root is when they sit."""
        size = self.root.scale.x; home = V(seat) + self.root.matrix_world.to_quaternion() @ V((0, .06 * size, -.4 * size))
        if k == 1: self.root.location = home
        for side, s in (("l", 1), ("r", -1)):
            for bone, up, down in (("upperleg.", (0, 0, -1), (s * .08, -1, .02)), ("lowerleg.", (0, .05, -1), (0, -.35, -1)), ("foot.", (0, -1, -.75), (0, -1, -.35))): self.aim(bone + side, V(up).normalized().lerp(V(down).normalized(), k))
        return home
    def face(self, **much):
        """face(sad=1), face(shocked=ease(t, 1, 1.15)): 0 to 1 each. People only. The game has no such faces: they are ours."""
        if not self.faces: self._faces()
        for k, key in self.faces.items(): key.value = much.get(k, 0)
    def _faces(self):
        h = next(o for o in self.new if o.name.split(".")[0].endswith("_Head")); me = h.data; h.shape_key_add(name="Basis"); par = list(range(len(me.vertices)))
        M = self.root.matrix_world.inverted() @ h.matrix_world; Mi = M.inverted()
        def top(a):
            while par[a] != a: par[a] = par[par[a]]; a = par[a]
            return a
        for e in me.edges: par[top(e.vertices[0])] = top(e.vertices[1])
        parts = {}
        for v in me.vertices: parts.setdefault(top(v.index), []).append(v.index)
        found = []                                         # what each loose piece of the head is, by where it sits
        for ids in parts.values():
            ps = [M @ me.vertices[i].co for i in ids]; c = sum(ps, V()) / len(ps)
            if len(ids) < 400 and c.y < -.3: found.append(("mouth" if abs(c.x) < .08 and c.z < 1.42 else "brow" if c.z > 1.69 and abs(c.x) > .08 else "eye" if c.z > 1.52 and abs(c.x) > .1 else "", ids, ps, c))
        print(self.name, "face:", ", ".join(sorted(k for k, *_ in found if k)))
        for name in ("sad", "shocked", "smug", "suspicious", "bliss"):
            key = self.faces[name] = h.shape_key_add(name=name, from_mix=False)
            for kind, ids, ps, c in found:
                side = 1 if c.x > 0 else -1; lo, hi = min(p.z for p in ps), max(p.z for p in ps); half = max(abs(p.x - c.x) for p in ps)
                eye = V((.2 * side, 0, 1.587))               # the pupil and its shine move as one
                for i, p in zip(ids, ps):
                    q = p.copy(); u = (p.x - c.x) / half; inner = -u * side      # inner: 1 at the end by the nose
                    if name == "sad":
                        if kind == "mouth": q.z = lo + hi - p.z - .01
                        if kind == "brow": q.z += (.17 - abs(p.x)) * .45
                    if name == "shocked":
                        if kind == "mouth": q.x = p.x * .42; q.z = c.z - .02 + (p.z - (lo + (hi - lo) * .55 * u * u)) * 3.2 * math.sqrt(max(0, 1 - .8 * u * u)); q.y -= .012
                        if kind == "brow": q.z += .085
                        if kind == "eye": q.x = eye.x + (p.x - eye.x) * 1.22; q.z = eye.z + (p.z - eye.z) * 1.28; q.y -= .015
                    if name == "smug":
                        if kind == "mouth": q.z += .035 * max(0, u) ** 2 - .012 * max(0, -u); q.x += .02
                        if kind == "brow": q.z += .05 if side > 0 else -.025
                        if kind == "eye": q.z = eye.z - .012 + (p.z - eye.z) * .68
                    if name == "suspicious":
                        if kind == "mouth": q.z = c.z + (p.z - (lo + (hi - lo) * .6 * u * u)) * .9; q.x = p.x * .8
                        if kind == "brow": q.z += -.05 - .03 * inner
                        if kind == "eye": q.z = eye.z - .005 + (p.z - eye.z) * .5
                    if name == "bliss":          # eyes shut, brows up, a small smile
                        if kind == "mouth": q.x = p.x * .8; q.z = c.z + (p.z - c.z) * .9 + .03 * u * u
                        if kind == "brow": q.z += .035
                        if kind == "eye": q.x = eye.x + (p.x - eye.x) * 1.35; q.z = eye.z - .02 + (p.z - eye.z) * .13 + .022 * ((p.x - eye.x) / .05) ** 2
                    key.data[i].co = Mi @ q
def crowd(rows):
    """Backs of an audience: [('Sheep', x, y, turn, size)]. Give frame() to act(t): still animals look stuffed."""
    them = [Actor(n, (x, y, 0), turn, size) for n, x, y, turn, size in rows]
    def act(t):
        for k, a in enumerate(them): a.play("Idle_A" if a.person else "Idle", t + k * 1.7)
    return act

# ---- light
def lamp(at, aim, energy, colour=(1, 1, 1), size=1, spot=None):
    l = bpy.data.lights.new("lamp", "SPOT" if spot else "AREA"); l.energy = energy; l.color = colour
    if spot: l.shadow_soft_size = size; l.spot_size = math.radians(spot); l.spot_blend = .5
    else: l.size = size
    o = put("lamp", l, at); o.rotation_euler = (V(aim) - V(at)).to_track_quat("-Z", "Y").to_euler(); return l
WARM, COOL = (1, .93, .82), (.6, .75, 1)
def light(kind, x=0, y=-1.0, z=1.1):
    """press: two warm spots and a cool edge from behind. photo: one hard flash by the camera. advert: soft and bright, clean edges. night: moonlight and one warm lamp."""
    p = (x, y, z); at = lambda a, b, c: (x + a, y + b, c)
    if kind == "press": lamp(at(-2.6, -6, 5), (x - .9, y, z), 620, WARM, .4, 50); lamp(at(2.8, -6, 5), (x + .9, y, z), 620, WARM, .4, 50); lamp(at(0, -7, 2.6), p, 45, (.85, .92, 1), 4); lamp(at(0, 1.2, 5.5), p, 90, COOL, 2)
    elif kind == "photo": lamp(at(-.6, -6, 2.6), p, 420, (1, .98, .94), .5); lamp(at(3, -4, 4), p, 90, (.8, .9, 1), 3)
    elif kind == "advert": lamp(at(-3, -4, 3.6), p, 330, (1, .97, .92), 3); lamp(at(3.4, -3.4, 2.2), p, 130, (.88, .94, 1), 3); lamp(at(2, 2.2, 3.4), p, 170, (1, 1, 1), 1.2); lamp(at(-2.4, 2.2, 3), p, 130, (1, 1, 1), 1.2)
    elif kind == "night": lamp(at(3, 1.5, 5), p, 200, (.4, .58, 1), 1.5); lamp(at(-1.8, -2.5, 2.2), p, 70, (1, .6, .25), .3); lamp(at(0, -7, 3), p, 25, (.45, .6, 1), 4)

# ---- framing and rendering
class Shot:
    """What must be in the picture, not where the camera is: box = (left, right, bottom, top, how deep) in metres. It is fitted into the part of the picture that captions leave free.
    push: how much nearer by the end (.06 is a slow push, 0 stands still). side: degrees round to the right. up: how far the camera is above the middle."""
    def __init__(self, length, box, push=.06, side=0, up=.35, lens=50, blur=2.0): self.length, self.box, self.push, self.side, self.up, self.lens, self.blur = length, box, push, side, up, lens, blur
    def camera(self, cam, t):
        x0, x1, z0, z1, y = self.box; film = 36; lens = self.lens
        d = max((x1 - x0) / (.9 * film * W / H), (z1 - z0) / ((BOTTOM - TOP) * film)) * lens * (1 + self.push * (1 - t / self.length)); high = d * film / lens
        cx, cz = (x0 + x1) / 2, (z0 + z1) / 2; a = math.radians(self.side); cam.location = (cx + d * math.sin(a), y - d * math.cos(a), cz + self.up); cam.rotation_euler = (math.pi / 2, 0, a)
        cam.data.lens = lens; cam.data.sensor_width = film; cam.data.sensor_fit = "AUTO"; cam.data.shift_y = -self.up / high - (.5 - (TOP + BOTTOM) / 2)       # level camera: walls stay upright
        cam.data.dof.use_dof = bool(self.blur); cam.data.dof.focus_distance = d; cam.data.dof.aperture_fstop = self.blur or 8

def check(cam, name, t):
    """Says where each actor is in the picture, so a cut-off head is not left to the eye. 0 is the top left, 1 the bottom right."""
    sc = bpy.context.scene; dg = bpy.context.evaluated_depsgraph_get()
    for a in _cast:
        ps = [o.evaluated_get(dg).matrix_world @ v.co for o in a.new if o.type == "MESH" for v in list(o.evaluated_get(dg).data.vertices)[::7]]; seen = [world_to_camera_view(sc, cam, p) for p in ps]
        l, r = min(p.x for p in seen), max(p.x for p in seen); top, foot = 1 - max(p.y for p in seen), 1 - min(p.y for p in seen); low = min(p.z for p in ps); said = []
        if l < 0 or r > 1: said.append("CUT OFF AT THE SIDE")
        if top < .03: said.append("CUT OFF AT THE TOP")
        if top > BOTTOM: said.append("only behind the captions")
        if low < -.03: said.append(f"{-low * 100:.0f} cm INTO THE FLOOR")
        print(f"{name} {t:.2f}  {a.name}: across {l:.2f} to {r:.2f}, down {top:.2f} to {foot:.2f}, lowest point {low:.2f} m  {', '.join(said)}")

def inside(name, t, deep=.035):
    """Shouts when a part of somebody is inside a thing: legs in a sofa, a hand in a table. A cushion may give 3 cm. Open shapes (cloth, pictures) and actors in each other it cannot judge: look at the still."""
    from mathutils.bvhtree import BVHTree
    bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get(); own = {o for a in _cast for o in a.new}; things = []
    def worn(o):
        while o:
            if o in own: return True
            o = o.parent
    for o in bpy.context.scene.objects:
        if o.type != "MESH" or o.hide_render or worn(o): continue
        e = o.evaluated_get(dg); me = e.data; uses = {}
        for p in me.polygons:
            for k in p.edge_keys: uses[k] = uses.get(k, 0) + 1
        if not uses or set(uses.values()) != {2}: continue
        ps = [e.matrix_world @ v.co for v in me.vertices]; things.append((o, BVHTree.FromPolygons(ps, [p.vertices for p in me.polygons]), [min(p[i] for p in ps) for i in range(3)], [max(p[i] for p in ps) for i in range(3)], e.matrix_world.determinant() < 0))
    for a in _cast:
        for o in a.new:
            if o.type != "MESH" or o.hide_render: continue
            e = o.evaluated_get(dg); ps = [e.matrix_world @ v.co for v in list(e.data.vertices)[::3]]
            for thing, tree, lo, hi, flipped in things:
                near = [p for p in ps if all(lo[i] < p[i] < hi[i] for i in range(3))]; depth = []
                for p in near:
                    at, normal, *_ = tree.find_nearest(p); d = (at - p).dot(normal) * (-1 if flipped else 1)
                    if d > deep: depth.append(d)
                if len(depth) > .03 * len(ps): print(f"{name} {t:.2f}  INSIDE: {100 * len(depth) // len(ps)}% of {o.name} is in the {thing.name.split('.')[0]} ({thing.active_material.name if thing.active_material else 'no material'}) at {', '.join(f'{x:.2f}' for x in thing.matrix_world.translation)}, up to {max(depth) * 100:.0f} cm deep")

def under(name, t, most=.12):
    """Shouts when a forearm or a hand is under something worn that follows the body, such as a vest: looking out from the middle of the body, the cloth is in front of it. Sleeves count too: raise most for a coat."""
    from mathutils.bvhtree import BVHTree
    bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get()
    for a in _cast:
        if not a.rig or not {"spine", "head"} <= set(a.rig.pose.bones.keys()): continue
        low, high = ((a.rig.matrix_world @ a.rig.pose.bones[n].matrix).translation for n in ("spine", "head")); up = (high - low).normalized()
        for cloth in bpy.context.scene.objects:
            if cloth.type != "MESH" or cloth.hide_render or cloth in a.new or cloth.parent != a.rig or cloth.parent_type == "BONE": continue
            e = cloth.evaluated_get(dg); tree = BVHTree.FromPolygons([e.matrix_world @ v.co for v in e.data.vertices], [p.vertices for p in e.data.polygons])
            for side, which in ((".l", "left"), (".r", "right")):
                hid = seen = 0
                for o in a.new:
                    if o.type != "MESH" or o.hide_render: continue
                    groups = {g.index: g.name.lower() for g in o.vertex_groups}; e = o.evaluated_get(dg)
                    if len(e.data.vertices) != len(o.data.vertices): continue
                    for raw, v in zip(o.data.vertices, e.data.vertices):
                        if not raw.groups: continue
                        bone = groups[max(raw.groups, key=lambda g: g.weight).group]
                        if not bone.endswith(side) or not bone.startswith(("lowerarm", "wrist", "hand")): continue
                        p = e.matrix_world @ v.co; out = p - low - up * (p - low).dot(up); hit = tree.ray_cast(p, out.normalized(), 1); seen += 1; hid += bool(hit[0]) and hit[3] > .01
                if seen and hid > most * seen: print(f"{name} {t:.2f}  UNDER: {100 * hid // seen}% of the {which} forearm and hand of {a.name} is under the {cloth.name.split('.')[0]}")

def film(file, shots, build, exposure=.75, samples=48):
    """build(name) makes the scene of one shot and returns frame(t), which sets everything as it is t seconds in."""
    here = Path(file).resolve().parent; a = sys.argv[sys.argv.index("--") + 1:]; todo = list(shots) if a[0] == "all" else a[0].split(","); stills = [float(x) for x in a[1].split(",")] if len(a) > 1 else None
    made = hashlib.md5(Path(file).read_bytes() + Path(__file__).read_bytes()).hexdigest(); turn = None
    if not stills:                                          # one film at a time: four at once filled the graphics card and were 9 times slower. Windows lets go of it when Blender ends
        import msvcrt
        turn = open(Path(os.environ["TEMP"]) / "blender-scenes.lock", "w")
        while True:
            try: msvcrt.locking(turn.fileno(), msvcrt.LK_NBLCK, 1); break
            except OSError: print("waiting for another film to finish", flush=True); time.sleep(10)
    for name in todo:
        shot = shots[name]; bpy.ops.wm.read_factory_settings(use_empty=True); _kit.clear(); _cast.clear(); _checks.clear(); frame = build(name); sc = bpy.context.scene; r = sc.render; r.engine = "BLENDER_EEVEE"; sc.eevee.taa_render_samples = samples; sc.eevee.use_raytracing = True
        r.fps = FPS; r.resolution_x, r.resolution_y = W, H; v = sc.view_settings; v.view_transform = "AgX"; v.look = "AgX - Medium High Contrast"; v.exposure = exposure
        cam = put("cam", bpy.data.cameras.new("cam")); sc.camera = cam; r.image_settings.file_format = "PNG" if stills else "JPEG"; r.image_settings.quality = 96
        out = here / "clips" / ("stills" if stills else f"frames-{name}"); out.mkdir(parents=True, exist_ok=True); mark = out / "made-by.txt"
        if not stills and (not mark.exists() or mark.read_text() != made):           # the script has changed: these frames are old
            for f in out.glob("*.jpg"): f.unlink()
            mark.write_text(made)
        n = round(shot.length * FPS); began = time.time(); done = 0
        for i, t in enumerate(stills or [k / FPS for k in range(n)]):
            to = out / (f"{name}-{t:.2f}.png" if stills else f"{i:04d}.jpg")
            if not stills and to.exists() and to.stat().st_size and (out / f"{i + 1:04d}.jpg").exists(): continue             # made before it was stopped
            if os.environ.get("RENDER_PROGRESS"): Path(os.environ["RENDER_PROGRESS"]).write_text(f"{i} {n} {name}")          # for the window of the render queue
            t = min(t, shot.length); frame(t); shot.camera(cam, t); r.filepath = str(to); done += 1
            if stills: check(cam, name, t); inside(name, t); under(name, t); [c(name, t) for c in _checks]
            if len(a) < 3: bpy.ops.render.render(write_still=True)          # a third word, 'check', only checks: a few seconds a shot, no picture
            if done == 20 and not stills: print(f"{name}: {(time.time() - began) / 20:.2f} s a frame, {n - i} to go", flush=True)
        if not stills:
            clip = here / f"clips/{name}-tall.mp4"; subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", str(out / "%04d.jpg"), "-c:v", "h264_nvenc", "-preset", "p6", "-cq", "15", "-b:v", "0", "-pix_fmt", "yuv420p", str(clip)], check=True)
            print("made", clip.name, flush=True)
