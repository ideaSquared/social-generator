# The words to paste when uploading: long/post.txt and shorts/NN-<slug>-post.txt, one per video.
# Run after vo.py: the chapter times and lengths come from the finished videos.
import os, json
import cut, vo
HERE = vo.HERE
LINK = "https://wellybootgames.com/games/muck-in/"
ABOUT = "Muck In is a co-op farming game for up to four players, by Wellyboot Games. It's a work in progress."
TAGS = ["Muck In", "Wellyboot Games", "farming game", "co-op farming game", "indie game", "indie game devlog", "devlog",
        "gamedev", "cosy game", "cozy game", "low poly game", "tractor", "combine harvester"]

# slug: (TikTok caption, YouTube Shorts title, Shorts description, extra tags, Meta caption opening, question)
SHORTS = {
 "going-great": ("Every machine in our farming game arrived broken in its own way.", "Version 0.5 is going great",
                 "A tractor that hovers, a tractor that can't turn, a combine that doesn't harvest and one that throws the wheat on the floor.",
                 ["game bugs", "funny game bugs"], "Version 0.5 is going great. 🚜", "Which one would you fix first?"),
 "second-map": ("We bought a second farm. It's a wreck.", "We bought a second farm. It's a wreck.",
                "Hollowmere: a whole second map behind a gate, overgrown, with twenty trees and forty patches of scrub to clear per field. There are six.",
                ["map design"], "Our second farm, the day we got it. 🪓", "Clear it by hand or wait for the tractor?"),
 "tractor": ("Our tractor floated half a metre off the ground. 🚜", "My tractor floats",
             "Nothing in the game pulled vehicles down. And if you hopped out, it froze, then shot off when you got back in. Now it rolls, and you have to run after it.",
             ["game bugs", "vehicle physics"], "Our tractor floated. So we fixed it, and now you have to chase it. 🚜", "Hovering tractor: bug or feature?"),
 "big-field": ("Twenty lanes, and our tractor couldn't turn round at the end of any of them.", "My tractor couldn't turn round",
               "We'd only ever tested one lane. Now it turns tighter in low gear and fits inside the fence.",
               ["ploughing"], "We tested one lane. The field has twenty. 🚜", "Every lane in order, or every other lane?"),
 "combine": ("First pass perfect. Second pass: nothing.", "My combine harvester cut nothing",
             "The front stuck out so far it was already in the wheat after the turn. Real combines steer from the back, so now ours does.",
             ["combine harvester", "harvest"], "First pass perfect. Second pass: nothing. 🌾", "Have you ever driven a real combine?"),
 "catching-grain": ("Bring a friend and the combine never has to stop.", "Never stop harvesting",
                    "One of you drives the combine, the other drives the trailer alongside. It did miss the first time.",
                    ["co-op games", "harvest"], "Bring a friend and you never stop harvesting. 🌾", "Combine or trailer: which are you driving?"),
 "too-many-words": ("Every sign made sense. All of them together looked like this.", "Too many signs",
                    "Our new farm was super confusing, so now there's one gold arrow. And the tractor dashboard lost most of its words.",
                    ["game ui", "ux design"], "Every sign made sense. All of them together? Not so much. 🪧", "Lots of signs, or one arrow?"),
 "muck": ("The game's called Muck In. So: a muck spreader.", "We added a muck spreader",
          "At first the muck flew as high as the cab and hung in the sky like brown balloons. We fixed that. Then we raced a mucked field against a plain one.",
          ["muck spreader"], "The game's called Muck In, so it was only a matter of time. 💩", "Would you drive the muck spreader?"),
 "bigger": ("Every farming game ends up here. Bigger machines.", "From the smallest plough to the biggest",
            "One lane at a time, then the biggest plough at the same speed-up. It folds up to fit through the gate.",
            ["farm machinery"], "Every farming game ends up here. 🚜", "Small plough or giant plough?"),
 "driver": ("That's not one of us driving.", "We hired a tractor driver",
            "They walk to the shed, take your tractor, plough, sow and water. At first, with no work left, they just stopped in the field. For good.",
            ["game ai", "automation games"], "That's not one of us driving. 👀", "Hire the driver, or do it yourself?"),
 "put-right": ("Our second farm, the day you buy it. And after.", "Fixing up a wrecked farm",
               "Fix the barn and its yard gets tidied. Every field mends a stretch of wall. Three fields, and the farmhouse gets its garden back.",
               ["before and after"], "The day you buy it, and after you've looked after it. 🌻", "Barn, silo or garden: what do you fix first?"),
 "prices": ("We charged £1,000 to grow £200 of wheat.", "£60,000 combine, £200 of wheat",
            "Every price was a guess, made before anyone could drive a tractor. So scripted players played for eleven hours to set new ones.",
            ["game economy", "game balance"], "We charged £1,000 to grow £200 of wheat. Oops. 💸", "What would you charge for a combine?"),
 "machines": ("None of the machines in our game were ours. So we built our own.", "None of these machines were ours",
              "The tractor came from a free pack and everything it pulled was boxes. So we opened Blender and built the tractor, the combine and everything you pull.",
              ["blender", "3d modelling"], "A confession: none of these machines were ours. 🛠️", "Old boxy tractor or the new one?"),
 "wheels": ("Our tractor went round every corner with its wheels dead straight.", "My tractor never steered",
            "We'd made the wheels roll, and nobody thought to make them steer. Now they turn into the bend, and the steering wheel turns with them.",
            ["game bugs", "blender"], "Watch the front wheels. 🚜", "Did you spot it before we said?"),
 "yard": ("Our farmhouse had no door and no windows.", "Our farmhouse had no door",
          "So we built it again in Blender, brick by brick, then knocked half the roof in. And five new hats.",
          ["blender", "3d modelling"], "No door. No windows. So we built it again. 🏚️", "Which hat is yours?"),
 "farmers": ("Our farmer was a free adventurer we borrowed.", "We built our own farmers",
             "Four of them, in Blender: the farmer, the farmhand, the stockhand and the hauler. And then we noticed the cow was taller than the farmer.",
             ["blender", "character design"], "Our farmer used to be a borrowed adventurer. 🧑‍🌾", "Farmer, farmhand, stockhand or hauler?"),
 "buildings": ("The shop, the bakery, the dairy and the woolshed. Same barn, different paint.", "Every building was the same barn",
               "So we built all eighteen again in Blender, each one for its own job. A brick bakery, a whitewashed dairy, a woolshed stuffed with fleeces, and a pig-sized house for the pigs.",
               ["blender", "3d modelling", "before and after"], "Same barn, different paint. 🏚️", "Which building would you move into?"),
 "fences": ("The hedge took five goes. One of them looked like a loaf of bread.", "It took five tries to make a hedge",
            "Every fence on our farm was the same two rails. Now there are dry stone walls, hedges by the river, and patched-up old rails on the muckland.",
            ["blender", "3d modelling", "dry stone wall"], "It took us five tries to make a hedge. 🌿", "Stone wall, hedge or patched-up fence?"),
 "garden": ("Somebody used to live here.", "Somebody used to live here",
            "We'd built a ruined farmhouse and dropped it in an empty field. So we made the garden they left behind, and it comes back as you look after the farm.",
            ["environment art", "blender", "before and after"], "Somebody used to live here. 🌻", "Who do you think lived here?"),
 "locked-out": ("We finished our second farm. One problem: nobody could get in.", "We locked ourselves out of our own farm",
                "We'd built a lovely new gate, and never told the game it was the way through. We'd all looked at it. Nobody had tried to use it.",
                ["game bugs", "funny game bugs"], "The farm was finished. Nobody could get in. 🔒", "What's the silliest bug you've ever found?"),
}

