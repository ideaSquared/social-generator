---
name: talking-scripts
description: Find topics and write fact-checked scripts for videos of Alex talking to the camera, short or long - explainers about AI, tech, staying safe online, misinformation, the news, rescue animals, tech that saves time, and Alex's own opinions, for people who are not technical. Gives one document for each script and a topics sheet that shows where the idea came from, how trendy it is now and how sure the facts are. Use for "more scripts", "what should I talk about", "what's trending", "script this", "add it to the sheet", or to check an old script again before filming. To edit the video afterwards use talking-video. Not for pointers about Alex's own life, which are notes and not scripts, and not for drafts of brand videos (viral-video-drafts).
---

# Scripts for Alex to say to the camera

Topics in, checked scripts out: one document each in Google Drive, and one row each in the topics sheet. Alex picks from the sheet.
Nothing here is committed: scripts live in `out/4-voiceover-needed/13-next-videos/scripts/<category>/` and in Drive. The links to the Drive folder and the sheet are in Claude's memory, or in the prompt of the scheduled task, not here, because this repo is public.

## Order of work

1. **Topics.** Look at what people in the UK read, search and worry about now: BBC and Guardian technology, MoneySavingExpert, Which?, Full Fact, Ofcom, Google's trending searches. Keep the page each idea came from. Check the sheet first: never the same topic twice, unless the news has changed it.
2. **How trendy**: run `trends.py`, below. The rating is never a guess.
3. **Facts before words.** Open the sources and write down what they really say, then write the script from that. The rules, the scores and what goes on screen are in `../talking-video/SKILL.md`, under "Facts and sources: always". For a big batch, give separate agents a group of topics each: they return claims, exact phrases, links and what they could not confirm. Then open the page yourself for every number, date and law, and for anything surprising.
4. **Write** each script as a text file, as below. Long or short: see "How long".
5. **Build**: `script.py` makes the documents and `sheet.csv`. Look at two or three of them as pictures.
6. **Deliver**: upload each document to its category folder in Drive as a Google Doc, then add its row to the sheet with the link. Add rows; never rebuild the sheet, because Alex ticks things off in it.
   A row that a run cannot rate or check stays blank there: say so, never fill it in from a guess.
7. **Say** which three to film first and why, and which have to be checked again on the day.

## How long

| | Short | Long |
|---|---|---|
| Time | 40 to 90 seconds | 4 to 8 minutes, wide, for YouTube |
| Use for | one question with one answer | a story, a "do this with me", or a question whose answer is "it depends" |
| Shape | hook, answer, one thing to do | a hook that says what they will get, then parts (`== Name`) |

Each part of a long one is one whole story, so that it can be cut out as a Short later. Do not stretch a short one: if the parts repeat each other, it is a short one.

## A long video and its Shorts: one script

The Shorts that send people to a long video are cut out of it. Never write them as scripts of their own: Alex films once, and we edit the bits together. One document, one row in the sheet.

- The last part is called `== Lines for the Shorts`, exactly. It has only what the long video does not say already: a first line and a last line for each Short, and one line for all of them that sends people to the long video.
  It is not counted in the time of the long video.
- What is on screen says where the line goes, and which part to cut: `SHORT 1, first line. Then all of Part 4`.
- Read each Short through as it will be cut. If it does not make sense by itself, mend the part in the long script, or add one line here.
- A first line starts with the thing itself. A last line is a question.
- Something that is only true until a date goes in this part, not in the long video, with the date beside it.
- In the notes: film these straight after, in the same place, clothes and light. The long video is posted first, and is the "related video" of each Short.

## How it sounds

- For somebody who is not technical, such as a parent. A word they would not say gets explained or goes.
- Short sentences, as people talk. One idea in each. UK English and UK rules, prices and phone numbers.
- Start with the thing itself, not "Hi" or "In this video". End with one thing to do today, or a question.
- Kind and calm. Never make somebody feel stupid for being caught out, and never frighten them to keep them watching.
- Never make up something that happened to Alex. If a line needs a story of Alex's own, write `[YOUR STORY: ...]` and leave it.
- An explainer is fair to both sides in anything political. An opinion is a different kind of script: see below. No advice on what to invest in, and no health advice past "ask 111 or your GP".
- On screen: something that shows the idea, not the same words again.

## Opinions, and Alex's own subjects

What Alex cares about is in Claude's memory, or in the prompt of the scheduled task, not here. Mix those subjects in with what is in the news: a batch is never all news.

- An opinion says that it is one, in the first lines and in the title. Do not dress it up as an explainer.
- Never decide what Alex thinks. Write the checked facts and the question, and leave `[YOUR TAKE: ...]` where the opinion goes, with two or three questions that help to answer it.
- The facts in it are checked and scored like any others, and the ones that do not help the argument stay in.
- Give the best case for the other side, in words its own supporters would accept. Argue with ideas, never with a group of people.
- No telling people who to vote for.
- Rescue animals: advice about health or behaviour comes from a vet body or a large charity. If a product of Alex's own is named, say that it is Alex's, and read `docs/marketing-rules.md` first.
- Tech that saves time: something that a person can do today, tried and with the steps checked in the maker's own help pages. Say what it costs.

## A script

```
# Is that QR code safe?
category: Staying safe online
length: short
search: qr code
from: Which?, June 2026 | https://...
post: Any time
checked: 28 December 2026
again: Prices and phone numbers

--- say
What Alex says. | What is on screen | Source shown on screen, as name and year
== Name of a part, in a long one
What Alex says. | What is on screen
== Lines for the Shorts
A line that only a Short needs. | SHORT 1, first line. Then all of Part 2

--- facts
5 | The claim, in plain words | https://first-source | https://second-source
4 | Another claim | https://source

--- notes
Limits, and anything that was softened or left out because it did not hold up.
```

`search` is the topic's line in the trends file. `again` is only for things that change: laws, prices, settings, "latest". Leave it out if there are none.

```
python -X utf8 .claude/skills/talking-scripts/trends.py topics.txt trends.json
python -X utf8 .claude/skills/talking-scripts/script.py <folder of scripts> <folder for the documents> trends.json
```

## How trendy: what the rating means

- **HOT**: searches at least 25% above the year's average and 20 stories or more in the past 30 days, or 80 stories or more while searches hold up. Film this week.
- **WARM**: searches rising, or 40 stories or more. Film this month.
- **STEADY**: people always ask it. Film any time.
- **QUIET**: hardly searched and hardly in the news. Only if it is a good story.

What it cannot see:

- It counts Google, not TikTok or YouTube.
- The news count catches loose matches. Put quote marks or `intitle:` in the news words, and read a few headlines before believing a HOT.
- Late December is odd: studying and work drop, presents rise. Measure again in January.
- Google stops answering after a lot of questions (429). The script keeps what it has. Wait an hour and run it again; one run at a time, and never try to get round it.
