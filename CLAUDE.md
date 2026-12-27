# CLAUDE.md

Builds the drafts in social-publisher into finished images, videos and carousels. Python, with Chrome and ffmpeg. Read
`README.md` first; `docs/` has one page per part, and the skills in `.claude/skills/` cover the bigger jobs.

## Commands

- Test: `python -m unittest discover -s tests`. It needs neither Chrome nor the app. CI runs it on Linux and Windows, so a change
  has to work on both.
- See what a build would take, changing nothing: `python pull.py --dry-run`. Without `--dry-run`, `pull.py` claims real drafts and
  sends the results to the live app, so run it only when asked.
- Check finished assets: `python checks/visual_check.py <out_dir>`, and look at them yourself.

## Working here

- This repo is public. Keep out the import key, API keys, anyone's voice recordings, and the names of games or products that have
  not been announced. Photos, clips and builds stay in the folders that `.gitignore` lists.
- 3D work uses models that are already on this PC: the game's own project first, then the owner's model library. Ask before
  downloading or making one. `.claude/skills/thumbnails/SKILL.md` says where to look.
- AI models go in `B:/AI_models` and 3D models in `B:/models`: see `docs/models.md`.
- Before writing words that mention a product, a price or "free", read `docs/marketing-rules.md`. Prices come from the product's
  own code, not from memory.
- The same draft must always give the same asset, so a build does not call an AI service. A voice from one is made
  beforehand, as its own step.
- Nothing here approves, schedules or publishes a post. The owner does that in social-publisher.
- A new library goes in `requirements.txt` and in the install step of `.github/workflows/checks.yml`, which lists Pillow by hand.
- Output is for a person at a terminal, so it uses `print`. Never print a key.
