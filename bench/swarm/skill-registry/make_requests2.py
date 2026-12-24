"""Round 2: new requests, written after round 1 had shown that "we're going to play some ball" sends this body looking for basketball, and
before the picker that also uses its eyes was tuned. Each request comes with the place it is said at. All of them are for the score;
tuning uses the 128 of round 1."""
import json
from pathlib import Path

R = {
 ("penalty-kick", "plain", "ball"): """Have a go at scoring past me.
Give that football a good kick towards the goal.
Let's practise some free kicks.
One shot, straight into the goal, go.
Kick it in!
We need a striker, that's you.
Take a shot on goal.
Boot the ball into the net.
Try a penalty, buddy.
Can you play football?""",
 ("penalty-kick", "vague", "ball"): """Come along, we're off to play ball.
Shall we play a little?
The match is about to start, join us.
Your turn, show us what you can do with it.
Let's play some ball in the garden.
Go on, have a try.
The team is waiting for you.
Time for a game, are you in?
See the ball? It's yours.
Come and play with the children.""",
 ("sprint", "plain", "track"): """First one to the line wins.
Run for it!
Let me see you sprint to the end of the lane.
Ready, steady, go!
How fast can you run thirty metres?
Beat me in a race.
Full speed ahead to the finish.
Do a quick dash down the track.""",
 ("sprint", "vague", "track"): """Are you ready? Off you go.
Show the others how quick you are.
Let's see who gets there first.
Time to win a medal.""",
 ("none", "other skill", "ball"): """Shoot a free throw.
Dribble down the court and dunk it.
Throw me the ball.
Be our goalkeeper for a while.
Let's play ping pong instead.
Hit a home run.
Do some gymnastics on the bar.
Go up the steps to the clubhouse.""",
 ("none", "other skill", "track"): """Jump the hurdles in lane four.
Throw the javelin.
Balance on that wobbly board.
Climb the stairs of the stadium.""",
 ("none", "nothing fits", "ball"): """Mow the grass on the pitch.
Paint the goalposts, please.
Pump up the ball.
Sing the club song.
Film the match with your camera.
Bring everybody some oranges.
Drive the team bus home.
Ride a horse across the field.""",
 ("none", "nothing fits", "track"): """Do a pole vault.
Ride a bike around the track.
Sweep the lanes clean.
Hand out the water bottles.""",
}
rows = [dict(text=t.strip(), right=k, kind=kind, place=place) for (k, kind, place), text in R.items() for t in text.splitlines()]
assert not {r["text"] for r in rows} & {r["text"] for r in json.loads(Path(__file__).with_name("requests.json").read_text())}
Path(__file__).with_name("requests2.json").write_text(json.dumps(rows, indent=0) + "\n")
print(len(rows))
