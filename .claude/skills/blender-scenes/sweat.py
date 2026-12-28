"""Sweat: clear beads that sit on the skin, and drops that let go, run down in fits and starts and leave a wet trail.
Not a fluid simulation: a drop this small is held by surface tension, which that does not do well. Liquid that pours, splashes or pools is one."""
from scene import *
from mathutils.bvhtree import BVHTree

def water(name="water", drop=True):
    """Clear, with what the eye looks for in a drop drawn in: a sharp light at the top left and a bright lower edge. Without them it cannot be seen on a phone."""
    m = plain(name, (.86, .95, 1), .03); g = m.node_tree; b = g.nodes["Principled BSDF"]; b.inputs["Transmission Weight"].default_value = 1; b.inputs["IOR"].default_value = 1.33; m.use_raytrace_refraction = True; b.inputs["Emission Color"].default_value = (.72, .88, 1, 1); b.inputs["Emission Strength"].default_value = .09
    if not drop:          # a film of water: hardly there, seen by its shine
        b.inputs["Transmission Weight"].default_value = 0; b.inputs["Alpha"].default_value = .28; b.inputs["Roughness"].default_value = .12; b.inputs["Emission Strength"].default_value = 0; m.use_raytrace_refraction = False; m.surface_render_method = "BLENDED"; return m
    face = g.nodes.new("ShaderNodeNewGeometry"); total = .07
    for way, lo, hi, much in (((-.42, -.72, .55), .955, .975, 3.0), ((.2, -.45, -.87), .72, .98, .55)):
        d = g.nodes.new("ShaderNodeVectorMath"); d.operation = "DOT_PRODUCT"; d.inputs[1].default_value = V(way).normalized(); g.links.new(face.outputs["Normal"], d.inputs[0]); k = g.nodes.new("ShaderNodeMapRange"); k.interpolation_type = "SMOOTHSTEP"
        for i, v in ((1, lo), (2, hi), (3, 0), (4, much)): k.inputs[i].default_value = v
        g.links.new(d.outputs["Value"], k.inputs[0]); add = g.nodes.new("ShaderNodeMath"); add.operation = "ADD"; add.inputs[0].default_value = total if isinstance(total, float) else 0
        if not isinstance(total, float): g.links.new(total, add.inputs[0])
        g.links.new(k.outputs[0], add.inputs[1]); total = add.outputs[0]
    g.links.new(total, b.inputs["Emission Strength"]); return m
