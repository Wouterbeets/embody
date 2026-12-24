# Lending a machine

```sh
git clone -q https://github.com/wouterbeets/embody && cd embody && git checkout -q science
python3 -m venv ~/v && ~/v/bin/pip install -q mujoco==4.2.0 mujoco-menagerie==2026.12.10 numpy cma
cd bench/swarm/loop/rounds/Q16-teach-what-it-cant-guess
~/v/bin/python -W ignore run.py --share <the shared folder>/swarm/loop/rounds/Q16-teach-what-it-cant-guess
```

It claims searches one by one and writes each result to the shared folder, so machines don't overlap. Run it in stretches of under ten minutes in the
foreground, or in the background while you keep checking; a machine that goes idle is paused. When it ends, start it again: the `logs` searches stop and
wait for a reading. You are finished when it ends without printing anything new and `runs/` holds 132 files.
If a machine dies, remove its claims: folders in `claims/` older than 30 minutes, but not `knee-alone`, `knee-own` or `knee-told`, which run elsewhere. Don't edit the code and don't push.
