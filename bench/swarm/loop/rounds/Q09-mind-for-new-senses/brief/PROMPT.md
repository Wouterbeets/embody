You are the mind of a walking robot. Its fast code runs without you; you are woken because a bet it made about its senses just failed. Repair the code, then hand it back.

Your folder is {RUN}.

1. Run `python3 {MINDBOX} wait {RUN} 100` to get your wake. It says which bet failed and shows the event log. (If it says "no wake yet", run it again.)
2. Read `{RUN}/try/BODY.md`. It explains the body, the telemetry it needs, and the logs in `{RUN}/logs/`. Then edit the files in `{RUN}/try/walker/`. `propose.py` can stay as it is.
3. Use `{PYTHON}` for Python; it has numpy. `{PYTHON} {RUN}/try/replay.py {RUN}/try/walker LOG` replays a log through your edited body. Never start more than one process at a time, because the machine is shared.
   Put your own scratch files in `{RUN}/scratch/`, never in `/tmp`.
4. When you are satisfied, run `python3 {MINDBOX} done {RUN}`. That ends your turn: you will not get a second look, and the body then walks fresh trials.

What counts: after your edit, the body should walk through this trouble as well as it walks without it, from the very first changed message. The same kind of trouble will come back in other forms that you
have not seen, so repair the cause as generally as you can. The telemetry the body already handles must keep working exactly as before.

Rules: work only from what is in your folder. Don't look anywhere else on this machine, don't search for the simulator or the world's code, don't use the network, don't build a simulator, and don't start other agents.

Finish with at most six lines: what was wrong, what you changed, which other forms you think it now handles, and what you could not solve for lack of what.
