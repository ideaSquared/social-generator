# Where models live

Two folders on the owner's PC, shared by every project. Nothing from either is committed: this repo is public.

| Folder | What goes in it |
|---|---|
| `B:/AI_models` | AI models: speech to text, voices, telling people apart, cutting out backgrounds, language models |
| `B:/models` | 3D models and their textures, one folder per game |

Each has a `README.md` that lists what is inside. Add a line there when you add a model.

## AI models

| Folder in `B:/AI_models` | Used by | Where the tool looks |
|---|---|---|
| `huggingface/hub` | faster-whisper: `voiceover`, `gaming-short`, `drawing-video`, `voiceover.py` | `~/.cache/huggingface/hub` |
| `torch` | the word timing in `voiceover` | `~/.cache/torch/hub/checkpoints` |
| `kokoro` | `voice.py` | `voice/` in this repo, or `KOKORO_DIR` |
| `speaker` | `gaming-short/people.py` | `voice-model.onnx` in the people folder |

The tools still look where they always did. Those folders are links (Windows junctions) to `B:/AI_models`, and the speaker model is a
hard link, so nothing needs a setting and a model downloaded later lands in the right place by itself. On another computer there are no
links, and the tools use their usual folders.

- Ask before downloading a model. Look in `B:/AI_models` first.
- To clear one of the linked folders, remove the link only: `rmdir voice`. Deleting what is inside deletes the shared model.
- A new checkout has no `voice/` folder. Link it instead of downloading again: `mklink /J voice B:\AI_models\kokoro` (in `cmd`).

## 3D models

Look in this order: the game's own project, then `B:/models`, then what an earlier video made. `.claude/skills/thumbnails/SKILL.md` has the
detail, and `THUMBNAIL_MODELS` changes the folder for that skill.

- Models taken out of a game go in `B:/models/<game>/`. The scripts that took them out, and the renders, stay in their own work folder.
- Ask before downloading, buying or making one.
- Models of our own games stay in the game's repo. That is the original; do not keep a second copy here.
