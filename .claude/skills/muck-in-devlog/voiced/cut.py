# The 0.5 devlog: one long video and one short per chapter, from the same cut list.
#   python cut.py            script.md, long/devlog-0.5-wide.mp4 and shorts/NN-<chapter>-tall.mp4
#   python cut.py --script   script.md only
# A chapter is "Title | slug"; with no slug it is in the long video only.
# A block is (what you say, [(clip, start, length, speed), ...], flags...): L for a line the shorts leave out, P for a
# punchline (the music stops under it), S for a line only the shorts use, R2 and R3 for a line from the pick-up recordings (VO-2, VO-3).
# A clip "<clip>@zoom" pushes in slowly on the middle of the picture. A clip "split:<before>+<start>|<after>+<start>"
# shows two takes side by side (stacked when tall), labelled BEFORE and AFTER; its own start is ignored.
# A clip "build:<ticket>/<model>" is Blender's own window as the model was built, cropped to the model.
# Wide and tall takes are the same length, so a short's voice is the long recording with the "long" lines taken out.
import os, sys, glob, subprocess, hashlib
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = "0.5"
PROMO = "B:/GameDev/game-muck-in/Builds/promo/"
DIRS = {"209": "T209-machine-shed", "211": "T211-big-fields", "213": "T213-harvest", "214": "T214-muck-spreader",
        "215": "T215-bigger-machines", "217": "T217-augers", "218": "T218-driver-and-augers", "219": "T219-goals-and-care",
        "220": "T220-economy", "223": "T223-tutorial", "224": "T224-fewer-words", "225": "T225-blender-machines",
        "226": "T226-blender-yard", "227": "T227-farmers", "221": "T221-release-candidate", "228": "T228-tractor-wheels",
        "229": "T229-field-signs", "230": "T230-fences", "231": "T231-buildings", "232": "T232-farmhouse-garden"}
L, P, S, R2, R3 = "long", "punch", "short", "vo2", "vo3"
FONT = "C\\:/Windows/Fonts/ariblk.ttf"

