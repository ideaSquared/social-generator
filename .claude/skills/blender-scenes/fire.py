"""An explosion that goes on burning, with smoke, from Blender's own gas simulation: about the size of a car. Flat pictures of fire look cheap.

1. Work it out, once: blender -b --factory-startup -P fire.py -- <resolution> <frames> <folder>       170 for a film, 64 to try it. 138 frames at 170 took 194 s and 658 MB
2. In a scene:       from fire import Fire; f = Fire(folder, at=(0, 0, 0), start=2.2); then f.show(t) in every frame

It goes off at `at`, on the ground, and is 9.5 wide, 7 deep and 7 high, along x and y. Time one full-size frame of it before you queue a film: see SKILL.md."""
import math, os, sys, time
import bpy

SIZE, MIDDLE, FPS = (9.5, 7, 7), (.7, -.2, 3.5), 60
BANG = [((1.5, -.1, .9), .78, 4.5, (1, 10), (.8, -.8, 8.5), 7), ((.4, -.35, 1.1), .7, 4.2, (3, 12), (-2.6, -1.2, 9.5), 6.5), ((1.1, .35, 1.3), .65, 4, (5, 15), (2.2, .4, 11), 6)]          # place, size, fuel, frames, speed, outward
BURN = [((1.45, -.35, .6), .5), ((1, .35, .85), .45), ((.1, -.2, 1.05), .45), ((-1, -.1, 1), .45), ((1.7, .5, .5), .4)]          # what keeps burning


def source(at, r, fuel, frames, speed, out, smoke, squash):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=r, location=at); o = bpy.context.object; o.scale.z = squash; m = o.modifiers.new("f", "FLUID"); m.fluid_type = "FLOW"; w = m.flow_settings
    w.flow_type = "BOTH"; w.flow_behavior = "INFLOW"; w.fuel_amount = fuel; w.density = smoke; w.temperature = 1.5; w.surface_distance = .6; w.use_initial_velocity = True; w.velocity_normal = out; w.velocity_coord = speed
    t = bpy.data.textures.new("n", "CLOUDS"); t.noise_scale = .35; t.contrast = 2.2; w.use_texture = True; w.noise_texture = t; w.texture_size = 1; w.texture_map_type = "AUTO"
    a, b = frames; w.use_inflow = a <= 1; w.keyframe_insert("use_inflow", frame=1)
    if a > 1: w.use_inflow = True; w.keyframe_insert("use_inflow", frame=a)
    w.use_inflow = False; w.keyframe_insert("use_inflow", frame=b)


def bake(resolution, frames, folder):
    bpy.ops.wm.read_factory_settings(use_empty=True); s = bpy.context.scene; s.render.fps = FPS; s.frame_start, s.frame_end = 1, frames
    bpy.ops.mesh.primitive_cube_add(size=1, location=MIDDLE); d = bpy.context.object; d.scale = SIZE; bpy.ops.object.transform_apply(location=False, rotation=False)
    m = d.modifiers.new("f", "FLUID"); m.fluid_type = "DOMAIN"; q = m.domain_settings; q.domain_type = "GAS"; q.resolution_max = resolution; q.use_adaptive_domain = False
    q.cache_directory = folder; q.cache_type = "ALL"; q.cache_data_format = "OPENVDB"; q.cache_frame_start = 1; q.cache_frame_end = frames; q.openvdb_cache_compress_type = "BLOSC"
    for side in ("front", "back", "left", "right", "top"): setattr(q, f"use_collision_border_{side}", False)
    q.use_collision_border_bottom = True; q.alpha = .35; q.beta = 2.6; q.vorticity = .12; q.burning_rate = .55; q.flame_smoke = 1.1; q.flame_vorticity = .75; q.flame_ignition = 1.5; q.flame_max_temp = 3.2
    q.use_dissolve_smoke = False; q.use_adaptive_timesteps = True; q.timesteps_max = 4; q.cfl_condition = 4
    for i, (at, r, fuel, when, speed, out) in enumerate(BANG): source(at, r, fuel, when, speed, out, 1, 1 if i == 2 else .8)
    for at, r in BURN: source(at, r, 1.7, (8, frames + 5), (0, 0, 2.6), .3, .25, .6)
    bpy.context.view_layer.objects.active = d; t = time.time()
    if p := os.environ.get("RENDER_PROGRESS"):
        def tick(scene, *_):
            with open(p, "w") as f: f.write(f"{scene.frame_current} {frames} fire")
        bpy.app.handlers.frame_change_post.append(tick)
    with bpy.context.temp_override(object=d, active_object=d, scene=s): bpy.ops.fluid.bake_all()
    print("fire made in", round(time.time() - t), "s:", len(os.listdir(os.path.join(folder, "data"))), "frames")


