"""The ParagonJenko look. The same on every thumbnail: badge top left, words bottom left (small cream line over a big accent line), hero on the right, this camera.
Each game brings its own: font, accent colour and models.
Face layout: the creator's photo on the left (face.py puts it in), glowing words on the right, the game's character above them."""
import json
from kit import *
GAMES = json.loads((PRIVATE / "looks.json").read_text(encoding="utf-8"))          # name: font (in PRIVATE/fonts), accent and glow colours, wear (a texture in the model library, for worn letters)


def words(small, big, game):
    g = GAMES[game]; cream = material("Cream", colour=(.95, .9, .8), rough=(.45, .45)); hot = material("Accent", colour=g["accent"], rough=(.35, .35), glow=.25)
    hot.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (*g["glow"], 1)
    b = title(big, 1.28, (-.58, .2, 0), hot, .14, font=g["font"]); bpy.context.view_layer.update()
    title(small, 1.28, (-.58, .15, b.dimensions.y + .06), cream, .04, font=g["font"])          # thin, front level with the big line: thick pale sides look like blur


def stage():
    return camera((0, -2.2, .56), (0, 0, .5), 32, focus=2.2, fstop=11)


def shoot(path, final=False):
    render(path, final, look="AgX - Very High Contrast", exposure=.15)


def worn(name, colour, em, glow, tex):
    """lettering worn with one of the game's own surfaces"""
    t = material(name, colour=colour, rough=(.35, .35), glow=glow); n = t.node_tree; b = n.nodes["Principled BSDF"]; b.inputs["Emission Color"].default_value = (*em, 1)
    c, g, r, x = (n.nodes.new("ShaderNode" + k) for k in ("TexCoord", "TexImage", "ValToRGB", "Mix")); g.image = image(one(tex)); g.projection = "BOX"; g.projection_blend = .2
    lo, hi = r.color_ramp.elements; lo.position, hi.position, lo.color = .12, .42, (.5, .5, .5, 1); x.data_type = "RGBA"; x.blend_type = "MULTIPLY"; x.inputs[0].default_value = .8; x.inputs[6].default_value = (*colour, 1)
    n.links.new(c.outputs["Object"], g.inputs[0]); n.links.new(g.outputs[0], r.inputs[0]); n.links.new(r.outputs[0], x.inputs[7]); n.links.new(x.outputs[2], b.inputs["Base Color"]); return t


def face_words(small, big, game):
    g = GAMES[game]; b = title(big, 1.46, (.545, .2, -.14), worn("Big", g["accent"], g["glow"], .3, g["wear"]), .16, font=g["font"]); bpy.context.view_layer.update()
    return b, title(small, 1.40, (.545, .14, b.dimensions.y - .09), worn("Small", (1, .98, .95), (1, .97, .92), .12, g["wear"]), .07, font=g["font"])


def shoot_face(path, final, letters):
    """the scene, then the words alone in PATH-words.png, so that the photo can go behind them"""
    stage().data.dof.aperture_fstop = 1.6; shoot(path, final); s = bpy.context.scene; s.render.film_transparent = True; s.world = None
    for o in s.objects:
        if o not in letters and o.type != "LIGHT": o.hide_render = True
    shoot(path.replace(".png", "-words.png"), final)