BLOCKS = [
"Cold open | going-great",
("The first tractor in my farming game. It's hovering.", [("207@zoom", 0, 3, .75)]),
("This one can't turn round.", [("211/turn-before", 5.2, 3.2, 1)]),
("This combine harvester doesn't harvest.", [("213/turn-before", 5, 3.4, 1)]),
("And this one's throwing the wheat on the floor.", [("213/unload-low-before@zoom", .6, 3.4, 1)]),
("So, yeah. Version 0.5 is going great.", [("215/header-low", 1, 4, 1)], P),

"What Muck In is",
("I'm Alex, and I'm making Muck In. It's a co-op farming game for up to four players. You start with a patch of mud, do everything by hand, and slowly build a farm that runs itself.",
    [("old", 4.3, 3.2, 1), ("old", 8.5, 3, 1), ("old", 15, 3.2, 1), ("old", 32.3, 1.5, 1), ("old", 35, 2.6, 1)]),
("I got super hyperfixated on incremental games for a bit. But everything I found felt like it was AI slop, and none of it scratched the itch I wanted. So I'm making the one I wanted.",
    [("218/sow-day", 6, 14, 3.5), ("220/chart", 0, 4, .6)], R2),
("The last version was all about animals. This one is about the thing everyone actually wants in a farming game. Big machines.",
    [("old", 27, 3, 1), ("213/header-low", 1, 5.5, 1)]),

"Hollowmere | second-map",
("But big machines need big fields, and the home farm doesn't have any.", [("still/01-lane-gate-for-sale.png", 0, 5, 1)], L),
("We bought a second farm. It's a wreck.", [("still/01-lane-gate-for-sale.png", 0, 3.5, 1), ("still/04-aerial-hollowmere.png", 0, 5, 1)], S, R2),
("At the end of the lane there's now a gate, and behind it is a whole second map, called Hollowmere. It's a wreck.",
    [("still/01-lane-gate-for-sale.png", 0, 3.5, 1), ("still/04-aerial-hollowmere.png", 0, 5, 1)], L),
("It's completely overgrown, so the first job is an axe.", [("207", 15.9, 3.2, .75), ("207", 19.3, 2.6, .75)]),
("That's twenty trees and forty patches of scrub, just to clear one field. There are six.", [("207", 22.1, 5.2, 1), ("207", 27.5, 4.5, 1)]),
("You take the logs to the Sawmill, they come back as planks, and the planks fix up the old buildings. Starting with the barn.",
    [("still/07-sawmill-loaded.png", 0, 3, 1), ("still/08-sawmill-planks.png", 0, 3, 1), ("209/barn-restored", 1.2, 4.5, 1)]),

"The tractor | tractor",
("Our tractor hovered half a metre off the ground.", [("207@zoom", 0, 3, .6), ("207", 3.1, 2.8, .9)], S, R2),
("Fix up the barn, and you get a tractor. Ours started out hovering. It sat half a metre up, and nothing in the game pulled vehicles down.",
    [("209/floor-after", 1.5, 3.8, 1), ("207", 0, 3, .6), ("207", 3.1, 2.8, .9)], L),
("And if you hopped out, it froze on the spot, then shot off when you got back in. I wanted a real vehicle. So now it keeps rolling, and you have to run after it.",
    [("207", 6.1, 2.2, .7), ("207", 8.5, 2.6, .7), ("207", 11.3, 4.4, .6)]),
("Then we swapped in a better looking tractor. This was the view from the seat.", [("209/hitch", 1, 3.5, 1), ("209/cab-before", .3, 4, 1)]),
("It was made to be looked at from outside. We'd tested everything about it, except sitting in it.",
    [("209/cab-before", 3.2, 2.6, .8), ("209/cab-after", .3, 2.5, 1), ("split:209/cab-before+.3|209/cab-after+2.8", 0, 3, 1)]),
("It was also parked inside the floor.", [("209/floor-before@zoom", 1, 3.6, 1)], P),
("But once it worked, it really worked. You load the trailer up, a friend jumps on the back, and you drive it all to the Sawmill.",
    [("209/load", 1.5, 3, 1), ("209/friend-riding", 1, 4, 1), ("209/tip", 2.8, 2.6, 1)]),
("And those stumps you couldn't shift by hand? Now you can.", [("209/stump", 3.2, 4.6, 1)]),

"The first big field | big-field",
("My tractor could plough a field. It just couldn't turn round.", [("211/plough-low", 1, 3, 1), ("211/turn-before@zoom", 2.4, 3.5, 1)], S, R2, P),
("Clear a whole field, and you get to drive it. At home you work one little square at a time. Out here it's twenty lanes.",
    [("211/field-made", 1.2, 5, 1), ("211/plough-low", 1, 5.5, 1)]),
("We ploughed one lane, the furrows came up behind, and we called it working. Then we got to the end, and it couldn't turn round.",
    [("211/plough-low", 5.5, 3, 1), ("211/turn-before", 2.4, 7.5, 1)]),
("We'd only ever tested one lane. So now it turns tighter in low gear, and it fits inside the fence.", [("211/turn-after", 4.8, 7.8, 1)]),
("It still can't swing straight into the lane next door, so you end up doing every other one and coming back.",
    [("211/whole-field", .5, 10, 1)]),
("Plough it, then the seed drill, then the water bowser.", [("211/drill-behind", 3, 2.8, 1), ("211/bowser-side", 2.4, 3, 1)]),
("And then you wait.", [("211/growing-1", 1, 8, 2), ("211/growing-2", 9.3, 3.5, 1)]),

"The harvest | combine",
("I grew a whole field of wheat, and had no idea how to cut it. The game just said: twenty lanes, ripe. Thanks.", [("213/what-next-before", .5, 8.4, 1)]),
("What you need is this.", [("213/header-low", .5, 5, 1)]),
("The combine does two lanes at once. First pass, perfect. Then you turn it round, drive back down, and it cuts nothing at all.",
    [("213/header-low", 5, 1.9, .8), ("213/turn-before", 1, 8.5, 1)]),
("The front sticks out so far that once you'd turned, it was already in the wheat, and the game said you'd missed the start. Real combines steer from the back. So now ours does.",
    [("213/turn-before", 6, 3.5, 1), ("213/turn-fixed", 2.5, 9.5, 1)]),
("Yes, that is the same mistake as the tractor. We tested one pass. Again.", [("213/whole-field", 0, 5.5, 1)], L, P),
"Catching the grain | catching-grain",
("Bring a friend, and the combine never has to stop.", [("213/unload-over", .4, 4, 1)], S, R2),
("Our combine only holds half a field. On your own, you stop and empty it.", [("213/cab-full", 1.2, 6, 1)]),
("But bring a friend, and they drive the trailer alongside. You never have to stop. This is what it's built for.",
    [("213/unload-over", .4, 9, 1)]),
("It did miss, the first time. If you were parked it was fine. If you were moving, the wheat landed behind the trailer. We only noticed because we were filming it for a video like this.",
    [("213/unload-low-before", .3, 6, .6), ("213/unload-low", 1.2, 3.2, 1)]),
("Then it all goes in the old silo, which is now the grain store.", [("213/silo-before", 3, 2, 1), ("213/silo-after", 4, 2, 1), ("213/tip-store", 5, 4, 1)]),

"Too many words | too-many-words",
("So that's the new farm.", [("223/arrive-before", .3, 2, 1)], L),
("I played our new farm, and it was super confusing.", [("223/arrive-before", 2.3, 4.5, 1)]),
("Every time something wasn't clear, we'd added a sign. Each sign made sense. All of them together looked like this.", [("223/signs-before", .5, 7.3, 1)]),
("So now you get one gold arrow. It points at the next thing, and when that's done, it points at the one after.",
    [("223/signs", .8, 4, 1), ("223/first-tree", 1.5, 6.3, 1)]),
("Driving was the same. This is before, with a lot of reading.", [("213/dash-before", 6, 5, 1)]),
("And this is after. Two dials, a few buttons, and if one glows, you press it.", [("213/dash", 10, 5.8, 1)]),
("And the signs went from this, to this.", [("224/cab-before", 3.6, 2.5, 1), ("224/cab", 3.6, 3.4, 1)]),

"Muck | muck",
("The game's called Muck In, so we had to do something with all the muck. The animals make loads of it.", [("214/heap", .3, 4.5, 1), ("214/fill", .6, 3.4, 1)]),
("This is the muck spreader. It does exactly what you think it does.", [("214/spread-low", .4, 5.8, 1)]),
("At first it flew as high as the cab, and hung in the sky like brown balloons. We fixed that.", [("214/spread-side@zoom", .4, 5, 1), ("214/spread-over", 1, 3.8, 1)]),
("This is the same field, sped up. The left half has had muck on it. The right half hasn't.", [("214/race", 5, 7.8, 1)]),

"Bigger machines | bigger",
("Every farming game ends up here. Bigger machines. This is our first plough, one lane at a time.", [("215/field-before", .5, 23, 2.8)]),
("And here's the biggest one, at the same speed-up.", [("215/fold", .5, 4.2, 1), ("215/field-after", .5, 17, 2.8)]),
("It's so wide it folds up to fit through the gate. There's a drill to match, a bowser, and a combine that takes four lanes at once.",
    [("215/fold", .3, 2.2, 1), ("215/drill", 2.5, 2.8, 1), ("215/bowser", 3.5, 2.8, 1), ("215/header-over", 2, 3.4, 1)]),
("And you can have two tractors. So one of you ploughs, and the other sows alongside.", [("215/together", .5, 7, 1)]),

"The tractor driver | driver",
("That's not one of us driving.", [("218/low", .6, 3.4, 1)]),
("We hired a tractor driver. They walk to the shed, take your tractor and get on with it.", [("218/hire", .8, 12.5, 3), ("218/side", 1, 2.5, 1)]),
("They turn on the grass and keep off the crops.", [("218/turn", .3, 4.1, 1)]),
("Plough, sow, water. All on their own.", [("218/sow-day", .5, 21, 3.5)]),
("At first, with no work left, they just stopped. In the field. For good.", [("218/stuck", .6, 5.8, 1.6), ("218/stuck", 4.2, 2.2, 1.6)]),
("Now they put the tractor away first.", [("218/home", .6, 8.2, 1.6)]),
("Want it back? Walk up and press E.", [("218/wave", 2.4, 5.7, 1)]),
("And back at the home farm, the hauler used to cart wheat over to the Mill.", [("217/before", 2.5, 9, 1.6)]),
("Now there's an auger, and the Mill never runs out.", [("218/auger", .5, 4.5, 1)]),

"Putting Hollowmere right | put-right",
("Our second farm, the day you buy it.", [("219/yard-before", .5, 2.6, .8)]),
("And this is after you've looked after it.", [("split:219/yard-before+.5|219/yard-after+3.1", 0, 2.6, .8)]),
("Fix the barn, and its yard gets tidied too. Same with the old silo.", [("219/barn", 2, 4.2, 1), ("219/silo", 2.2, 2.6, 1)]),
("Every field you make mends a stretch of wall, and flowers grow along it.", [("219/wall", 2, 5, 1)]),
("Three fields, and the farmhouse gets its garden back.", [("219/garden", 1.9, 4, 1)]),
("There are new goals too, like hitching a ride on the trailer.", [("219/ride", 2.6, 6, 1)]),
("And we made ear defenders and a hi-vis vest. The first ones were, and I quote myself, gigantic and ridiculous.", [("219/spin-before", 0, 5, .7)], P),
("So we made them properly.", [("split:219/spin-before+0|219/spin-after+0", 0, 5, 1), ("219/vest", 1, 4.6, 1)]),

"The prices | prices",
("We charged a thousand pounds to grow two hundred pounds of wheat.", [("220/one-field", .3, 6.5, 1.4)]),
("Every price was a guess, made before anyone could drive a tractor. Our combine cost sixty thousand pounds, and cut two hundred pounds of wheat.",
    [("220/one-field", 6.8, 13, 1.4)]),
("Now one watering is enough, and a field gives four thousand wheat.", [("220/one-field", 19.8, 6.9, 1.4)]),
("To set the new prices, we had scripted players play for eleven hours. On the old prices, they never finished. Now there's something new to buy every few minutes, right up to hour ten.",
    [("220/chart", 0, 10, .6)]),

"Our own machines | machines",
("And now, a confession.", [("225/round", 1, 2.5, 1)], L, P),
("Every machine you've seen in this game so far wasn't ours. The tractor came from a free pack, and everything it pulled was made of boxes.",
    [("225/spin-tractor-before", 0, 4.5, 1), ("215/fold", .3, 3, 1), ("213/header-low", 1, 2.8, 1)]),
("So we opened Blender and built our own. Bonnet, cab, mudguards, big chunky tyres.", [("225/build-tractor", 0, 5.8, 1), ("split:225/spin-tractor-before+0|225/spin-tractor-after+0", 0, 2.5, 1)]),
("Then the combine, which took the most parts of the lot.", [("225/build-combine", 0, 4.5, 1), ("225/header-low", 2, 4, 1)]),
("Then everything you pull. Here's the old plough, and the new one, in the same field.",
    [("225/build-tools", .3, 4, 1), ("225/before-fold", .6, 2.4, 1), ("225/fold", 3, 3.6, 1)]),
("And the muck spreader. Stand well back.", [("225/spread-low", 1, 3.5, 1)]),
("Best of all, this is the view from the seat now.", [("225/cab", 1, 4.5, 1)]),

"The wheels | wheels",
("Then I watched our new tractor go round a corner, and something looked wrong.", [("228/before-low", .5, 4.5, 1)], L, R3),
("Watch the front wheels. They never turn.", [("228/before-above@zoom", 1, 4, 1)], R3),
("We'd made them roll, and nobody thought to make them steer.", [("228/before-above", 5, 3.8, 1)], R3),
("Now they turn into the bend, and the steering wheel turns with them.", [("228/after-above", 3, 3, 1), ("228/after-steering", 1, 2.5, 1)], R3),
("That's three times now we've forgotten about corners.", [("split:228/before-above+3|228/after-above+3", 0, 4, 1)], L, R3, P),

"The yard and the hats | yard",
("This was our farmhouse. No door, no windows.", [("226/before-house", .5, 2.2, 1), ("226/build-house", 3.6, 9, 6)]),
("So we built it again in Blender, brick by brick, then knocked half the roof in.", [("226/build-house", 12.6, 28.8, 5)], R3),
("Now it looks like someone lived there once.", [("split:226/before-house+.5|226/house+.5", 0, 3.6, 1)]),
("Our old gate led to nowhere. Now there's a whole valley behind it. A lane, a church, and hills all the way round.",
    [("226/before-gate", 1, 1.8, 1), ("226/gate", 0, 2.2, 1), ("226/land", .6, 6.2, 1)]),
("Flowers made of cubes. Flowers made of petals.", [("226/before-wall", 1, 1.8, 1), ("226/wall", 1, 2.4, 1)]),
("And hair used to poke through the hats. So here are all five, new. Which one's yours?",
    [("226/before-hats", 0, 1.5, 1), ("226/build-hat", 0, 4, 2), ("226/hats", 0, 7.4, 1)]),

"Our own farmers | farmers",
("This was our farmer. A free adventurer we borrowed.", [("227/spin-before", 0, 2.6, 1), ("227/spin-before", 0, 1.4, 1)], R3),
("This is our farmer now.", [("227/spin-after", 0, 3, 1)]),
("We built four of them in Blender. The farmer, the farmhand, the stockhand in a hand-knitted jumper, and the hauler, who also drives the tractor.",
    [("227/build-Farmer", 2.45, 6, 2), ("227/build-Farmhand", 1.3, 6, 2), ("227/build-Stockhand", 1.8, 7.3, 2), ("227/build-Hauler", 1.7, 7.3, 2)]),
("Before. After.", [("227/before-turn", .5, 2, 1), ("split:227/before-turn+.5|227/after-turn+.5", 0, 3.5, 1)]),
("Freckles, a moustache, and hands that look like hands.", [("227/after-faces", .5, 4, 1)]),
("The tools were never really in their hands. Now each one sits in the fist and swings the way it should.",
    [("227/before-tools-use", 0, 2.4, 1), ("227/tool-by-tool", 0, 10.2, 1.8)]),
("And then we noticed the cow was taller than the farmer. So now the farmer is the measure of everything.",
    [("227/before-animals@zoom", .5, 2.2, .6), ("227/after-animals", .5, 3, 1)], P),

"The buildings | buildings",
("So we measured the shop. The door was shorter than the farmer.", [("231/before-SeedShop@zoom", .3, 4, 1)], L, R3, P),
("This was our shop. Our bakery. Our dairy. Our woolshed.",
    [("231/before-SeedShop", .5, 1.95, 1), ("231/before-Bakery", .5, 1.05, 1), ("231/before-Dairy", .5, 1, 1), ("231/before-Woolshed", .5, 1.2, 1)], R3),
("It's the same barn, in different paint.", [("231/before-yard", .5, 3.2, 1)], R3, P),
("So we built all eighteen buildings again, each one for its own job.", [("build:231/Bakery", 1.1, 21, 5)], R3),
("The bakery's red brick, with bread in the windows. The dairy's whitewashed. And the woolshed's stuffed with fleeces.",
    [("231/after-Bakery", .3, 3.6, 1), ("231/after-Dairy", .5, 1.7, 1), ("231/after-Woolshed", .5, 2.3, 1)], R3),
("Even the pigs got a new house. Theirs is pig-sized.", [("231/after-Pigsty@zoom", .3, 3.8, 1)], R3),
("So this is the yard before, and this is the yard now.", [("split:231/before-yard+.5|231/after-yard+.5", 0, 4.5, 1)], R3),

"Fences | fences",
("Every fence on our farm was the same two rails.", [("230/before-plot", .5, 2, 1), ("230/before-paddock", .5, 2, 1)], R3),
("So we looked up how British farms really do it. And it's mostly stone walls and hedges.", [("build:230/wall", 3.2, 3.6, 1), ("230/after-fieldway", .5, 2.2, 1)], R3),
("So the home farm gets dry stone walls. Down by the river, it's hedges. And the muckland gets whatever was lying around.",
    [("230/after-plot", .5, 2.8, 1), ("230/after-plot2", .5, 2.2, 1), ("230/after-plot3", .5, 3.6, 1)], R3),
("The hedge took five goes. One of them looked like a loaf of bread. One looked like a mossy log.", [("build:230/hedge", .6, 24, 4)], R3),
("This is the one that worked.", [("230/after-plot2@zoom", 2, 3, 1)], R3),
("We did the signs again as well. The words used to run straight across the gaps in the planks. Now every line gets its own board, cut into the wood.",
    [("229/before-field@zoom", .3, 3.2, 1), ("229/before-store@zoom", .3, 3, 1), ("229/after-field", .3, 1.7, 1), ("229/after-gate", .5, 2.3, 1)], L, R3),

"The garden | garden",
("Somebody used to live here.", [("232/wild-gate", .5, 3, 1)], R3),
("We'd built a lovely ruin of a farmhouse, and then dropped it in an empty field.", [("232/before-front", .3, 2.6, 1), ("232/before-low", .5, 2.4, 1)], R3),
("So we made the garden they left behind. One rope's gone on the swing. Nobody picked the cabbages. And their boots are still by the door.",
    [("232/wild-above", .5, 2.6, 1), ("232/wild-swing", .5, 2.4, 1), ("232/wild-beds", .5, 2.2, 1), ("232/wild-door", .5, 3, 1)], R3),
("But look after the farm, and it all comes back. The wall, the gate, the flowers.",
    [("split:232/wild-above+.5|232/kept-above+.5", 0, 3, 1), ("232/kept-pov", 3, 3.4, 1)], R3),
("Even the swing.", [("232/kept-swing", 1, 3, 1)], R3),

"The last bug | locked-out",
("So that was it. Our second farm was finished, and ready to play.", [("221/header", .5, 2.5, 1), ("221/fields", .5, 2.6, 1)], R3),
("One problem. Nobody could get in.", [("221/gate-bug", 2, 4, 1)], R3, P),
("We'd built a lovely new gate, and never told the game it was the way through.", [("230/after-lane", .5, 4.8, 1)], R3),
("We'd all looked at it. Nobody had tried to use it.", [("221/gate-bug", 5, 3.6, 1)], R3),
("So now you can walk in with an axe, work your way up to machines like this, and then pay somebody else to do it.",
    [("221/gate-fixed", 4.2, 1.6, 1), ("221/fell-side", 3.6, 1.4, 1), ("221/drill", .5, 2.2, 1), ("221/driver", .3, 2.6, 1)], R3),

"What's next",
("So that's the progress this week. A second farm, big machines, someone to drive them, and a lot of things we built twice. Next week, I'm gonna start working on 0.6.",
    [("218/harvest-day", .3, 8.5, 1), ("225/header-over", 1, 6.5, 1)], R2),
("Follow the build. And if you've ever driven a real combine, tell me what I've got wrong.",
    [("225/track", 1, 5.5, 1), ("225/round", 0, 7.5, 1)], R2),
]

