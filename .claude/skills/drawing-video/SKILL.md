---
name: drawing-video
description: Turn a topic or a game design document (GDD) into a video of pictures that draw themselves, with Alex's own voice over it. Makes a silent mp4 and a script, then takes Alex's recording and makes the long video, the shorts and the subtitles. Use for "turn this GDD into a video", a theory session, an explainer drawn by hand, "make this into a drawing video", or when Alex sends a voiceover or recording for one.
---

# Drawing videos

Four steps. Alex does two of them. How the files and commands work: `docs/live.md`.

1. **You**: write the session and make the silent mp4 and the script.
2. **Alex**: watches it, and records the voiceover on anything.
3. **Alex**: gives you the recording.
4. **You**: put it in, check it, and hand over the long video and the shorts, with subtitles.

Muck In and every other Wellyboot Games video is in Alex's own voice. Never generate one for those, not even to fill in a missing line. Put them in
`out/4-voiceover-needed/`, and use the `voiceover` skill once they are recorded. Every other brand uses its local voice (`VOICES` in `voice.py`), so steps 2 and 3 are yours: speak the script a sentence
at a time with `voice.speak`, leave out the `>> Your turn` lines, and write the word times to `<name>-heard.json` so that `--voice` does not need
faster-whisper.

## Keep it cheap

`live.py` does the work. You write **one text file** and read what it prints.

- Read this skill, `live/sessions/example.md` and the source document. Not `live.py`, `voiceover.py` or anything else in `live/`.
- Use only the diagrams a session has. Never draw a picture in code unless Alex asks for one.
- Do not open stills or take frames out of videos. Look at the one `.jpg` each command saves.
- Write the whole session in one go, then change single lines.
- A video takes about half as long to make as it is to watch. Run them in the background, and do not keep checking.

## From a game design document

Read it once. Save its text outside the repo, for `--doc`. Then write one session, long unless Alex says otherwise: 14 to 20 pictures, in this order. Leave out what the
document does not have.

| Picture | From | Diagram |
|---|---|---|
| The one-line idea: what is different about it | Concept, point of difference | `compare` |
| The world | Setting | `compare` or `steps` |
| Games like it, and the gap | Market | `list`, by what you do in them. Never their review scores |
| Who you are | Player | `compare` |
| What you actually do | Core loop, session | `loop` |
| One moment of play, from start to finish | First level, first case, prototype | `steps` |
| How it opens up | Story, progression | `steps` or `graph` |
| The places | Levels, map | `stack` or `list` |
| Who runs it, who is against you | Factions, enemies | `compare` or `grid` |
| What happens when it goes wrong | Combat, failure | `stack` |
| The clever bit | Technical approach | `steps` |
| What got cut | Scope | `compare`, or `bars` with real numbers |
| What it will never have | Out of scope | `list` |
| The smallest version | Prototype | `list` |
| What could kill it | Risks | `list` |
| Where I might stop | Gates, milestones | `steps` |
| What I can't decide | Open questions | `list` |

- Say what is built and what is not. If the document marks something as proposed, say "the plan is".
- Leave out money, legal matters, private names, unannounced games and anything marked confidential. If you left something out, tell Alex.
- If a picture gives away the story, tell Alex which one.
- The Train has pictures of its own: see `live-devlog`.

## 1. The session

Ask only for the topic if it is missing. Write `live/sessions/<name>.md`, copying the layout of `live/sessions/example.md`, which has one of every diagram.

- **This repo is public.** A session here can be read before the video is out. If it is private, or Alex wants it kept back, put the file outside the repo and give its path instead of its name.
- One idea a picture. Three to seven pictures, unless Alex wants it long. The headline is what Alex would say, not a topic.
- Pick the diagram by what is being said: an order (`steps`), something that goes round (`loop`), a contrast (`compare`), something that changes (`graph`), what rests on what (`stack`), two questions at once (`grid`), amounts (`bars`), overlap (`venn`). `list` is the last resort.
- Each line is one thing drawn and one or two spoken sentences: first person, short, plain British English. About 2.5 words a second.
- Shown words are a few words, not the sentence being said.
- Each picture must make sense alone, because it may become a short.
- Handwriting (`*`) is the aside or the punchline. One a picture at most. Point it at the line it is about: `* watch this -> Read`.
- Put an icon on the cards when one fits what is said (`@eye`, `@bug`; the list is in `docs/live.md`): all the cards in a picture or none. Never a loose match.
- When something is the wrong way and something the right way, mark them `@bad` and `@good`, and keep to it in every picture. Otherwise leave both out.
- For software, show it: `code` types itself, `x` crosses a line out, and `photo:` puts rings on a screenshot. Check a screenshot for names, emails and keys first. Code must be real and correct, apart from the fault it is there to show.
- A line is drawn on the word that names it. If it should be another word, put `^` in front of that one.
- Write the words to paste as well: `title:`, `post:`, `tags:` and `hashtags:` at the top, and a `post:` under each `## `. End each on one easy question. Tell Alex they are drafts.
- Put the brand at the top: `brand: ideaSquared`, `AdoptDontShop`, `CreatrGrid` or `Wellyboot Games`. Give a video an `end:`, a short question to the viewer.
- For a long video, write 10 to 20 pictures with two or three sentences a line, and end most pictures with a `? question` only Alex can answer. That is where Alex talks off the script, and it is what makes it theirs. A short video needs one or none.
- If it mentions one of our products, follow `docs/marketing-rules.md`: a paid feature has its price in the same picture and in its `post:`, and "free" has its limits.
- Get facts and figures from a source, and tell Alex what it was. Never invent a story or an opinion for Alex: ask, or leave it out. `bars` need real numbers.

Then:

```
python live.py <name> --video --doc <the document as text> --private <a list of words, if the project has one>
```

It stops and says what is wrong if a picture does not fit. Put those lines right, run it again, then look at the `.jpg` once. Check every number it lists.

If Alex scribbled on the live page, add `--pen <the saved file>` to this and to `--voice`.

Send Alex `<name>-wide-silent.mp4` and `<name>-script.txt`. Tell them: record it straight through, in one file. If a line goes wrong, stop and say it again; the first try is cut. The words can change, and the pace is theirs: the drawing follows the voice.

## 2. The recording

Any sound or video file. It needs `pip install faster-whisper` (in a virtual environment if pip refuses).

```
python live.py <name> --voice <recording>
```

Read what it prints:

- **said again**: a first try that was cut. If it was not a mistake, tell Alex.
- **never said**: a line with no voice. Its drawing comes with the line beside it, and a picture with no lines said is left out. Tell Alex, who may have meant it.

Then read the `.srt` next to the long video. Whisper mishears names. Put a wrong word right in `<name>-heard.json`, or in the script if the script is wrong, and run it again: it does not listen twice.

Choose the shorts. Without `--shorts` each is 15 seconds or more. Better: pick the pictures that stand alone and open strongly, `--shorts 2,4-5`. Numbers count the pictures that were said.

Look at `<name>-long.jpg` once before handing over.

## 3. Hand over

Each video has its cover and `post.txt` beside it. Send the mp4s, and say what was cut and what was never said. The subtitles are already in the picture; the `.srt` files are for YouTube. For ideaSquared, or if Alex wants a LinkedIn post, run `python live.py <name> --slides` too and send the PDF and its post words. Do not post anything.
