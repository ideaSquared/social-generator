# Pose a rigged character the way a person moves, check it, and render it on a clear background. Runs in Blender:
#   blender -b --factory-startup -P pose.py -- <model.fbx> <out.png> --pose shock [--left hips] [--right wave] [--yaw 14] [--turn 20]
#           [--tilt 8] [--nod 0] [--face shocked] [--skin palette.png] [--samples 64] [--check]
# --left and --right (the character's own) override one arm. --yaw turns the camera: positive looks at the character's left side.
# --check only measures. It exits with 1 when a joint bends the wrong way, or an arm goes through the head.
# Needs a T-pose rig facing -Y with bones named upperarm.l, lowerarm.l, wrist.l, hand.l and head (KayKit's Rig_Medium): change BONES for another.
import argparse, collections, math, sys
import bpy, bmesh
from mathutils import Matrix, Vector as V
from mathutils.bvhtree import BVHTree

BONES = dict(upper="upperarm.", fore="lowerarm.", wrist="wrist.", hand="hand.", head="head")
# Where each bone points: (out from the body, forward, up). Mirrored for the other arm. upper arm, forearm, hand.
ARMS = {
    "relaxed": ((.64, .08, -.76), (.20, .30, -.93), (.14, .28, -.95)),      # never dead straight: a small bend, hands a little forward
    "shock":   ((.93, .15, -.30), (.50, .30, .82), (.30, .25, .92)),        # hands up beside the head, elbows low and out
    "wave":    ((.95, .20, -.10), (.62, .35, .70), (.40, .30, .87)),
    "hips":    ((.90, .05, -.43), (-.06, .74, -.67), (-.25, .72, -.65)),   # elbows out, fists on the front of the hips
    "shrug":   ((.52, .05, -.85), (.72, .45, .52), (.88, .30, .30)),        # elbows tucked in, hands up and out
    "point":   ((.85, .45, .05), (.88, .46, .10), (.88, .46, .10)),
}

def args():
    p = argparse.ArgumentParser(); p.add_argument("model"); p.add_argument("out")
    p.add_argument("--pose", default="relaxed", choices=ARMS); p.add_argument("--left", choices=ARMS); p.add_argument("--right", choices=ARMS)
    for n in ("yaw", "turn", "tilt", "nod"): p.add_argument("--" + n, type=float, default=0)
    p.add_argument("--face", choices=["shocked"]); p.add_argument("--skin"); p.add_argument("--samples", type=int, default=64); p.add_argument("--check", action="store_true")
    return p.parse_args(sys.argv[sys.argv.index("--") + 1:])

def aim(rig, name, d):
    """Swing a bone to point along d by the shortest way, so it never picks up a twist (what makes IK arms look broken)."""
    b = rig.pose.bones[name]; bpy.context.view_layer.update(); m = rig.matrix_world @ b.matrix
    q = (m.to_3x3() @ V((0, 1, 0))).rotation_difference(V(d)); n = q.to_matrix().to_4x4() @ m.to_3x3().normalized().to_4x4()
    n.translation = m.translation; b.matrix = rig.matrix_world.inverted() @ n; bpy.context.view_layer.update()

def turn_head(rig, turn, tilt, nod):
    b = rig.pose.bones[BONES["head"]]; bpy.context.view_layer.update(); m = rig.matrix_world @ b.matrix; at = m.translation.copy()
    r = Matrix.Rotation(math.radians(turn), 4, "Z") @ Matrix.Rotation(math.radians(tilt), 4, "Y") @ Matrix.Rotation(math.radians(nod), 4, "X")
    n = r @ m.to_3x3().to_4x4(); n.translation = at; b.matrix = rig.matrix_world.inverted() @ n; bpy.context.view_layer.update()

def direction(rig, name): return ((rig.matrix_world @ rig.pose.bones[name].matrix).to_3x3() @ V((0, 1, 0))).normalized()