def path(c, kind):
    c = c.split("@")[0]
    if c == "207": return PROMO + f"{VERSION}/T207-hollowmere/snippet-{kind}.mp4"
    if c == "old": return PROMO + "0.4/T171-trailer/trailer/trailer-0.4.mp4"
    if c.startswith("build:"):
        a, b = c[6:].split("/")
        return glob.glob(PROMO + f"{VERSION}/{DIRS[a]}/blender/{b}/*.mp4")[0]
    a, b = c.split("/")
    return PROMO + (f"{VERSION}/T207-hollowmere/stills/" + b if a == "still" else f"{VERSION}/{DIRS[a]}/film/{b}-{kind}.mp4")
def probe(f, what): return subprocess.run(["ffprobe", "-v", "error", "-show_entries", what, "-of", "csv=p=0", f], capture_output=True, text=True).stdout.strip()
def sides(c):
    """The two (clip, start) of a split."""
    return [(x.rsplit("+", 1)[0], float(x.rsplit("+", 1)[1])) for x in c[6:].split("|")]
def room(c, start):
    """Seconds of footage after start."""
    if c.startswith("split:"): return min(float(probe(path(a, "wide"), "format=duration")) - s for a, s in sides(c))
    return float(probe(path(c, "wide"), "format=duration")) - start
