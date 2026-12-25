# Q35: one command that catches a bad patch

**Track** the loop itself. **Why** In Q25 the two large harms both slipped past a careful agent: one patch switched an earlier repair off, checked with a single lucky trial, and one broke a case that nobody played. A robot that is patched on the fly needs an answer in a minute: what did I break?

**Do.**
1. `loop.py regress TRACK BODY`: plays the body and its parent on every family, and on every earlier fault it was repaired for, the same trials for both. Start with a few trials per case and add more only where the answer isn't clear yet (a sequential test), so that a clean patch passes quickly. Print one line per case: held, broken, not sure. Keep the list of cases beside
   the body, so that each repair adds its own.
2. Set its error rates by simulation, with spreads from real records: how often does it miss a loss of 0.1, how often does it cry wolf, how many minutes on 4 cores? Try it on Q25's 52 patches, whose true harm is known.
3. **Does it help?** Repeat Q25's chain of four faults with the command and without, three chains each, with four new sealed faults. Q25's encoder fault was too easy; leave that kind out.
4. **A long body.** Q25 found nothing for small parts, but its walker had 287 lines. The kitchen body has thousands. Take three failures from the `kitchen` cards that practice kitchens show, and compare fresh agents on the body as it is and on the same body with its skills cut apart, contracts stated. If your machine can't run the kitchens, use the G1
   controller of `g1-floor-v2` and say so.
5. Write what made a patch safe into a page of at most 40 lines that a patching agent can read first.

**Hand in** the command as a patch to `loop.py` with tests, the page, report and cards.
