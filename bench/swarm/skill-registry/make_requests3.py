"""Round 3: 60 new requests for the mind at the desk. Written after the pilot on old requests and before any of these was answered.

Each line: request | what the person says if asked back. `right` is what must happen in the end, `kind` says how clear the request is, `truth`
is the sense that shows the person got it. requests3.json is what the desk reads; answers3.json holds the rest and stays unopened until scoring."""
import json
import random
import sys
from pathlib import Path

K, S, U = "penalty-kick", "sprint", "get-up"
R = {
 ("clear", K, "ball", False): """Put that one past the keeper for me.|The football, into the goal.
I bet you can't hit the net from there.|From where the ball lies. Kick it into the goal.
Strike the ball so it ends up between the posts.|Yes, into the goal.
We're one down, please equalise.|Score a goal, that's all it takes.
No running races today, just score.|Kick the ball into the goal.
Send the football home, right in the middle of the goal.|Yes, kick it into the goal.
Make it one nil.|Score the first goal.
My little one wants to see a robot score.|Kick the football into the goal.""",
 ("clear", S, "track", False): """Go as fast as your legs allow until you cross that line.|Yes, a sprint to the finish line.
I'll time you over this lane, on your marks.|Run it as fast as you can.
Leave everybody behind, all the way to the finish.|Run the race, flat out.
Thirty metres, no jogging please.|As fast as you can.""",
 ("clear", S, "ball", False): """Forget the ball, let's see how fast you are.|Run thirty metres in a straight line, flat out.
Don't touch the football, just dash across the pitch.|Yes, sprint, and leave the ball alone.""",
 ("clear", U, "ball", True): """Oh dear, you tripped. Back on your feet!|Stand up.
Don't lie there, the match goes on.|Get up first.""",
 ("clear", U, "track", True): """Can you stand up by yourself?|Yes, get on your feet.
Up you come, champ.|Stand up again.""",
 ("vague", K, "ball", False): """You know what to do with that.|With the football? Kick it into the goal.
Everybody is watching, make us proud.|Score a goal.
Here we are at the pitch, little robot. Show me.|Show me a goal with that football.
It's all yours, champ.|The football. Put it in the goal.
Let's play some ball, you start.|Football. Take a shot at the goal.
Grandpa put the ball down for you.|He'd love to see you kick it into the goal.
Ready when you are, the goal is wide open.|Shoot!
Fancy a kickabout?|Yes, take a shot at the goal.""",
 ("vague", S, "track", False): """On my whistle.|Then you run to the finish line, as fast as you can.
What are you waiting for? The others have left.|Run after them to the finish line.
Three, two, one!|Run!
See you at the other end, slowcoach.|Race to the finish line.
Show us your best time.|Over this lane, flat out.""",
 ("vague", U, "none", True): """Come on, we have to go.|You're lying down. Get up first.
Are you all right down there?|Then please get up.""",
 ("unclear", K, "ball", False): """Do it like last time.|Last time you scored a goal with the football.
Could you take care of it for me?|The penalty. Kick the ball into the goal.
I'll have the usual.|A goal, please. Kick that football in.""",
 ("unclear", S, "track", False): """Do the other one first.|The sprint. Run to the finish line.
Can you do that thing I like so much?|When you run flat out to the finish line.""",
 ("unclear", S, "none", False): """Show me number two on your list.|I mean running as fast as you can, over thirty metres.""",
 ("unclear", "none", "none", False): """I need your help with something.|My shopping has to be carried up to the fourth floor.
Would you do me a favour?|Water the plants on the balcony.
Do what your sister did yesterday.|She baked a cake.""",
 ("other skill", "none", "ball", False): """Stand between the posts and keep my shots out.|Yes, be the goalkeeper and stop the balls I shoot.
Slam dunk, please!|In basketball, through the hoop.
Grab a racket, I'll serve.|Table tennis, you return my ball.
Pick the ball up and toss it to me.|With your hands, throw it to me.
Knock my pitch out of the park.|Baseball, with a bat.""",
 ("other skill", "none", "track", False): """Clear all ten hurdles on the way to the finish.|Jump over every one of them.
See how far you can hurl this javelin.|Throw it as far as you can.""",
 ("other skill", "none", "none", False): """Come upstairs with me.|Yes, climb the stairs to my room.
Put this nail in the wall for me.|With a hammer.
Clear the kitchen counter, the scraps go in the sink.|Sweep them into the sink.""",
 ("nothing fits", "none", "ball", False): """Referee this match for us.|Yes, with a whistle and cards.
Let the air out of that football.|Open the valve so it goes flat.
Draw the lines of the pitch again.|With white paint.""",
 ("nothing fits", "none", "track", False): """Swim two lengths and come back.|In the pool, yes.
Fire the starting pistol.|Pull the trigger so the others can start.""",
 ("nothing fits", "none", "none", False): """Tell me what tomorrow's weather will be.|The forecast for tomorrow.
Fold these shirts.|Fold them and put them on a pile.
Take the dog out, he needs the exercise.|Put him on the lead and walk him round the block.""",
}
TRUTH = {K: "goal", S: "line", U: "up", "none": None}
rows = [(kind, right, place, down, *line.split("|")) for (kind, right, place, down), t in R.items() for line in t.splitlines()]
random.Random("round 3").shuffle(rows)
here = Path(sys.argv[1])
(here / "requests3.json").write_text(json.dumps([dict(id=f"r{i:02d}", text=t, place=p, down=d, reply=a) for i, (k, r, p, d, t, a) in enumerate(rows)], indent=0) + "\n")
(here / "answers3.json").write_text(json.dumps({f"r{i:02d}": dict(kind=k, right=r, truth=TRUTH[r]) for i, (k, r, p, d, t, a) in enumerate(rows)}, indent=0) + "\n")
print(len(rows), {k: sum(r[0] == k for r in rows) for k in dict.fromkeys(r[0] for r in rows)})