def clock(t): return f"{int(t // 60)}:{int(t % 60):02d}"

def piece(job):
    (c, start, length, speed, *hold), kind = job
    w, h = (1920, 1080) if kind == "wide" else (1080, 1920)
    src, secs = (None if c.startswith("split:") else path(c, kind)), round(hold[0] if hold else length / speed, 3)
    out = f"{HERE}/parts/{hashlib.md5(repr(job).encode()).hexdigest()[:12]}.mov"
    if os.path.exists(out): return out
    fit = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
    cmd = ["ffmpeg", "-loglevel", "error", "-y"]
    if c.startswith("split:"):
        (a, sa), (b, sb) = sides(c)
        pw, ph = (w // 2, h) if kind == "wide" else (w, h // 2)
        for x, sx in ((a, sa), (b, sb)): cmd += ["-ss", str(sx), "-t", str(length), "-i", path(x, kind)]
        lab = lambda t, col: (f"drawtext=fontfile='{FONT}':text={t}:fontsize={72 if kind == 'wide' else 84}:fontcolor={col}"
                              f":borderw=8:bordercolor=0x2a1a0e:x=(w-tw)/2:y={60 if kind == 'wide' else 70}")
        panel = f"setpts=(PTS-STARTPTS)/{speed},scale={pw}:{ph}:force_original_aspect_ratio=increase,crop={pw}:{ph},fps=60"
        stack = "hstack" if kind == "wide" else "vstack"
        line = f"drawbox=x={pw - 5}:y=0:w=10:h={h}" if kind == "wide" else f"drawbox=x=0:y={ph - 5}:w={w}:h=10"
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-filter_complex",
                f"[0:v]{panel},{lab('BEFORE', '0xfff3e0')}[l];[1:v]{panel},{lab('AFTER', '0xff7a2f')}[r];[l][r]{stack},{line}:color=0x2a1a0e:t=fill,"
                f"setsar=1,format=yuv420p,tpad=stop_mode=clone:stop_duration=" + ("30" if hold else "1") + "[v]",
                "-map", "[v]", "-map", "2:a", "-t", str(secs), "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "23", "-b:v", "0", "-c:a", "pcm_s16le", out + ".tmp.mov"]
        subprocess.run(cmd, check=True); os.replace(out + ".tmp.mov", out); return out
    if c.endswith("@zoom"):        # a slow push-in, 30% over 1.5 s
        z = "(1+.3*min(t/1.5\\,1))"
        fit += f",scale=w='{w}*{z}':h='{h}*{z}':eval=frame,crop={w}:{h}"
    if c.startswith("build:"):     # only the viewport: whole height when tall, on Blender's own grey when wide
        fit = "crop=780:1386:65:260,scale=1080:1920" if kind == "tall" else "crop=815:980:65:430,scale=-2:1080,pad=1920:1080:(ow-iw)/2:0:0x3d3d3d"
    if c.startswith("still/"):
        cmd += ["-loop", "1", "-framerate", "60", "-t", str(secs), "-i", src]
        vf, sound = fit, False
    else:
        have = float(probe(src, "format=duration"))
        assert start + length <= have + .05, f"{c} {kind}: {start}+{length} is past the end, {have}"
        cmd += ["-ss", str(start), "-t", str(length), "-i", src]
        crop = "crop=1440:810:240:0," if c == "old" else ""   # cuts off the old trailer's captions
        vf, sound = f"setpts=(PTS-STARTPTS)/{speed},{crop}{fit}", c != "old" and speed == 1 and "audio" in probe(src, "stream=codec_type")
    if not sound: cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    af = f"aresample=48000,aformat=channel_layouts=stereo,apad,afade=t=in:d=0.08,afade=t=out:st={secs-.08}:d=0.08"
    cmd += ["-map", "0:v", "-map", "0:a" if sound else "1:a", "-vf", f"{vf},fps=60,setsar=1,format=yuv420p,tpad=stop_mode=clone:stop_duration=" + ("30" if hold else "1"),
            "-af", af, "-t", str(secs), "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "23", "-b:v", "0", "-c:a", "pcm_s16le", out + ".tmp.mov"]
    subprocess.run(cmd, check=True)
    os.replace(out + ".tmp.mov", out)
    return out

def join(files, out):
    lst = out + ".txt"
    open(lst, "w").write("".join(f"file '{f}'\n" for f in files))
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], check=True)
    os.remove(lst)

