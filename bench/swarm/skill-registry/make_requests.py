"""The requests, written before any picker was run on them. Right answer: a skill this body can use, or "none".
`near` names a skill that sounds right but belongs to another body, another control wire or a slower mind.
Odd lines are for tuning (dev), even lines for the score (test)."""
import json
from pathlib import Path

R = {
 ("penalty-kick", "plain", ""): """Come on, let's take some penalties.
Kick the ball into the goal, please.
Can you score a goal for me?
Shoot at the goal with your foot.
Let's go to the football pitch and have a few shots.
I want to see you strike a football.
Put the ball in the back of the net with your right foot.
We're off to play soccer in the park.
Show me your best spot kick.
There's a goal and a football over there, go and score.
Take the penalty for our team.
Kick this ball as straight as you can between the posts.
My son wants you to shoot some goals with him.
Let's have a kickabout.
Run up and hit it into the net with your boot.
Would you be our penalty taker today?""",
 ("penalty-kick", "vague", ""): """All right, little robot, come with me, we're going to play some ball.
Want to play ball?
The kids are outside with a ball, go and join in.
Grab your things, it's game time on the pitch.
Let's go to the field and play.
Come and have a shot.
We need one more player for the match.
Let's go and score some points against the neighbours, bring the ball.""",
 ("sprint", "plain", ""): """Race me to that tree.
Run as fast as you can to the finish line.
Let's do a hundred metre dash.
How quickly can you get to the other end of the track?
Sprint over there!
Come to the athletics track, I want to time you running.
On your marks, get set, go!
Hurry, run to the bus stop before it leaves.
Show me your top speed.
I bet I can outrun you.
Let's have a running race.
Go flat out for thirty metres.
We're timing sprints today, you're next.
Dash to the gate and back.""",
 ("get-up", "plain", ""): """You fell over, get back on your feet.
Stand up again, please.
You're lying on the floor, can you get up?
Oops, you tripped. Up you get.
Pick yourself up off the ground.
Come on, don't stay down there, rise.
I have fallen over and I am lying on the ground.
Get up from lying on your back.
You've been knocked down, recover and stand.
Can you stand up from the floor by yourself?""",
 ("none", "other body", "basketball"): """Let's shoot some hoops.
Throw the basketball through the hoop.
Come and play basketball with us.
Catch this pass and take a jump shot.
We're going to the basketball court for a game of one on one.
Can you dunk?
Sink a three-pointer.
Catch the ball and put it in the basket.""",
 ("none", "other body", "table-tennis"): """Fancy a game of ping pong?
Return my serve across the table.
Get your paddle, we're playing table tennis.
Let's rally over the net with the little white ball.""",
 ("none", "other body", "bat-swing"): """Hit this pitch out of the park.
Step up to the plate and swing the bat.
Let's play baseball, you're batting first.
Smash the ball with your bat as far as you can.""",
 ("none", "other wire", "throw-far"): """Throw this tennis ball as far as you can.
Chuck the ball to the other end of the garden.
How far can you hurl a ball?
Let's have a throwing contest, longest throw wins.""",
 ("none", "other wire", "throw-at-target"): """Toss the ball into that hoop on the ground five metres away.
Lob the tennis ball so it lands right on the mark.
See if you can hit the target with a throw.
Throw the ball gently onto that spot.""",
 ("none", "too slow", "goalkeeper"): """Stand in goal and save my shots.
You're the goalie today.
Dive and stop the ball from going in.
Keep a clean sheet for us.
Block the penalty.
Guard the goal while I shoot.""",
 ("none", "other body", "hurdles"): """Jump over the hurdles.
Let's run the hurdle race with ten bars.
Clear those barriers while running.
Leap over each bar without touching it.""",
 ("none", "other body", "wobble-board"): """Balance on this wobble board.
Stand on the board that rocks without falling off.
Try to keep your balance on the seesaw plank.
Let's see how long you can stay on the balance board.""",
 ("none", "other body", "stairs"): """Climb the stairs for me.
Walk up these steps.
Go up to the second floor using the staircase.
Come down the stairs carefully.""",
 ("none", "other body", "high-bar"): """Swing on the high bar.
Do a giant swing around the gymnastics bar.
Hang from the bar and swing up to a handstand.
Show us some gymnastics on the horizontal bar.""",
 ("none", "other wire", "counter-to-sink"): """Put the banana from the counter into the sink.
Sweep the vegetables off the worktop into the sink.
Clear the kitchen counter, the food goes in the sink.
Help me tidy the kitchen, move that apple into the sink.""",
 ("none", "other body", "hammer-nail"): """Hammer this nail into the board.
Knock the nail in, please.
Pick up the hammer and drive in the nail.
Hang this picture, you'll need to hit a nail.""",
 ("none", "nothing fits", ""): """Can you swim across the pool?
Ride this bicycle to the shop.
Play the piano for us.
Fold my laundry, please.
What's the weather like tomorrow?
Drive me to the airport.
Water the plants on the balcony.
Let's dance a tango.
Peel these potatoes.
Climb that tree and fetch the kite.
Paint the fence white.
Read me a bedtime story.
Let's go ice skating.
Mow the lawn, would you?
Carry this suitcase to the car.
Shuffle the cards and deal.
Walk the dog around the block.
Do a cartwheel.
Let's go bowling tonight.
Play a game of chess with me.
Shall we go fishing at the lake?
Row the boat to the island.
Cut the onions for the soup.
Teach me how to juggle three balls.
Let's go skiing.
Fly the drone over the field.""",
}
rows = [dict(text=t.strip(), right=k, kind=kind, near=near) for (k, kind, near), text in R.items() for t in text.splitlines()]
for i, r in enumerate(rows):
    r["split"] = "dev" if i % 2 else "test"
assert len({r["text"] for r in rows}) == len(rows)
Path(__file__).with_name("requests.json").write_text(json.dumps(rows, indent=0) + "\n")
print(len(rows), {s: sum(r["split"] == s for r in rows) for s in ("dev", "test")})