LONG = "Every machine in my farming game was broken"     # the long video's title: every Short's description names it, as links there cannot be tapped

def secs(f): return float(cut.probe(f, "format=duration"))
def tags(extra): return ", ".join(extra + TAGS)

def short_post(n, slug, video):
    tt, title, desc, extra, meta, q = SHORTS[slug]
    assert len(title) <= 100 and len(tags(extra)) <= 500
    return f"""=== CHECK FIRST ===
Upload {os.path.basename(video)} ({secs(video):.0f} s) to all three.
Turn automatic captions off everywhere: the captions are already on the video.

=== TIKTOK: CAPTION ===
{tt} {q}

#gamedev #indiegame #devlog #farminggame

=== YOUTUBE SHORTS: TITLE ===
{title}

=== YOUTUBE SHORTS: DESCRIPTION ===
{desc}

{q} Follow the build.

The full story is on our channel: "{LONG}".

{ABOUT}
{LINK}

#Shorts #GameDev #IndieGame

=== YOUTUBE SHORTS: TAGS ===
{tags(extra)}

=== YOUTUBE SHORTS: SETTINGS ===
Not made for kids. Category: Gaming.

=== META REELS, INSTAGRAM AND FACEBOOK: CAPTION ===
{meta}

{desc}

{q}

Follow the build: wellybootgames.com

#gamedev #indiegame #devlog #farminggame #cozygames
"""

