
## One command that says what a patch broke

`python3 practice.py regress` plays your body and the body as it was at the start of this repair on the same trials, in every case that worked: 3 to 24 trials per case, more only where the answer isn't clear.
It prints one line per case: `held`, `broken` or `not sure`, with the worst seed, whose log is put in `logs/`. It doesn't play `failing`.
It takes 2 to 8 minutes, because every trial of both bodies counts against your budget and only two run at a time. The old body's trials are kept, so a second run costs about half.
Run it when `failing` is repaired, repair what it calls broken, and run it again after your last edit if time allows. It takes a copy of body/ when it starts.
