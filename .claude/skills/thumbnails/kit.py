"""Load models from the local library into Blender with their textures, plus lights, photo cut-outs, titles and rendering."""
import bpy, glob, math, os, re
from pathlib import Path
from mathutils import Matrix, Vector

REPO = next(p for p in Path(__file__).resolve().parents if (p / "render.py").exists())
PRIVATE = REPO / "media/ParagonJenko/thumbnails"          # fonts, faces, looks: never in Git
MODELS = Path(os.environ.get("THUMBNAIL_MODELS", "B:/models"))


def start():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def add(name, data):
    o = bpy.data.objects.new(name, data); bpy.context.scene.collection.objects.link(o); return o


def one(pattern):
    """The single best file for a pattern below the models folder. Missing models stop the build: never stand in for them."""
    found = sorted(glob.glob(str(MODELS / pattern), recursive=True))
    if not found: raise SystemExit(f"MISSING MODEL FILE: {MODELS / pattern}")
    return found[0]


def image(path, data=False):
    i = bpy.data.images.load(str(path), check_existing=True); i.alpha_mode = "CHANNEL_PACKED"
    if data: i.colorspace_settings.name = "Non-Color"
    return i


def material(name, d=None, n=None, g=None, rough=(.95, .3), metal=0., tint=None, colour=(.5, .5, .5), bump=1., glow=0., scale=None, alpha=False):
    """Game textures: d colour, n normal (x in alpha, y in green), g gloss (bright = shiny)."""
    m = bpy.data.materials.new(name); m.use_nodes = True; t = m.node_tree; link = t.links.new; b = t.nodes["Principled BSDF"]
    b.inputs["Metallic"].default_value = metal; b.inputs["Base Color"].default_value = (*colour, 1); b.inputs["Roughness"].default_value = sum(rough) / 2

    def tex(p, data=False):
        x = t.nodes.new("ShaderNodeTexImage"); x.image = image(p, data)
        if scale:
            uv, mp = t.nodes.new("ShaderNodeTexCoord"), t.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (scale, scale, 1)
            link(uv.outputs["UV"], mp.inputs[0]); link(mp.outputs[0], x.inputs[0])
        return x
    if d:
        a = tex(d); col = a.outputs[0]
        if tint:
            x = t.nodes.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = "MULTIPLY"; x.inputs[0].default_value = 1; x.inputs[7].default_value = (*tint, 1)
            link(col, x.inputs[6]); col = x.outputs[2]
        link(col, b.inputs["Base Color"])
        if glow: link(col, b.inputs["Emission Color"])
        if alpha: link(a.outputs[1], b.inputs["Alpha"])
    b.inputs["Emission Strength"].default_value = glow
    if g:
        r = t.nodes.new("ShaderNodeMapRange"); r.inputs[3].default_value, r.inputs[4].default_value = rough
        link(tex(g, True).outputs[0], r.inputs[0]); link(r.outputs[0], b.inputs["Roughness"])
    if n:
        q = tex(n, True); s, c, k = (t.nodes.new("ShaderNode" + x) for x in ("SeparateColor", "CombineColor", "NormalMap"))
        c.inputs[2].default_value = 1; k.inputs[0].default_value = bump
        link(q.outputs[0], s.inputs[0]); link(q.outputs[1], c.inputs[0]); link(s.outputs[1], c.inputs[1]); link(c.outputs[0], k.inputs[1]); link(k.outputs[0], b.inputs["Normal"])
    return m


def textures(stem, folder):
    """d, n, g files that start with stem in a texture folder."""
    out = {}
    for f in sorted(glob.glob(str(MODELS / folder / "*.png"))):
        m = re.match(re.escape(stem) + r"_(diff|d|nrm|n|gloss|g)_-?\d+\.png$", os.path.basename(f), re.I)
        if m: out.setdefault(m[1][0].lower(), f)
    if "d" not in out: raise SystemExit(f"MISSING TEXTURE: {stem} in {MODELS / folder}")
    return out


def model(pattern, mats=(), centre=True, size=None, name=None):
    """Import one exported mesh, z up. mats: one material per part of the mesh. size: longest side in metres."""
    bpy.ops.wm.obj_import(filepath=one(pattern), forward_axis="Y", up_axis="Z", use_split_groups=True)
    parts = sorted(bpy.context.selected_objects, key=lambda p: [int(x) for x in re.findall(r"\d+", p.name)])          # the export has one group per material
    for i, p in enumerate(parts):
        p.data.materials.clear()
        if mats: p.data.materials.append(mats[min(i, len(mats) - 1)])
    o = parts[0]; bpy.context.view_layer.objects.active = o
    if len(parts) > 1: bpy.ops.object.join()
    if name: o.name = name
    c = [Vector(v) for v in o.bound_box]; lo, hi = (Vector([f(v[i] for v in c) for i in range(3)]) for f in (min, max))
    s = size / max(hi - lo) if size else 1
    if centre: o.data.transform(Matrix.Scale(s, 4) @ Matrix.Translation(-(lo + hi) / 2))
    elif s != 1: o.data.transform(Matrix.Scale(s, 4))
    return o