def long_post(video):
    marks = json.load(open(video[:-4] + ".chapters.json"))
    ch = "\n".join(f"{cut.clock(t)} {name}" for name, t in marks)
    title = f"{LONG} | Muck In devlog {cut.VERSION}"
    extra = ["game bugs", "funny game bugs", "blender", "3d modelling"]
    assert len(title) <= 100 and len(tags(extra)) <= 500
    return f"""=== CHECK FIRST ===
Upload {os.path.basename(video)} ({cut.clock(secs(video))}) as an ordinary YouTube video (not a Short).
Thumbnail: thumbs/thumb-floats.png (or thumb-rebuilt.png, thumb-cow.png).
Captions are on the video. Also upload devlog-{cut.VERSION}-voiced-wide.srt as English subtitles, and turn automatic captions off.

=== YOUTUBE: TITLE ===
{title}

Other titles to try: "My tractor floats" / "We built everything twice" / "The farm was finished. Nobody could get in."

=== YOUTUBE: DESCRIPTION ===
A hovering tractor, a combine that cut nothing, muck that flew like brown balloons, a cow taller than the farmer, and a finished farm nobody could get into. This is everything that went wrong, and then right, in version 0.5 of Muck In.

I got hyperfixated on incremental games, but the ones I found felt like AI slop and didn't scratch the itch. So I'm making the farming game I wanted. A new devlog every week: next up, 0.6.

If you've ever driven a real combine, tell me in the comments what I've got wrong.

Follow the build: {LINK}

{ch}

{ABOUT}

#GameDev #IndieGame #Devlog

=== YOUTUBE: TAGS ===
{tags(extra)}

=== YOUTUBE: SETTINGS ===
Not made for kids. Category: Gaming. Language: English. Add it to a "Muck In devlogs" playlist.

=== YOUTUBE: PINNED COMMENT ===
Which machine would you have fixed first: the floating tractor, the combine, or the muck spreader?
"""

if __name__ == "__main__":
    long = f"{HERE}/long/devlog-{cut.VERSION}-voiced-wide.mp4"
    open(f"{HERE}/long/post.txt", "w", encoding="utf-8").write(long_post(long))
    for n, slug in enumerate(SHORTS, 1):
        v = f"{HERE}/shorts/{n:02d}-{slug}-voiced-tall.mp4"
        if not os.path.exists(v): print("no voice yet, no post:", slug); continue
        open(f"{HERE}/shorts/{n:02d}-{slug}-post.txt", "w", encoding="utf-8").write(short_post(n, slug, v))
    print("posts written")