def look():
    """Smoke that is nearly black, and flames from deep red to yellow. Noise breaks them up: without it they are smooth, like jelly"""
    m = bpy.data.materials.new("fire"); m.use_nodes = True; t = m.node_tree; t.nodes.clear(); link = t.links.new
    def node(kind, **values):
        n = t.nodes.new("ShaderNode" + kind)
        for k, v in values.items(): n.inputs[k.replace("_", " ")].default_value = v
        return n
    def sums(op, a, b):
        n = node("Math"); n.operation = op; link(a, n.inputs[0])
        if isinstance(b, (int, float)): n.inputs[1].default_value = b
        else: link(b, n.inputs[1])
        return n.outputs[0]
    def spread(a, low, high): n = node("MapRange", From_Min=.36, From_Max=.66, To_Min=low, To_Max=high); link(a, n.inputs["Value"]); return n.outputs[0]
    v = node("VolumePrincipled", Color=(.10, .085, .075, 1), Anisotropy=.2); v.inputs["Density Attribute"].default_value = ""; link(v.outputs[0], node("OutputMaterial").inputs["Volume"])
    smoke, flame = node("Attribute"), node("Attribute"); smoke.attribute_name, flame.attribute_name = "density", "flame"; flame = flame.outputs["Fac"]
    move = node("Mapping"); move.name = "roll"; link(node("TexCoord").outputs["Object"], move.inputs[0]); n = node("TexNoise", Scale=1.9, Detail=7, Roughness=.62, Distortion=.9); link(move.outputs[0], n.inputs["Vector"]); noise = n.outputs[0]
    ramp = node("ValToRGB"); e = ramp.color_ramp.elements; e[0].position, e[0].color, e[1].position, e[1].color = .08, (.30, .012, 0, 1), .85, (1, .60, .012, 1); e.new(.40).color = (.95, .085, 0, 1); e.new(.62).color = (1, .30, .001, 1)
    link(sums("MULTIPLY", smoke.outputs["Fac"], 42), v.inputs["Density"]); link(sums("MULTIPLY", flame, spread(noise, .55, 1.15)), ramp.inputs[0]); link(ramp.outputs[0], v.inputs["Emission Color"])
    link(sums("MULTIPLY", sums("MULTIPLY", sums("POWER", flame, 2.2), 70), spread(noise, .05, 1.5)), v.inputs["Emission Strength"]); return m


class Fire:
    def __init__(self, folder, at=(0, 0, 0), start=0., near=5, far=16, tile="4", samples=160, shadows=24):
        """near, far: how far from the camera the fire is. tile, samples, shadows: how fine it is drawn. At 2560x1440 on an 8 GB card tile 4 takes 1.5 s a frame and tile 2 takes 29 s, for a picture that looks the same"""
        self.data, self.start = os.path.join(folder, "data"), start; self.volume = bpy.data.volumes.new("fire"); self.object = bpy.data.objects.new("fire", self.volume); s = bpy.context.scene; s.collection.objects.link(self.object)
        self.object.location = [a + m - w / 2 for a, m, w in zip(at, MIDDLE, SIZE)]; self.volume.materials.append(look()); q = s.eevee
        q.volumetric_tile_size = tile; q.volumetric_samples = samples; q.volumetric_start = near; q.volumetric_end = far; q.use_volumetric_shadows = True; q.volumetric_shadow_samples = shadows
        s.view_settings.view_transform = "Khronos PBR Neutral"          # AgX makes fire pink and dull

    def show(self, t):
        k = round((t - self.start) * FPS) + 1; self.object.hide_render = k < 1
        if k < 1: return
        f = os.path.join(self.data, f"fluid_data_{k:04d}.vdb"); s = k / FPS
        if not os.path.exists(f): raise SystemExit(f"the fire has no frame {k}: make it longer")
        self.volume.filepath = f; self.volume.materials[0].node_tree.nodes["roll"].inputs["Location"].default_value = (0, .3 * s, -2.6 * (1 - math.exp(-1.6 * s)) / 1.6 - 1.1 * s)


if __name__ == "__main__":
    resolution, frames, folder = sys.argv[sys.argv.index("--") + 1:]; bake(int(resolution), int(frames), os.path.abspath(folder))