def skin(a):
    """The face as it stands now, without eyes, brows and nose: the biggest piece of the head."""
    h = next(o for o in a.new if o.name.split(".")[0].endswith("_Head")); e = h.evaluated_get(bpy.context.evaluated_depsgraph_get()); me = e.to_mesh(); vs = [e.matrix_world @ v.co for v in me.vertices]; par = list(range(len(vs)))
    def top(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    for d in me.edges: par[top(d.vertices[0])] = top(d.vertices[1])
    groups = {}
    for p in me.polygons: groups.setdefault(top(p.vertices[0]), []).append(tuple(p.vertices))
    tree = BVHTree.FromPolygons(vs, max(groups.values(), key=len)); e.to_mesh_clear(); return tree
def spot(tree, x, z, soft=.02):
    """Where a ray from the front meets the face, and which way it faces there, smoothed over its flat pieces."""
    hits = [tree.ray_cast(V((x + dx, -3, z + dz)), V((0, 1, 0))) for dx, dz in ((0, 0), (soft, 0), (-soft, 0), (0, soft), (0, -soft))]; assert hits[0][0], f"no skin at {x}, {z}"
    n = sum((h[1] for h in hits if h[0]), V((0, 0, 0))).normalized(); return hits[0][0], n if n.y < 0 else -n
def bead(m, tail, parent):
    """1 across from the middle, y is down the face, z is off it. tail: how far it is drawn out upwards."""
    rings, segs = 9, 28; vs, fs = [(0, 0, .52)], []
    for i in range(1, rings + 1):
        q = i / rings
        for k in range(segs):
            g = k * math.tau / segs; u, d = q * math.sin(g), q * math.cos(g); back = max(0, -math.cos(g)); vs.append((u * (1 - .55 * min(1, tail) * back ** 1.5 * q), d * (1 + tail * back), .52 * max(0, 1 - q * q) ** .55 * (1 - .45 * min(1, tail) * back * q) - .02))
    for k in range(segs): fs.append((0, 1 + k, 1 + (k + 1) % segs))
    for i in range(rings - 1):
        for k in range(segs): a, b = 1 + i * segs + k, 1 + i * segs + (k + 1) % segs; fs.append((a, a + segs, b + segs, b))
    me = bpy.data.meshes.new("bead"); me.from_pydata(vs, [], fs); [setattr(p, "use_smooth", True) for p in me.polygons]; me.materials.append(m); return put("bead", me, (0, 0, 0), parent)
def onto(p, n, size):
    d = (V((0, 0, -1)) - n * -n.z).normalized(); s = d.cross(n); m = Matrix((s, d, n)).transposed().to_4x4(); m.translation = p; return m @ Matrix.Diagonal((*(V((1, 1, 1)) * max(.0001, size)), 1))
def sweat(a, beads, runs=()):
    """beads: (x, z, size, when it starts to swell, when it is full). runs: (size, [(x, z), ...] down the face, [(from, to, share of the way), ...]).
    Pose the actor first. Gives back move(t), for every frame. Places are those of the head as it stands now."""
    tree = skin(a); m = water(); thin = water("wet trail", False); hold = empty((0, 0, 0)); sit = [(bead(m, .12, hold), *spot(tree, x, z), r, t0, t1) for x, z, r, t0, t1 in beads]; go = []; N = 70
    for r, way, slips in runs:
        far = [0]; [far.append(far[-1] + (V(q) - V(p)).length) for p, q in zip(way, way[1:])]; line = []
        for i in range(N):
            f = far[-1] * i / (N - 1); k = max(j for j in range(len(way) - 1) if far[j] <= f or j == 0); w = (f - far[k]) / (far[k + 1] - far[k]); x, z = (way[k][c] + (way[k + 1][c] - way[k][c]) * w for c in (0, 1)); line.append(spot(tree, x + .004 * math.sin(i * .33), z))
        soft = [tuple(sum((line[j][c] for j in range(max(0, i - 3), min(N, i + 4))), V((0, 0, 0))) / (min(N, i + 4) - max(0, i - 3)) for c in (0, 1)) for i in range(N)]
        me = bpy.data.meshes.new("trail"); me.from_pydata([(0, 0, 0)] * (N * 5), [], [(i * 5 + k, i * 5 + k + 1, i * 5 + k + 6, i * 5 + k + 5) for i in range(N - 1) for k in range(4)]); [setattr(p, "use_smooth", True) for p in me.polygons]; me.materials.append(thin); o = put("trail", me, (0, 0, 0), hold); o.visible_shadow = False
        go.append((bead(m, .9, hold), me, soft, r, slips))
    a.wear([hold], (0, 0, 0), bone=a.head)
    def move(t):
        for o, p, n, r, t0, t1 in sit: o.matrix_local = onto(p, n, r * (.25 + .75 * ease(t, t0, t1)) if t1 > t0 else r)
        for o, me, line, r, slips in go:
            f = sum(share * ease(t, t0, t1) for t0, t1, share in slips) * (N - 1); i = min(N - 2, int(f)); w = f - i; p, n = (line[i][c].lerp(line[i + 1][c], w) for c in (0, 1)); n.normalize(); o.matrix_local = onto(p, n, r * (.55 + .45 * ease(t, slips[0][0] - .5, slips[0][0]))); co = []
            for j in range(N):
                q, u = line[j] if j < f else (p, n); u = u.normalized(); down = (V((0, 0, -1)) - u * -u.z).normalized(); side = down.cross(u); wide = r * .5 * (.55 + .45 * j / max(1, f)) * min(1, j / 4) if j < f else r * .3
                for k, h in enumerate((0, .7, 1, .7, 0)): co.extend(q + side * (wide * (k - 2) / 2) + u * (r * .14 * h - .0004))
            me.vertices.foreach_set("co", co); me.update()
    move(0); return move