def light(kind, loc, watts, colour=(1, 1, 1), size=.5, to=(0, 0, 0), spot=50):
    l = bpy.data.lights.new(kind, kind); l.energy = watts; l.color = colour; o = add(kind.title(), l); o.location = loc
    if kind == "AREA": l.size = size
    else: l.shadow_soft_size = size
    if kind == "SPOT": l.spot_size = math.radians(spot); l.spot_blend = .8
    o.rotation_euler = (Vector(to) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); return o


def world(colour, strength=1.):
    w = bpy.data.worlds.new("World"); bpy.context.scene.world = w; w.use_nodes = True
    b = w.node_tree.nodes["Background"]; b.inputs[0].default_value = (*colour, 1); b.inputs[1].default_value = strength; return w


def camera(loc, to, lens=50, focus=None, fstop=2.8):
    c = bpy.data.cameras.new("Camera"); o = add("Camera", c); bpy.context.scene.camera = o; o.location = loc; c.lens = lens; c.clip_end = 5000
    o.rotation_euler = (Vector(to) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    if focus: c.dof.use_dof = True; c.dof.focus_distance = focus; c.dof.aperture_fstop = fstop
    return o


def plane(name, w, h, loc, rot, mat, tile=None):
    bpy.ops.mesh.primitive_plane_add(size=1, location=loc, rotation=rot); o = bpy.context.object; o.name = name; o.scale = (w, h, 1); o.data.materials.append(mat)
    if tile:
        for u in o.data.uv_layers[0].data: u.uv = (u.uv[0] * w / tile, u.uv[1] * h / tile)
    return o


def cutout(path, width, loc, eye, roll=0, glow=.4, shade=.35, flip=False, name="Cat"):
    """A photo with a clear background, standing in the scene and turned to the camera. Partly self-lit, so that it keeps its own light."""
    i = bpy.data.images.load(str(path)); w, h = i.size; w, h = width / 2, width * h / w / 2
    me = bpy.data.meshes.new(name); me.from_pydata([(-w, -h, 0), (w, -h, 0), (w, h, 0), (-w, h, 0)], [], [(0, 1, 2, 3)]); uv = me.uv_layers.new()
    for l, (x, y) in zip(uv.data, ((0, 0), (1, 0), (1, 1), (0, 1))): l.uv = (1 - x if flip else x, y)
    o = add(name, me); f = (Vector(eye) - Vector(loc)).normalized(); r = Vector((0, 0, 1)).cross(f).normalized()
    o.matrix_world = Matrix.Translation(loc) @ Matrix((r, f.cross(r), f)).transposed().to_4x4() @ Matrix.Rotation(math.radians(roll), 4, "Z")
    m = bpy.data.materials.new(name); m.use_nodes = True; t = m.node_tree; b = t.nodes["Principled BSDF"]; a = t.nodes.new("ShaderNodeTexImage"); a.image = i
    x = t.nodes.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = "MULTIPLY"; x.inputs[0].default_value = 1; x.inputs[7].default_value = (shade,) * 3 + (1,)
    t.links.new(a.outputs[0], x.inputs[6]); t.links.new(x.outputs[2], b.inputs["Base Color"]); t.links.new(a.outputs[0], b.inputs["Emission Color"]); t.links.new(a.outputs[1], b.inputs["Alpha"])
    b.inputs["Emission Strength"].default_value = glow; b.inputs["Roughness"].default_value = 1; b.inputs["Specular IOR Level"].default_value = 0; me.materials.append(m); return o


def title(text, width, loc, mat, depth=.05, face=0, font=None, squash=1.):
    """Solid 3D word, width in metres, bottom centre at loc, facing -y; face turns it in degrees. font: a full path, or a name in PRIVATE/fonts."""
    c = bpy.data.curves.new(text, "FONT"); c.body = text; c.font = bpy.data.fonts.load(str(PRIVATE / "fonts" / font) if font else "<builtin>", check_existing=True)
    c.align_x = "CENTER"; c.extrude = .1; c.bevel_depth = .014; c.offset = .008; c.bevel_resolution = 3; o = add("Title " + text, c); c.materials.append(mat); bpy.context.view_layer.update()
    s = width / o.dimensions.x; low = min(v[1] for v in o.bound_box); o.scale = (s, s * squash, depth / o.dimensions.z)
    o.rotation_euler = (math.radians(90), 0, math.radians(face)); o.location = Vector(loc) - Vector((0, 0, low * s * squash)); return o


def scatter(source, count, place, seed=1):
    """Copies of an object; place(random) gives location, rotation and scale."""
    import random; r = random.Random(seed)
    for _ in range(count):
        o = add(source.name, source.data); o.location, o.rotation_euler, s = place(r); o.scale = (s,) * 3


def render(path, final=False, exposure=0., look="AgX - Medium High Contrast", res=None, samples=None):
    s = bpy.context.scene; s.render.engine = "CYCLES"; p = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
        try: p.compute_device_type = kind; p.get_devices()
        except Exception: continue
        if any(d.type == kind for d in p.devices):
            for d in p.devices: d.use = d.type == kind
            s.cycles.device = "GPU"; break
    s.cycles.samples = samples or (384 if final else 64); s.cycles.use_denoising = True; s.cycles.transparent_max_bounces = 32
    s.render.resolution_x, s.render.resolution_y = res or ((1920, 1080) if final else (960, 540))
    s.view_settings.view_transform = "AgX"; s.view_settings.look = look; s.view_settings.exposure = exposure
    s.render.filepath = str(path); bpy.ops.render.render(write_still=True)
