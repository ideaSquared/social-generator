# Writing videos people watch to the end

The renderer already gives a video its best chance: the hook is readable on the first frame, the words land one at a time
(about 6 a second), scenes cut on the beat, and the logo waits until the end. What decides whether anyone watches is the
**script**. This is the playbook for the drafting task and for anyone writing a draft by hand.

The platforms count one thing above all: how many people are still watching at the end, and how many watch it again.
Everything below serves that.

## The hook (the first 1.5 seconds)

The hook is a promise or a problem, never an introduction. It has up to 10 words, and `claims_check` warns on a hook that
opens like an ad or a greeting (`weak-hook`).

Use one of these shapes:

| Shape | Example | Why it works |
|---|---|---|
| **Open loop**: a result with the story withheld | `The pig always wins.` | Viewers stay to learn why |
| **Callout**: names the viewer's mistake | `Your content calendar is lying to you.` | It is about them, and they want to disagree |
| **Choice question**: easy to answer in your head | `Would you adopt the dog in the back?` | Answering takes the whole video |
| **Contrarian**: a normal thing, said backwards | `Nobody asked for this feature. We shipped it anyway.` | A small surprise |
| **Specific, concrete**: a noun you can picture | `This dog has sat by the door for a month.` | Pictures beat claims |

Rules:

- Open on the thing, not on us. "We" in a hook is fine only when something odd follows.
- Specific beats general: a dog, a pig, a calendar, never "pets", "games", "content".
- No greeting, no "Introducing", no "Did you know", no "Here's why".
- Do not give the answer in the hook. A hook that is fully answered is a swipe.
- Any figure in a hook needs a source in the footnote (the claims check enforces this), so prefer a picture to a number
  unless the number is real and strong.

## The beats (the middle)

3 or 4 beats of up to 8 words. Each one must do a job:

1. **Raise the stakes or deepen the question.** Do not repeat the hook in other words.
2. **A turn.** One beat that changes direction ("It rolls in the wallow.", "So we..."), so the video is not a list.
3. **Hold something back** until the last beat: the answer, the reveal, the name. Viewers watch for it.

Write short, plain words that read in a glance. One idea per beat. Cut every word that does not move the story.

## The close (the last 2.4 seconds)

The close is the end card, and the logo is there. It is a **loop or a single next step**, never both:

- **Loop**: end on a line that sends the viewer back to the hook (`Now watch it again.`, `Look at the dog in the back.`).
  A replay counts as watch time, so loops win.
- **Next step**: one verb, one place (`Find yours at AdoptDontShop.`, `Follow the build.`). Never "like, share and subscribe".

## The caption (the words under the video)

The video gets the click, the caption gets the comment. Put the engagement bait in the caption, not the video:

- First line is its own hook (it shows before "more"). Do not repeat the video's hook.
- End with **one question that has an easy answer**: a pick between two, a name, a yes or no. `Cat or dog person?` gets
  more comments than `What do you think?`.
- At most 6 hashtags (the claims check warns past that), and put the specific ones first.

## What each brand can say

| Brand | The angle that travels | Careful |
|---|---|---|
| **AdoptDontShop** | The overlooked dog, the shy one, the "second look". Warm, never guilt. | Never use a stock animal as if it were up for adoption; never a figure without a source. |
| **ideaSquared** | Building in the open: the honest numbers, the small wins, the dumb mistakes. | A claim of results needs the figure and its source in the footnote. |
| **CreatrGrid** | A shared pain of creators ("the calendar lies", "nobody owns the post"), then one clean fix. | No emoji (the claims check warns). Name the problem before the product. |
| **Wellyboot Games** | The physical comedy of Muck In: the chase, the mud, the pig. Show, do not explain. | Keep it a game's joke: no promise of a release date that is not set. |

## Before you ship a draft

- [ ] Does it pass `docs/marketing-rules.md`? Paid things show their price, and "free" shows its limits.
- [ ] Could the hook be said to a stranger on the street and make them look up?
- [ ] Does the video give something away only in the last beat?
- [ ] Is every scene's picture something you can **see** (the `Visuals:` line says what), not a mood?
- [ ] Does the close loop or give one next step?
- [ ] Does the caption end in one easy question?
- [ ] `python checks/claims_check.py posts.csv` shows no warnings.