def check(rig, turn, tilt, nod):
    """What a person's joints cannot do, and arms that pass through the head."""
    bad = []
    if abs(turn) > 70: bad.append(f"head turned {turn:.0f} degrees: people stop near 70, so turn the body too")
    if abs(tilt) > 35: bad.append(f"head tilted {tilt:.0f} degrees: keep within 35")
    if abs(nod) > 45: bad.append(f"head nodded {nod:.0f} degrees: keep within 45")
    dg = bpy.context.evaluated_depsgraph_get(); bpy.context.view_layer.update()
    ways = [V(d).normalized() for d in ((.31, .87, .38), (-.72, .21, .66), (.12, -.55, .83))]
    def solid(ending):
        o = next((o for o in bpy.data.objects if o.type == "MESH" and o.name.lower().endswith(ending)), None)
        if not o: return None, None
        ev = o.evaluated_get(dg); me = ev.to_mesh(); t = BVHTree.FromPolygons([o.matrix_world @ v.co for v in me.vertices], [list(p.vertices) for p in me.polygons]); ev.to_mesh_clear()
        return o, t
    def inside(tree, p):                                 # crosses the surface an odd number of times, whichever way you look
        n = 0
        for d in ways:
            at, k = p, 0
            while (hit := tree.ray_cast(at, d))[0] is not None and k < 50: at = hit[0] + d * 1e-4; k += 1
            n += k % 2
        return n == 3
    head, body = solid("head"), solid("body")
    if not head[0] or not body[0]: print("NOT CHECKED: no mesh called ...head and ...body, so look for arms going through them yourself")
    for side, s in (("l", 1), ("r", -1)):
        u, f, h = (direction(rig, BONES[k] + side) for k in ("upper", "fore", "hand"))
        elbow, wrist = math.degrees(u.angle(f)), math.degrees(f.angle(h)); name = "left" if s == 1 else "right"
        print(f"{name} arm: elbow bent {elbow:.0f}, wrist {wrist:.0f} degrees")
        if elbow > 150: bad.append(f"{name} elbow bent {elbow:.0f} degrees: it stops near 150")
        if elbow > 20:
            e = (u - f).normalized()                     # the way the point of the elbow faces
            if e.z > .35 and f.z < -.1: bad.append(f"{name} elbow points up and the forearm hangs from it like a puppet's")
            if u.z < -.7 and f.y > u.y + .25: bad.append(f"{name} forearm swings behind a hanging upper arm: elbows only bend forwards")
            if e.x * s < -.5: bad.append(f"{name} elbow points across the body")
        if wrist > 70: bad.append(f"{name} wrist bent {wrist:.0f} degrees: keep within 70")
        for (solid_ob, tree), what, bones, most in ((head, "head", ("fore", "wrist", "hand"), .005), (body, "body", ("hand",), .3)):   # a cuff may brush the cheek, a resting hand sinks in a little
            if not solid_ob: continue
            points = []
            for o in bpy.data.objects:
                ids = {g.index for g in o.vertex_groups if g.name in [BONES[k] + side for k in bones]} if o.type == "MESH" and o != solid_ob else None
                if not ids: continue
                ev = o.evaluated_get(dg); me = ev.to_mesh()
                points += [o.matrix_world @ me.vertices[v.index].co for v in o.data.vertices if any(g.group in ids and g.weight > .5 for g in v.groups)]; ev.to_mesh_clear()
            n = sum(inside(tree, p) for p in points)
            if points and n > most * len(points): bad.append(f"{name} {'hand' if what == 'body' else 'forearm or hand'} goes through the {what} ({n} of {len(points)} points inside)")
    return bad

