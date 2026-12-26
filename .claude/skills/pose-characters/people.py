"""Realistic people for scene.py, from clothes and kit that come without a skeleton: shading, a rig that everything worn follows, stances, and hands that hold.
Made for models of about 1.8 m, in metres, facing -y, arms stretched out in front. Your own set gives the meshes: see "Realistic people" in SKILL.md."""
import sys, math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender-scenes"))
import scene
from scene import *
from mathutils.kdtree import KDTree
from mathutils.bvhtree import BVHTree

# Where each bone starts and ends in the resting body, and what it hangs from. Change this for a body with another rest pose.
BONES = {"pelvis": ((0, .01, .96), (0, .01, 1.1), None), "spine": ((0, .01, 1.1), (0, .02, 1.3), "pelvis"), "chest": ((0, .02, 1.3), (0, .02, 1.54), "spine"), "head": ((0, .01, 1.56), (0, 0, 1.84), "chest")}
for s, x in (("l", 1), ("r", -1)):
    BONES |= {f"upperarm.{s}": ((.185 * x, .03, 1.475), (.335 * x, -.19, 1.41), "chest"), f"lowerarm.{s}": ((.335 * x, -.19, 1.41), (.39 * x, -.43, 1.375), f"upperarm.{s}"), f"hand.{s}": ((.39 * x, -.43, 1.375), (.385 * x, -.6, 1.36), f"lowerarm.{s}"),
              f"thigh.{s}": ((.11 * x, .01, .95), (.15 * x, -.005, .52), "pelvis"), f"shin.{s}": ((.15 * x, -.005, .52), (.19 * x, .03, .1), f"thigh.{s}"), f"foot.{s}": ((.19 * x, .03, .1), (.22 * x, -.15, .03), f"shin.{s}")}
ARMS = [b for b in BONES if b[:-2] in ("upperarm", "lowerarm", "hand")]

# Stances: which way each bone points, as the person sees it (-y is in front, x is their left). For pose() and plant().
STAND = dict(upperarm_l=(.25, -.1, -1), upperarm_r=(-.25, -.1, -1), lowerarm_l=(.05, -.45, -1), lowerarm_r=(-.05, -.45, -1), hand_l=(0, -.4, -1), hand_r=(0, -.4, -1))
CROUCH = dict(lean=(.02, -.26, 1), twist=-26, thigh_l=(.3, -1, -.03), shin_l=(-.02, .12, -1), foot_l=(.15, -1, -.33), thigh_r=(-.42, -.8, -.6), shin_r=(.04, 1, -.26), foot_r=(-.12, -.6, -.9))
SIT = dict(lean=(0, -.12, 1), twist=-30, thigh_l=(.26, -1, -.05), thigh_r=(-.26, -1, -.05), shin_l=(.04, -.05, -1), shin_r=(-.04, -.05, -1), foot_l=(.15, -1, -.33), foot_r=(-.15, -1, -.33))