if __name__ == "__main__":
    chapters, at = [], 0.0          # [title, slug, [(say, cuts, long_only, start in long, length)]]
    for b in BLOCKS:
        if isinstance(b, str):
            title, _, slug = b.partition(" | "); chapters.append([title, slug or None, []]); continue
        say, cuts, *flag = b
        if S in flag: continue      # shorts-only lines: in the voiced shorts only
        secs = sum(l / s for _, _, l, s in cuts)
        chapters[-1][2].append((say, cuts, L in flag, at, secs)); at += secs
    lines, n, tight = [open(f"{HERE}/script-head.md", encoding="utf-8").read()], 0, []
    lines.append(f"\nLong video: {clock(at)}. Lines marked *long only* are left out of the shorts.\n")
    for title, slug, blocks in chapters:
        short = sum(s for *_, lo, _, s in blocks if not lo) if slug else 0
        if slug: n += 1
        tag = f"short {n:02d}, {short:.0f} s" if slug else "long video only"
        lines.append(f"\n## {clock(blocks[0][3])} {title} ({tag})\n\n| Time | Say | On screen |\n|---|---|---|")
        for say, cuts, lo, start, secs in blocks:
            if len(say.split()) / secs > 2.9: tight.append(f"{clock(start)} {len(say.split()) / secs:.1f} words/s: {say[:50]}")
            names = ", ".join(dict.fromkeys({"207": "first tractor cut", "old": "0.4 trailer"}.get(c, c.split("/")[-1].replace(".png", " (still)")) for c, *_ in cuts))
            lines.append(f"| {clock(start)} | {say}{' *(long only)*' if lo or not slug else ''} | {names} |")
    open(f"{HERE}/script.md", "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("long", clock(at)); print("\n".join(tight))
    for i, (t, s, b) in enumerate([c for c in chapters if c[1]], 1): print(f"short {i:02d} {s}: {sum(x[4] for x in b if not x[2]):.0f} s")
    if "--script" in sys.argv: sys.exit()
    os.makedirs(f"{HERE}/parts", exist_ok=True); os.makedirs(f"{HERE}/long", exist_ok=True); os.makedirs(f"{HERE}/shorts", exist_ok=True)
    jobs = [(cut, "wide") for _, _, bl in chapters for _, cuts, *_ in bl for cut in cuts]
    jobs += [(cut, "tall") for _, slug, bl in chapters if slug for _, cuts, lo, *_ in bl if not lo for cut in cuts]
    with ThreadPoolExecutor(4) as p: done = dict(zip(map(repr, jobs), p.map(piece, jobs)))
    join([done[repr((cut, "wide"))] for _, _, bl in chapters for _, cuts, *_ in bl for cut in cuts], f"{HERE}/long/devlog-{VERSION}-wide.mp4")
    n = 0
    for title, slug, bl in chapters:
        if not slug: continue
        n += 1
        join([done[repr((cut, "tall"))] for _, cuts, lo, *_ in bl if not lo for cut in cuts], f"{HERE}/shorts/{n:02d}-{slug}-tall.mp4")
    print("made", probe(f"{HERE}/long/devlog-{VERSION}-wide.mp4", "format=duration"))
