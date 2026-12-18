---
name: custom-scene
description: Draw a custom moving picture (an animated SVG in art/<Brand>/) for an explainer video, when none of the ready-made scene types can show the idea. Use when asked for a custom scene, custom art, a moving diagram or an animated drawing for an explainer.
---

# Draw a custom moving scene

This page is also a prompt: an agent with no access to this repository can be given all of it, with the brief filled in, and
asked to reply with only the SVG. Save the reply as `art/<Brand>/<name>.svg`.

First check that `send`, `loop`, `timeline`, `stack`, `steps`, `compare`, `myth` or `count` cannot show it (`docs/explainer.md`):
those cost nothing. A drawing is kept and used again, so draw the idea, not one post.

## The brief

- Brand: AdoptDontShop, ideaSquared, CreatrGrid or Wellyboot Games
- Name: lower-case letters, digits and dashes
- What is said over it: the exact line, about 3 to 6 seconds
- What must be seen: what is there at the start, what moves, and how it looks at the end

## Rules for the file

- One `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 900">`. It is shown about 800 pixels wide on a phone, over the
  brand's dark background, with the spoken words underneath. Leave the background empty.
- Keep everything that matters, at every moment, between 40 and 860 on both axes. Nothing may be cut off.
- Big shapes: no line thinner than 10, nothing important smaller than 80. Three to six objects at most. Flat colours.
- Words only where the picture needs them (a name on a button, an address): `font-weight="700"`, at least 44 high, no
  `font-family` (the brand's font is used). About 25 letters fit across the whole picture at that size, so keep an address short. No claims, figures, brand names or logos: the checks cannot read a picture.
- No `<script>`, `<image>`, `<foreignObject>`, `<animate>` or other SMIL tags, no links, and nothing loaded from elsewhere.

## Rules for the movement

- Put one `<style>` in the svg with `@keyframes` and classes. Only CSS animations: they are stopped and moved to each frame's time.
- The scene's length changes with the voice, so never write seconds for the story. `--len` is the length of the scene:
  `animation: fly calc(var(--len) * .3) ease-in-out calc(var(--len) * .2) both` runs from 20% to 50% of it.
- One element, one story animation. For something that goes out and comes back, use one set of keyframes with percentages over the
  whole `var(--len)`: a second animation on the same element shows its first frame too early.
- Every one-off animation needs `both`. Small endless movement (a float, a blink) may use seconds and `infinite`.
- The first frame must already show something. The main thing happens by 60%, and the last 20% holds the finished picture,
  so it can be read. Something small keeps moving all through.
- Move with `transform` and `opacity`. Top-level groups turn and grow about their own centre; inside them, set
  `transform-box: fill-box; transform-origin: center` yourself. Do not put a `transform` attribute and a CSS `transform` on the
  same element: the CSS one wins. Put one on a group around it.

## Colours

| Brand | Background | Accent | Light | Dark | Strong |
|---|---|---|---|---|---|
| AdoptDontShop | dark red | `#fda4af` | `#fff1f2` | `#4c0519` | `#be123c` |
| ideaSquared | navy | `#f5a524` | `#f7f6f2` | `#08182a` | `#b45309` |
| CreatrGrid | purple | `#f9a8d4` | `#ffffff` | `#2e1065` | `#7c3aed` |
| Wellyboot Games | dark green | `#f2b632` | `#f6f1e4` | `#13261b` | `#8a4b12` |

Green `#22c55e` for yes and red `#ef4444` for no, always with a tick or a cross as well. Put a tick or cross
where it covers no words.

## Check it

In this repository:

```
python explainer.py art/<Brand>/<name>.svg       # writes <name>.preview.png: eight moments, left to right, top to bottom
python -m unittest tests.test_explainer.Art
```

Open the picture and look at all eight (each is a third of the real size). Is the idea clear with the sound off? Is anything cut off, overlapping, or too small for
a phone? Fix it and look again. Then use it in a draft: `- art: <name> | <what is said>`.
