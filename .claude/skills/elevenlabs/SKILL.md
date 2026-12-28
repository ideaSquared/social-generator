---
name: elevenlabs
description: Write a script for an ElevenLabs narrator and generate it with Eleven v4, then fit it to a video. Use for parody ads and any video that needs a voice that acts (deadpan, whispered, weary, smug), when asked for an ElevenLabs script or voice, "generate the voice", "use Barnaby", or when a local narrator sounds flat. Not for Alex's own voice (voiceover) and not for plain explainers (voice.py).
---

# A narrator who can act

| The video | The voice |
|---|---|
| Parody ads (Meet Bert, Bert: Product Recall) | ElevenLabs, this skill |
| Muck In devlogs and shorts | Alex's own recording: `voiceover`, `muck-in-devlog` |
| Explainers for the other brands | The free local voices in `voice.py` |

Never generate, clone or imitate Alex's voice, or any real person's.

**Default voice: "Barnaby Speed - British English". Default model: Eleven v4 (`eleven_v4`).**

## Write the script

v4 takes its direction from square brackets. Put one before the line it changes.

- Describe the **voice**: `[weary, defeated voice]`, `[breathy, seductive whisper]`. v4 also makes sound effects, so a loose tag such as `[farm]` can come out as a noise.
- No stage directions (`[walks off]`, `[music]`). Sounds and music go in our own mix.
- Pauses: `[long pause]`, `...`, or a new paragraph. `<break>` tags do not work in v4.
- CAPITALS stress a word. One or two in a script, on the joke.
- v4 has two settings: stability (lower acts more) and similarity. There is no speed or style. To speed a line up, cut words.
- Give the narrator a **journey**: polished at the start, worn down by the end. The same tone all through reads as flat, and flat was not funny.
- Leave a beat before and after the punchline, and write one line for a picture with nobody in it ("...Bert?").
- Every claim about the game must be true: check the game repo's `CHANGELOG.md`, and `docs/marketing-rules.md` for prices.
- 45 to 60 spoken words fill about 20 to 25 seconds.

Example, the end of Bert: Product Recall:

    [proud, relieved voice] Bert has now been fixed.

    [long pause] [exhausted, defeated voice] We are recalling Bert.

    [flat, tired voice] Muck In.

## Generate

Uses the ElevenLabs plugin's `creative_*` tools (its own `creative-studio` skill has the details). If they are missing, Alex types `/reload-plugins`.
If they need signing in, Alex runs `claude mcp login plugin:elevenlabs:elevenlabs` in a real terminal: it fails without one.

0. **Check the plan first** with `account_get_usage`. On `free`, stop: free audio is for non-commercial use only, and our posts are marketing. Paid plans
   (Starter and up) allow commercial use. Audio made on the free plan is made again after upgrading, unless ElevenLabs confirms otherwise.
1. Find the voice's id with `creative_list_voices`. Never type an id from memory.
2. **Generations cost credits.** Only generate when Alex has asked for that voice or video. Price a batch first with `estimate_only: true`.
3. `creative_generate_speech` with the whole script in one go, so that the acting carries through, model `eleven_v4`, and `generations_count: 2`. Two takes of a 15 to 25 second script cost about 360 to 550 credits on Starter (it charges for the tags too).
4. Wait with `creative_get_flow_run_status`. Several scripts at once queue behind a "concurrency limit" and retry by themselves: keep waiting. **Never call generate again to retry**: it charges again.
5. The finished status has a `download_url` for each take (it expires in about a day) and the time of every word. Save the takes as `voice/take-1.mp3`, `take-2.mp3` beside the video, with the script as `voice/script.txt`.

If the tools are not there, give Alex the script to paste into the website, and ask for the files under those names.

## Fit it to the video

1. Hear it, through the render queue and with all the takes in one call, because it loads two speech models on the graphics card: `.venv/Scripts/python.exe .claude/skills/voiceover/hear.py <folder>/voice/take-1.mp3` gives the words and times (it writes Bert as "Burt"). A tag read out loud, or a noise, means another take.
2. Find the gaps: `ffmpeg -i take-1.mp3 -af silencedetect=noise=-38dB:d=0.25 -f null -`. Cut in the gaps, never inside a word.
3. Put each line on its shot. The sound, text and rendering are in `parody.py` beside this file: a video's `build.py` is only its cuts, lines, text and music, and it prints any overlap. Copy `out/archive/sent/parodies-1/made/hens-on-strike/build.py`.
   Music: a real track that fits the genre, with `v.track(...)` in `parody.py`, from a strong part of it, and our own hits on top (Alex, 25 Dec 2026: "sounds GREAT"). It stops dead,
   or winds down (`stop='wind'`), where the joke turns back into the farm. Free licences only, preferably CC0; name the track in `post.txt`, with the full credit in every post if it is CC BY.
   Not ElevenLabs music: its Starter plan is for individuals only (music terms of 9 October 2026).
4. Set one level for the whole take. Levelling every line to the same loudness flattens the acting.
   **Film new shots for every video, and re-use clips as little as possible** (Alex, 25 Dec 2026). Never a shot from another parody. Custom sets and gags: Blender, with the game's own models. Anything that shows the game itself: filmed in-game, with the `unity-film` skill, which checks that nothing drives sideways or jumps.
   Blender shots: the `blender-scenes` skill. Tall only: a short gets no wide version (Alex, 25 Dec 2026).
5. **Move the picture to the voice**, not the other way round. Film after the voice exists if you can. An empty, still shot can be held longer; never freeze or slow a moving one.
6. Where the narrator pauses on "...", the next word appears on screen only when it is said (Alex asked for this on 24 Dec 2026). The words before it stay where they are. It takes two entries in `TEXT`: `'It is...|\na duck'` until the word, then `'It is...\na duck'`. The build stops if the second one is missing.
7. **No full stops on screen, ever** (Alex's hard rule, 24 Dec 2026). `no_stops` in `voiceover.py` takes them out; "..." may stay. Two sentences go on two lines.
8. **Film, build and check in one go**, in the background: `python .claude/skills/elevenlabs/make.py out/1-review/<name>`. It films the shots that are missing or older than `set.py` through the render queue, builds, then checks words, loudness (about -14 LUFS), flashes and size, and makes `sheet.jpg`. Read the words against the script and look at the sheet: it cannot tell whether a picture is wrong. A Unity clip that is not there yet stops the build, not the filming.

You cannot hear whether it is funny. Ask Alex to listen, and offer the other take.

Alex may answer in Studio instead of in chat: read `out/1-review/<name>/review.json` (`docs/studio.md`).

## Before it goes out

- `post.txt` says: turn on TikTok's AI-generated content label, and say that the take came from a paid plan.

Sources: [Eleven v4](https://elevenlabs.io/docs/overview/capabilities/text-to-speech/eleven-v4),
[prompting](https://elevenlabs.io/docs/overview/capabilities/text-to-speech/best-practices#prompting-eleven-v4).