def shocked(rig):
    """Wide eyes, raised brows, open mouth. Only for the Muck In farmers: it finds each part of the face by where it is on their head."""
    h = next(o for o in bpy.data.objects if o.name.endswith("_Head")); me = h.data; M = h.matrix_world; Mi = M.inverted(); par = list(range(len(me.vertices)))
    def root(a):
        while par[a] != a: par[a] = par[par[a]]; a = par[a]
        return a
    for e in me.edges: par[root(e.vertices[0])] = root(e.vertices[1])
    parts = collections.defaultdict(list); smile = []
    for v in me.vertices: parts[root(v.index)].append(v.index)
    def move(ids, fn):
        for i in ids: me.vertices[i].co = Mi @ fn(M @ me.vertices[i].co)
    for ids in parts.values():
        if len(ids) > 400: continue
        c = sum((M @ me.vertices[i].co for i in ids), V()) / len(ids); x = .2 if c.x > 0 else -.2
        if 1.5 < c.z < 1.68: move(ids, lambda p: V((x + (p.x - x) * 1.25, p.y - (.012 if len(ids) > 100 else .02), 1.587 + (p.z - 1.587) * 1.3)))
        elif c.z > 1.7: move(ids, lambda p: V((p.x, p.y + .02, p.z + .085 + (.19 - abs(p.x)) * .22)))
        elif c.z < 1.4 and abs(c.x) < .05: smile += ids
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[bm.verts[i] for i in smile], context="VERTS"); bm.to_mesh(me); bm.free()
    for name, at, size, colour in (("lip", (0, -.375, 1.315), (.098, .072, .112), (.33, .05, .035)), ("mouth", (0, -.392, 1.315), (.08, .066, .094), (.045, .006, .006)),
                                   ("tongue", (0, -.41, 1.262), (.05, .055, .034), (.75, .16, .14))):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, location=at); o = bpy.context.object; o.name = name; o.scale = size
        bpy.ops.object.shade_smooth(); bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        m = bpy.data.materials.new(name); m.use_nodes = True; b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Base Color"].default_value = (*colour, 1); b.inputs["Roughness"].default_value = .6; o.data.materials.append(m)
        o.vertex_groups.new(name=BONES["head"]).add(range(len(o.data.vertices)), 1, "REPLACE"); o.modifiers.new("a", "ARMATURE").object = rig

def shoot(a, tall):
    sc = bpy.context.scene; k = tall / 2.1                # lights and camera were set for a 2.1 m farmer
    for i, (e, colour, size, at) in enumerate([(160, (1, .95, .86), 2, (-2.4, -3.2, 3.6)), (56, (.75, .87, 1), 3, (3, -2.6, 1.6)), (260, (1, 1, 1), 1.2, (1.8, 2.6, 3.2)), (186, (1, 1, 1), 1.2, (-2.2, 2.4, 2.6))]):
        l = bpy.data.lights.new(f"l{i}", "AREA"); l.energy = e * k * k; l.color = colour; l.size = size * k; o = bpy.data.objects.new(l.name, l); o.location = V(at) * k
        o.rotation_euler = (V((0, 0, 1.4 * k)) - o.location).to_track_quat("-Z", "Y").to_euler(); sc.collection.objects.link(o)
    sc.world = w = bpy.data.worlds.new("w"); w.use_nodes = True; bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (.7, .8, 1, 1); bg.inputs[1].default_value = .45
    y = math.radians(a.yaw); c = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(c); sc.camera = c; c.data.lens = 78
    c.location = V((math.sin(y) * 4.6, -math.cos(y) * 4.6, 1.5)) * k; c.rotation_euler = (V((0, 0, 1.36 * k)) - c.location).to_track_quat("-Z", "Y").to_euler()
    r = sc.render; r.engine = "CYCLES"; sc.cycles.samples = a.samples; sc.cycles.use_denoising = True; r.film_transparent = True; r.resolution_x, r.resolution_y = 1300, 1200
    sc.view_settings.view_transform = "Standard"; r.filepath = a.out; bpy.ops.render.render(write_still=True)

def main():
    a = args(); bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.fbx(filepath=a.model)
    rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    for m in bpy.data.materials:
        for n in m.node_tree.nodes if m.node_tree else []:
            if n.type == "BSDF_PRINCIPLED": n.inputs["Roughness"].default_value = .6
            if n.type == "TEX_IMAGE" and a.skin: n.interpolation = "Closest"; n.image = bpy.data.images.load(a.skin, check_existing=True)
        if m.name == "Wellies": next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = (.03, .05, .05, 1)
    tall = max((o.matrix_world @ V(c)).z for o in bpy.data.objects if o.type == "MESH" for c in o.bound_box)
    if a.face: shocked(rig)
    for side, s, pose in (("l", 1, a.left or a.pose), ("r", -1, a.right or a.pose)):
        for bones, (x, fwd, up) in zip((("upper",), ("fore",), ("wrist", "hand")), ARMS[pose]):
            for b in bones: aim(rig, BONES[b] + side, (s * x, -fwd, up))
    turn_head(rig, a.turn, a.tilt, a.nod)
    bad = check(rig, a.turn, a.tilt, a.nod)
    print("\n".join("WRONG: " + b for b in bad) or "pose is fine")
    if not a.check: shoot(a, tall)
    sys.stdout.flush(); sys.exit(1 if bad else 0)

if __name__ == "__main__": main()
