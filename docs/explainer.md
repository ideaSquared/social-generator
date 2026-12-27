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

Set `KOKORO_DIR` to keep the voice somewhere else (on the owner's PC `voice/` is a link: see `models.md`). Without it the video is still made, with captions, effects and music but no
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
| `ink` | Your own clip, with marks drawn over it by hand as the words are said: arrows, rings, notes. See below | a clip in `media/<Brand>/`, with a `.svg` of the same name beside it |
| `art` | A drawing from `art/<Brand>/`, built up piece by piece | its name, without `.svg` |
| `count` | A number counting up | `90% of the code` |
| `myth` | MYTH, crossed out, then FACT | myth > fact |
| `compare` | Two cards | one > the other |
| `steps` | Cards arriving in turn | 2 to 4 |
| `takeaway` | A title and a list worth a screenshot | title > 2 to 4 points |
| `send` | Something travels down a line from one card to another | from > to > what is sent, and optionally > who is watching |
| `loop` | Cards on a ring with a dot running round it | 3 or 4 |
| `timeline` | A line drawn down the page with stops on it | 3 to 5 |
| `stack` | Blocks falling into a pile, the first at the bottom, then framed | 2 to 4 |

The last four move all the way through, so use two or three of them in a video. In `send`, ` = ` picks a picture instead of a label:
`send: phone = You > server = Website > key = Signed answer > eye = Snooper`. The pictures are `phone`, `laptop`, `server`, `person`,
`key`, `lock`, `unlock`, `eye` and `file`.

`Visuals:` is optional and only for the hook: one `art:`, `stock:` or `file:` line. `Footnote on asset:` works as in other videos.

The claims check fails a scene it cannot read (`bad-scene`), and warns about a line over 18 words (`long-scene`) or the wrong
number of scenes (`scene-count`). A figure still needs its source.

## The longer TikTok cut

Start a scene with `+` instead of `-` and it is only in a second, longer video for TikTok, `video_long.mp4`, in its place among the
others. Without the `+` scenes the video must still make sense. Aim for 61 to 75 seconds: that is about five extra scenes, or 150 to 190
words in all. `package.py` gives the longer video to TikTok and the short one to every other platform. The app takes one video
for a whole post, the short one when there is a choice, so upload the TikTok cut by hand (`docs/uploads.md`).

## Writing one

- Give it an Asset ID nothing else has: `<brand>-N01` and so on (N for narrated). `X` numbers are posts for X.

- About 75 to 100 spoken words in all. Short sentences: each one gets its own small pause.
- The hook opens a question, and the second-to-last scene answers it with the `takeaway`.
- Put a re-hook in the middle ("But here is the part people get wrong"), usually on the `myth`.
- Say no more than the source does. If it says "may", the card says "maybe".
- Check every `stock` scene by eye: a search for `pig in mud` gave a fire.

## Drawings (`art/`)

For something no scene type can show, ask an agent for a custom moving scene: `/custom-scene`, or paste
`.claude/skills/custom-scene/SKILL.md` with its brief filled in. `python explainer.py art/<Brand>/<name>.svg` draws eight moments of it to check.

Drawings are kept in the repository and used again: drawing one costs something once, using it is free. To add one, save
`art/<Brand>/<name>.svg` with `viewBox="0 0 900 900"`, no background, no text, and 3 to 5 top-level `<g>` groups. The first group
shows at once, and the others pop in, in order.

## Ink: hand-drawn marks over a clip

The liveliest look for a game: real footage behind every line, cut to the words, with the joke or the point drawn on top.

- `clip.svg` is 1080 x 1920, the whole picture. The spoken words sit at 1110 to 1510 down, so draw above that.
- A `<path data-at="w3" pathLength="1" .../>` or `<text data-at="w3" ...>` is drawn when word 3 of the line is said, counting from 0. `w3+.2` is a little
  later, and a plain number is seconds. `--for` on a group around it is how long it takes. The lines wobble by themselves.
- `<g class="part" data-out="w8">` takes everything in it away again, for when the clip cuts. `<g class="pop" data-at="w5">` pops in whole: a speech bubble, a coin.
- The clip must be at least as long as its line, or it freezes. One under 1.5 seconds longer plays from its start, so cuts inside it land on the words.
- `Visuals:` can start with `- ink: hook.mp4`, and `- end: close.mp4` puts a clip behind the closing question.
- If the clip an `ink` line names is missing, or has no `.svg` beside it, the build warns and makes that scene without marks:
  marks are never drawn over a different clip.
