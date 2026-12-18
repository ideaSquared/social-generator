# Explainer videos

A narrated video of 25 to 40 seconds that explains one thing: a hook, 5 to 9 quick scenes and a question for the comments.
Use it for facts and how-tos. For a joke or a feeling, the short text video (`docs/video.md`) is better.

Everything is made from the draft by code (`explainer.py`). No AI service is called when it is built.

## Set up (once, on each computer that builds)

```
pip install kokoro-onnx
python voice.py        # downloads the voice, about 350 MB, into voice/ (not committed)
```

The voice model also says when each phoneme is spoken, and the captions follow that: each word appears when it is said. A
model downloaded before this (the v1.0 release's `kokoro-v1.0.onnx`) has no such output and still works, with the times
guessed from word lengths; run `python voice.py` again and it fetches the right file over it. A sentence whose words cannot be
matched to the spoken sounds with confidence is guessed too.

Set `KOKORO_DIR` to keep the voice somewhere else. Without it the video is still made, with captions, effects and music but no
narration, and a warning goes with the post. Each brand has its own
line in `VOICES` at the top of `voice.py`. Listen to the voices at https://huggingface.co/spaces/hexgrad/Kokoro-TTS and put the name
of the one you want there.

## The draft

The same format as a text video (`Text-on-screen video`), with `Scenes:` in place of `Beats:`.

```
Hook: Pigs are not dirty. They are overheating.
Scenes:
- stock: pig farm | You sweat when you get hot. A pig barely can.
- art: muddy-pig | So it does something smarter. It jumps in a puddle and wears it.
- compare: Water = Dries off fast > Mud = Stays wet for longer | Water dries off fast. Mud stays wet.
- myth: Pigs love being filthy > Pigs love being cool | But here is the part people get wrong. It is not about the dirt.
- takeaway: Send this to a pig fan > Air con, for sure > Sun cream, maybe | So mud is air con, and maybe sun cream.
Close: Mud bath or cold shower? Pick one.
Visuals:
- art: muddy-pig
Caption: ...
```

Each scene is `type: what is shown | what is said`. What is said is also the caption, a few words at a time. Parts of what is
shown are split by ` > `, and ` = ` gives a part a coloured label.

| Type | Shown | Parts |
|---|---|---|
| `stock` | A Pixabay clip or photo | a search |
| `file` | Your own clip or photo from `media/<Brand>/` | a file name |
| `art` | A drawing from `art/<Brand>/`, built up piece by piece | its name, without `.svg` |
| `count` | A number counting up | `90% of the code` |
| `myth` | MYTH, crossed out, then FACT | myth > fact |
| `compare` | Two cards | one > the other |
| `steps` | Cards arriving in turn | 2 to 4 |
| `takeaway` | A title and a list worth a screenshot | title > 2 to 4 points |

`Visuals:` is optional and only for the hook: one `art:`, `stock:` or `file:` line. `Footnote on asset:` works as in other videos.

The claims check fails a scene it cannot read (`bad-scene`), and warns about a line over 18 words (`long-scene`) or the wrong
number of scenes (`scene-count`). A figure still needs its source.

## Writing one

- About 75 to 100 spoken words in all. Short sentences: each one gets its own small pause.
- The hook opens a question, and the second-to-last scene answers it with the `takeaway`.
- Put a re-hook in the middle ("But here is the part people get wrong"), usually on the `myth`.
- Say no more than the source does. If it says "may", the card says "maybe".
- Check every `stock` scene by eye: a search for `pig in mud` gave a fire.

## Drawings (`art/`)

Drawings are kept in the repository and used again: drawing one costs something once, using it is free. To add one, save
`art/<Brand>/<name>.svg` with `viewBox="0 0 900 900"`, no background, no text, and 3 to 5 top-level `<g>` groups. The first group
shows at once, and the others pop in, in order.