def bent(t, picture, vector=None, strength=.9):
    """The Normal socket for a normal map, whichever way it was saved. Unity packs x into alpha and leaves red white: read as an ordinary map, that gives black sleeves and mottled faces."""
    i = t.nodes.new("ShaderNodeTexImage"); i.image = bpy.data.images.load(str(picture), check_existing=True); i.image.alpha_mode = "CHANNEL_PACKED"; i.image.colorspace_settings.name = "Non-Color"; L = t.links.new
    if vector: L(vector, i.inputs[0])
    k = t.nodes.new("ShaderNodeNormalMap"); k.inputs["Strength"].default_value = strength; n = min(4000, len(i.image.pixels) // 4); px = i.image.pixels[:n * 4]
    if sum(px[0::4]) / n < .98: L(i.outputs[0], k.inputs["Color"]); return k.outputs[0], i
    def f(op, a, b=0.0, c=0.0):
        m = t.nodes.new("ShaderNodeMath"); m.operation = op
        for j, x in enumerate((a, b, c)): L(x, m.inputs[j]) if hasattr(x, "links") else setattr(m.inputs[j], "default_value", x)
        return m.outputs[0]
    sp = t.nodes.new("ShaderNodeSeparateColor"); L(i.outputs[0], sp.inputs[0]); X, Y = i.outputs[1], sp.outputs[1]; x, y = (f("MULTIPLY_ADD", v, 2.0, -1.0) for v in (X, Y))
    z = f("SQRT", f("MAXIMUM", f("SUBTRACT", 1.0, f("ADD", f("MULTIPLY", x, x), f("MULTIPLY", y, y))), 0.0)); cb = t.nodes.new("ShaderNodeCombineColor")
    for j, v in enumerate((X, Y, f("MULTIPLY_ADD", z, .5, .5))): L(v, cb.inputs[j])
    L(cb.outputs[0], k.inputs["Color"]); return k.outputs[0], i

def islands(o):
    """The loose parts of a mesh, as lists of point numbers. Points split along a seam count as one."""
    vs = o.data.vertices; up = list(range(len(vs))); first, out = {}, {}
    def root(i):
        while up[i] != i: up[i] = up[up[i]]; i = up[i]
        return i
    for v in vs: k = tuple(round(c, 4) for c in v.co); up[root(v.index)] = root(first.setdefault(k, v.index))
    for e in o.data.edges: up[root(e.vertices[0])] = root(e.vertices[1])
    for i in range(len(vs)): out.setdefault(root(i), []).append(i)
    return list(out.values())

class Person(scene.Actor):
    """Person(name, body=[top, trousers, head], kit=[vest...], hats=[helmet...]): meshes in the resting place, already with their materials.
    fingers: {"digit.l.21": (start, end, parent)...}, 1 the thumb to 5, joints 1 to 3; share(point, side) says how much of a hand's point belongs to each finger bone. Without them the hands stay as they are."""
    def __init__(self, name, body, kit=(), hats=(), at=(0, 0, 0), turn=0, fingers=None, share=None):
        self.name, self.person, self.faces, self.head, self.new, self.clips = name, False, {}, "head", [*body, *kit, *hats], {}; self.trousers = body[1]; self.fingers, self.share, self.grips = fingers or {}, share, {}
        a = bpy.data.armatures.new(name); self.rig = put(name, a); bpy.context.view_layer.objects.active = self.rig; bpy.ops.object.mode_set(mode="EDIT")
        for n, (h, t, p) in {**BONES, **self.fingers}.items(): b = a.edit_bones.new(n); b.head, b.tail = h, t; b.parent = a.edit_bones.get(p) if p else None
        bpy.ops.object.mode_set(mode="OBJECT"); self.root = empty(at); self.root.rotation_euler.z = math.radians(turn); self.rig.parent = self.root; self._heat(body)
        for o in body: self.bind(o)
        for o in kit: self.bind(o, kit=True)
        for o in hats: self.bind(o, only="head")
        if kit: self.tuck(body[:2], kit)
        bpy.context.view_layer.update(); scene._cast.append(self); self.held = set(); scene._checks.append(self.check)

    # --- the rig: everything worn takes its weights from one closed body, so it all moves as one
    def _heat(self, body):
        """Blender's heat weights need one closed skin, and clothes are open shells: so join them, close them with a voxel remesh, and weigh that. Weights by distance to a bone make kit float off."""
        bm = bmesh.new()
        for o in body: bm.from_mesh(o.data)
        me = bpy.data.meshes.new("whole"); bm.to_mesh(me); bm.free(); w = put("whole", me); m = w.modifiers.new("r", "REMESH"); m.mode = "VOXEL"; m.voxel_size = .014; bpy.context.view_layer.update()
        solid = bpy.data.meshes.new_from_object(w.evaluated_get(bpy.context.evaluated_depsgraph_get())); w.modifiers.clear(); w.data = solid; keep = set(max(islands(w), key=len))
        bm = bmesh.new(); bm.from_mesh(solid); bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.index not in keep], context="VERTS"); bm.to_mesh(solid); bm.free()
        for n in self.fingers: self.rig.data.bones[n].use_deform = False          # fingers are too thin for the remesh: share() does them
        bpy.ops.object.select_all(action="DESELECT"); w.select_set(True); self.rig.select_set(True); bpy.context.view_layer.objects.active = self.rig; root = self.root.matrix_world.copy(); self.root.matrix_world = Matrix.Identity(4); bpy.context.view_layer.update(); bpy.ops.object.parent_set(type="ARMATURE_AUTO")
        names = [g.name for g in w.vertex_groups]; self.heat = [{names[g.group]: g.weight for g in v.groups} for v in w.data.vertices]; bare = sum(not h for h in self.heat)
        if bare > .02 * len(self.heat): print(f"WEIGHTS: {bare} of {len(self.heat)} points of {self.name} have none: is the body closed, and are BONES inside it?")
        self.tree = KDTree(len(self.heat)); [self.tree.insert(v.co, i) for i, v in enumerate(w.data.vertices) if self.heat[i]]; self.tree.balance(); bpy.data.objects.remove(w); self.root.matrix_world = root
        for n in self.fingers: self.rig.data.bones[n].use_deform = True
        bpy.context.view_layer.update()
    def near(self, p, kit=False):
        got = {}
        for co, i, d in self.tree.find_n(p, 6):
            for n, x in self.heat[i].items(): got[n] = got.get(n, 0) + x / (d + .004) ** 2 * (.35 if kit and n in ARMS else 1)          # a vest follows the chest, hardly the arms
        t = sum(got.values()); return {n: x / t for n, x in got.items() if x / t > .01}
    def bind(self, o, kit=False, only=None):
        """Puts a garment, a piece of kit, or (only="head") a helmet on the rig."""
        o.parent = self.rig; vs = o.data.vertices
        for n in (*BONES, *self.fingers): o.vertex_groups.new(name=n)
        if only: o.vertex_groups[only].add(range(len(vs)), 1, "REPLACE")
        else:
            w = [self.near(v.co, kit) for v in vs]
            for isle in islands(o) if kit or o is not self.new[0] else ():          # a pouch or a holster is stiff: one weight for all of it, or it melts
                size = max(max(vs[i].co[k] for i in isle) - min(vs[i].co[k] for i in isle) for k in range(3))
                if len(isle) > .3 * len(vs) or size > .34: continue
                tot = {}
                for i in isle:
                    for n, x in w[i].items(): tot[n] = tot.get(n, 0) + x / len(isle)
                for i in isle: w[i] = tot
            if self.fingers and not kit:
                for v, x in zip(vs, w):
                    for s in "lr":
                        if x.get(f"hand.{s}", 0) > .01: h = x.pop(f"hand.{s}"); [x.__setitem__(n, x.get(n, 0) + h * k) for n, k in self.share(v.co, s).items()]
            for i, x in enumerate(w):
                for n, k in x.items(): o.vertex_groups[n].add([i], k, "REPLACE")
        mod = o.modifiers.new("rig", "ARMATURE"); mod.object = self.rig; mod.use_deform_preserve_volume = not kit

    def tuck(self, clothes, kit, by=.014):
        """Pulls cloth in where kit lies over it. The two bend a little differently, and without this a shirt shows through the shoulders of a vest."""
        trees = [BVHTree.FromPolygons([v.co for v in o.data.vertices], [p.vertices[:] for p in o.data.polygons]) for o in kit]
        for o in clothes:
            under = {v.index: v.co - v.normal * by for v in o.data.vertices if any(t.ray_cast(v.co - v.normal * .02, v.normal, .06)[0] for t in trees)}
            for i, c in under.items(): o.data.vertices[i].co = c

    # --- stances
    def pose(self, ground=True, lean=None, twist=0, **ways):
        """lean: which way the back points up. twist: degrees, shared by spine and chest. The rest: bone=(x, y, z), which way it points. upperarm_l is upperarm.l."""
        for b in self.rig.pose.bones: b.matrix_basis = Matrix.Identity(4)
        bpy.context.view_layer.update()
        if lean:
            for b in ("spine", "chest"): self.aim(b, lean)
        if twist: self.turn(yaw=twist * .45, bone="spine"); self.turn(yaw=twist * .55, bone="chest")
        for n in BONES:
            if (k := n.replace(".", "_")) in ways: self.aim(n, ways[k])
        bpy.context.view_layer.update()
        if ground: self.ground()
    def feet(self):
        """How high each boot's lowest point is, in the world."""
        dg = bpy.context.evaluated_depsgraph_get(); o = self.trousers; e = o.evaluated_get(dg); m = e.matrix_world; g = {x.index: x.name for x in o.vertex_groups}; low = dict(l=9, r=9)
        for raw, v in zip(o.data.vertices, e.data.vertices):
            n = g[max(raw.groups, key=lambda x: x.weight).group]
            if n.startswith("foot"): low[n[-1]] = min(low[n[-1]], (m @ v.co).z)
        return low
    def ground(self, z=0): self.root.location.z += z - min(self.feet().values()); bpy.context.view_layer.update()
    def plant(self, **pose):
        """Finds the lead (left) thigh's slope that puts both boots on the floor. Gives back the pose to use from then on, with ground=False."""
        a, b = -.6, .4
        for _ in range(9): k = (a + b) / 2; pose["thigh_l"] = (*pose["thigh_l"][:2], k); self.pose(**pose); f = self.feet(); a, b = (a, k) if f["l"] > f["r"] else (k, b)
        if abs(f["l"] - f["r"]) > .01: print(f"FLOATS: a boot of {self.name} is {abs(f['l'] - f['r']) * 100:.0f} cm off the floor")
        return pose

    def look(self, way=(0, -1, 0), nod=0, tilt=0, crane=0):
        """Turns the head to face a direction, whatever the back does under it. turn() comes on top of the twist of the back, looks past what they aim at. crane: 1 pushes the neck out, forward and down, as people do to get their cheek onto a stock."""
        bpy.context.view_layer.update(); b = self.rig.pose.bones["head"]; w = V(way); r = Matrix.Rotation(math.atan2(w.x, -w.y), 4, "Z") @ Matrix.Rotation(math.radians(tilt), 4, "Y") @ Matrix.Rotation(math.radians(nod), 4, "X")
        n = r @ b.bone.matrix_local.to_3x3().to_4x4(); rest = b.parent.matrix @ b.parent.bone.matrix_local.inverted() @ b.bone.matrix_local; n.translation = rest.translation + (V((w.x, w.y, 0)).normalized() * .05 + V((0, 0, -.045))) * crane; b.matrix = n; bpy.context.view_layer.update()
    def solids(self, names=None, give=.02, arms=False):
        """The person as they are now, without the arms unless asked: [(mesh, tree in the world, how deep something may press in)]. Cloth gives, a face does not."""
        bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get(); out = []
        for k, o in enumerate(self.new):
            if names and o not in names: continue
            e = o.evaluated_get(dg); m = e.matrix_world; arm = {g.index for g in o.vertex_groups if g.name in ARMS or g.name in self.fingers}; limb = {v.index for v in o.data.vertices if sum(g.weight for g in v.groups if g.group in arm) > .3}
            out.append((o, BVHTree.FromPolygons([m @ v.co for v in e.data.vertices], [p.vertices[:] for p in o.data.polygons if arms or not limb.issuperset(p.vertices)]), (.0 if give < .02 else .006) if self.stiff(o) else give))
        return out
    def stiff(self, o): i = o.vertex_groups["head"].index; return all(any(g.group == i and g.weight > .3 for g in v.groups) for v in list(o.data.vertices)[::40] if v.co.z > 1.66) and max(v.co.z for v in o.data.vertices) > 1.75
    def through(self, points, solids=None):
        """How far points go into the person, more than they may: [(mesh, metres)]."""
        ways = [V(d).normalized() for d in ((.31, .87, .38), (-.72, .21, .66), (.12, -.55, .83))]; out = []
        for o, tree, may in solids or self.solids():
            deep = 0
            for p in points:
                near = tree.find_nearest(p, .15)
                if near[0] is None or near[3] <= max(may, deep): continue
                for d in ways:
                    at, n = p, 0
                    while (h := tree.ray_cast(at, d))[0] is not None and n < 40: at = h[0] + d * 1e-4; n += 1
                    if n % 2 == 0: break
                else: deep = near[3]
            if deep: out.append((o, deep))
        return out
    def seat(self, points, butt, sight, way, eye=(-.032, -.095, 1.715), nods=(4, 9, 14, 19), tilts=(4, 10, 16), aim=True, front=None):
        """Where a rifle goes: its butt against the right shoulder, the eye behind the sights, and none of it in the face, the helmet or the vest. points, butt and sight are in the rifle's own space (its barrel along -y, z up).
        Pose first. Gives back (butt from the shoulder joint: to their right, forward, up; nod; tilt). It searches, so once, before frame(). aim=False: lowered, so only the shoulder counts. front: where the left wrist is on the rifle, so that the arm can reach it."""
        m = self.rig.matrix_world; s = m @ self.rig.pose.bones["upperarm.r"].head; q = self.root.matrix_world.to_3x3(); d = V(way).normalized(); R = d.cross(V((0, 0, 1))).normalized(); U = R.cross(d); turn = q @ Matrix((-R, -d, U)).transposed()
        far = m @ self.rig.pose.bones["upperarm.l"].head; arm = (self.rig.pose.bones["upperarm.l"].length + self.rig.pose.bones["lowerarm.l"].length) * .985
        hard = [o for o in self.new if self.stiff(o)]; soft = self.solids([o for o in self.new if o not in hard], .01); best = (9e9,)
        for nod in nods:
            for tilt in tilts:
                self.look(way, nod, tilt, crane := 1 if aim else 0); b = self.rig.pose.bones["head"]; e = m @ b.matrix @ b.bone.matrix_local.inverted() @ V(eye); solids = self.solids(hard) + soft; tries = []
                for a in range(-4, 5):
                    for f in range(0, 9 if aim else 15):
                        for u in range(-5 if aim else -10, 3 if aim else 2):
                            o = (a * .02, f * .02, u * .02); at = s + q @ (R * o[0] + d * o[1] + U * o[2]); off = turn.inverted() @ (e - at) - (V(sight) - V(butt)); line = math.hypot(off.x, off.z) if aim else 0
                            short = max(0, (at + turn @ (V(front) - V(butt)) - far).length - arm) if front else 0; tries.append((line + 6 * short + .3 * abs(o[0]) + .5 * abs(o[2] - .02) + .15 * abs(o[1] - .06) + .0008 * (nod + tilt), o, at))
                for cost, o, at in sorted(tries, key=lambda x: x[0]):
                    if cost >= best[0]: break
                    cost += .8 * abs(min(t.find_nearest(at)[3] or 9 for _, t, _ in soft))          # the butt rests on them
                    if cost < best[0] and not self.through([at + turn @ (p - V(butt)) for p in points], solids): best = (cost, o, nod, tilt)
        if len(best) == 1: raise SystemExit(f"{self.name}: no place for the rifle that is not inside them. Turn the body more (twist), or lean less")
        self.look(way, *best[2:], crane); return best[1:]

    # --- hands
    def reach(self, side, wrist, pole=(0, 0, -1), hand=None):
        """Two-bone arm: the wrist goes to a point in the world, the elbow towards pole. Gives back how far it falls short, in metres."""
        bpy.context.view_layer.update(); w = self.rig.matrix_world; pb = self.rig.pose.bones; q = self.root.matrix_world.to_quaternion()
        s = w @ pb[f"upperarm.{side}"].head; a = pb[f"upperarm.{side}"].length; b = pb[f"lowerarm.{side}"].length; d = V(wrist) - s; far = d.length; n = min(far, (a + b) * .995); d.normalize()
        k = (a * a + n * n - b * b) / (2 * n); h = math.sqrt(max(0, a * a - k * k)); p = q @ V(pole); p = (p - d * p.dot(d)).normalized(); elbow = s + d * k + p * h; inv = q.inverted()
        self.aim(f"upperarm.{side}", inv @ (elbow - s)); bpy.context.view_layer.update(); self.aim(f"lowerarm.{side}", inv @ (s + d * n - elbow)); bpy.context.view_layer.update()
        if hand: self.aim(f"hand.{side}", hand)
        return far - n
    def grip(self, side, at, bar, fingers, face, thick, trigger=False):
        """Closes a hand round a bar, once, in the space of the thing held. at: a point on the bar's middle, under the knuckles. bar: the way it runs. fingers: the way they point before they close. face: the way the palm faces.
        thick: from its middle to its surface. trigger: the first finger stays nearly straight. Gives back what hold() needs: where the hand is on the thing, and how each finger is bent."""
        B = self.rig.data.bones; at, bar, N = V(at), V(bar).normalized(), V(face); N = (N - N.dot(bar) * bar).normalized(); F = V(fingers); F = (F - F.dot(N) * N).normalized(); A = F.cross(N)
        name = lambda d, j: f"digit.{side}.{d}{j}"; H = B[f"hand.{side}"].head_local; k = lambda d: B[name(d, 1)].head_local; mid = sum((k(d) for d in range(2, 6)), V()) / 4
        f = (mid - H).normalized(); n = (k(2) - k(5)).cross(k(3) - H) * (1 if side == "r" else -1); n = (n - n.dot(f) * f).normalized(); a = f.cross(n)
        Q = Matrix((F, N, A)).transposed() @ Matrix((f, n, a)); put_ = Matrix.Translation(at - N * (thick + .02) + F * .012) @ Q.to_4x4() @ Matrix.Translation(-mid)          # from the resting body to the thing
        off = lambda p: ((p - at) - (p - at).dot(bar) * bar).length; basis, miss = {}, []
        def bend(d, turns):          # turns: a matrix for each joint. Gives back the points of the finger, on the thing
            p, T = [], put_.copy()
            for j, r in enumerate(turns, 1): h = B[name(d, j)].head_local; T = T @ Matrix.Translation(h) @ r.to_4x4() @ Matrix.Translation(-h); p.append((T @ h, T @ B[name(d, j)].tail_local))
            return p
        def keep(d, turns):
            for j, r in enumerate(turns, 1): m = B[name(d, j)].matrix_local.to_3x3(); basis[name(d, j)] = (m.inverted() @ r @ m).to_4x4()
        for d in range(2, 6):
            deg = [0, 0, 0]
            for j, most in enumerate((85, 95, 60)):
                if trigger and d == 2: most *= .22
                while deg[j] < most:
                    s, e = bend(d, [Matrix.Rotation(math.radians(x), 3, a) for x in deg])[j]
                    if min(off(s.lerp(e, .5)), off(e)) < thick + .011: break
                    was = off(e); deg[j] += 3; now = off(bend(d, [Matrix.Rotation(math.radians(x), 3, a) for x in deg])[j][1])
                    if j and now > was: deg[j] -= 3; break          # past its nearest point
            turns = [Matrix.Rotation(math.radians(x), 3, a) for x in deg]; keep(d, turns)
            if not (trigger and d == 2): miss.append(min(off(x) for p in bend(d, turns)[1:] for x in (p[0].lerp(p[1], .5), p[1])) - thick - .011)
        first = Q @ (k(2) - mid) + at; near = at + (first - at).dot(bar) * bar; goal = near + (N * .75 - F * .66) * (thick + .011); turns = [Matrix.Identity(3)] * 3          # the thumb goes over the other side
        for _ in range(40):
            for j in (2, 1, 0):
                p = bend(1, turns); inv = Q.inverted(); base = Matrix.Identity(3)
                for r in turns[:j]: base = base @ r
                u, v = p[2][1] - p[j][0], goal - p[j][0]; x = u.cross(v)
                if x.length > 1e-7: r = Matrix.Rotation(min(u.angle(v), math.radians(2)), 3, (base.inverted() @ inv @ x).normalized()); turns[j] = r @ turns[j]
        keep(1, turns)
        if max(miss) > .015: print(f"GRIP: a finger of {self.name}'s {side} hand is {max(miss) * 1000:.0f} mm off what it holds")
        return put_ @ B[f"hand.{side}"].matrix_local, basis
    def hold(self, thing, grips, poles=dict(r=(-1, .1, -.85), l=(.12, 0, -1))):
        """Both arms go to where the grips are on the thing, wherever it is now: move the thing, then call this, every frame. The hands never slide on it. grips: {"r": grip(...), "l": grip(...)}"""
        bpy.context.view_layer.update(); W = thing.matrix_world.copy(); told = self.__dict__.setdefault("told", set()); inv = self.rig.matrix_world.inverted()
        for side, (m, basis) in grips.items():
            short = self.reach(side, (W @ m).translation, poles[side]); b = self.rig.pose.bones[f"hand.{side}"]; want = inv @ W @ m; want.translation = b.head.copy(); b.matrix = want; bpy.context.view_layer.update()
            fore = self.rig.pose.bones[f"lowerarm.{side}"]; wrist = math.degrees((fore.tail - fore.head).angle(b.tail - b.head))
            for bad, what in ((short > .01, f"SHORT: {self.name}'s {side} hand is {short * 100:.0f} cm from its grip: bring it nearer"), (wrist > 70, f"WRIST: {self.name}'s {side} wrist bends {wrist:.0f} degrees: move its elbow or turn the grip")):
                if bad and (side, what[:5]) not in told: told.add((side, what[:5])); print(what)
            for n, x in basis.items(): self.rig.pose.bones[n].matrix_basis = x
        bpy.context.view_layer.update()
        self.held.add(thing)
    def check(self, name, t):
        """For stills: what they hold against everybody, and their own body against everybody else."""
        mine = {o: [o.matrix_world @ v.co for v in list(o.data.vertices)[::3]] for h in self.held for o in [h, *h.children_recursive] if o.type == "MESH"}; dg = bpy.context.evaluated_depsgraph_get()
        body = [e.matrix_world @ v.co for o in self.new for e in [o.evaluated_get(dg)] for v in list(e.data.vertices)[::5]]
        for who in [a for a in scene._cast if isinstance(a, Person)]:
            solids = who.solids(arms=who is not self)
            for o, deep in who.through([p for ps in mine.values() for p in ps], solids): print(f"{name} {t:.2f}  THROUGH: what {self.name} holds goes {deep * 1000:.0f} mm into the {o.name.split('_lod')[0]} of {who.name}")
            if who is not self:
                for o, deep in who.through(body, solids): print(f"{name} {t:.2f}  THROUGH: {self.name} goes {deep * 1000:.0f} mm into the {o.name.split('_lod')[0]} of {who.name}")

# --- a rifle
class Rifle:
    """A rifle and how it is held. thing: the empty its parts hang from, barrel along -y, z up, metres. sight: the rear sight, on the rifle. grips: what grip() needs for each hand, without the side.
    rest() finds where it goes on somebody who is posed: once for aiming and, if it is ever lowered, once for that. Then aim() every frame."""
    def __init__(self, who, thing, sight, right, left):
        self.who, self.thing, self.sight, self.seats, self.lowest = who, thing, V(sight), {}, 1; self.grips = {"r": who.grip("r", *right, trigger=True), "l": who.grip("l", *left)}; bpy.context.view_layer.update(); inv = thing.matrix_world.inverted()
        ps = [inv @ o.matrix_world @ v.co for o in thing.children_recursive if o.type == "MESH" for v in o.data.vertices]; y = max(p.y for p in ps); z = [p.z for p in ps if p.y > y - .02]; self.butt = V((0, y, (min(z) + max(z)) / 2)); self.back = [p for p in ps if p.y > -.1 and p.z > -.06][::3]; self.all = ps[::17]
    def way(self, way, low): return (V(way) + V((.3, 0, -.75)) * low).normalized()
    def rest(self, way=(0, -1, 0), low=0, aim=None):
        aim = low < .5 if aim is None else aim; more = {} if aim else dict(nods=(4,), tilts=(0,))
        if not aim: self.lowest = max(low, .01)
        for _ in range(2): self.seats[aim] = self.who.seat(self.back if aim else self.all, self.butt, self.sight, self.way(way, low), aim=aim, front=self.grips["l"][0].translation, **more); self.aim(way, low)          # twice: the arms pull the cloth along
    def aim(self, way=(0, -1, 0), low=0):
        """The rifle points this way, as they see it, with both hands on it. low: 0 aims, 1 is lowered, and in between it moves from one to the other. Gives back the nod, tilt and crane for look()."""
        w = self.who; bpy.context.view_layer.update(); m = w.root.matrix_world.to_3x3(); s = w.rig.matrix_world @ w.rig.pose.bones["upperarm.r"].head; A = self.seats.get(True) or self.seats[False]; B = self.seats.get(False) or A; k = min(1, low / self.lowest) if True in self.seats else 1
        d = self.way(way, low); R = d.cross(V((0, 0, 1))).normalized(); U = R.cross(d); o = V(A[0]).lerp(V(B[0]), k); at = s + m @ (R * o.x + d * o.y + U * o.z)
        self.thing.matrix_world = Matrix.Translation(at) @ (m @ Matrix((-R, -d, U)).transposed()).to_4x4() @ Matrix.Translation(-self.butt); w.hold(self.thing, self.grips); return A[1] * (1 - k) + B[1] * k, A[2] * (1 - k), 1 - k if True in self.seats else 0
