# Q10: regrow the G1's controller from notes

**Track** `g1-floor`. **Why** Patching keeps old habits. Regrowing from notes has worked better than expected in the kitchen, but it was never tested against a patched body on equal terms.

**Two jobs, kept apart.**
1. **You are the editor.** Read the g1-floor cards, the reports and logs of Q05 (and Q06 if it is finished), and run `loop.py distill` over the logs. Write `notes.md` as [REGROW.md](../REGROW.md) says: what works and why, what
   failed, and the numbers a new body needs. No code. The two trained networks are given to every grower as sealed parts, with a description of their inputs, outputs and rates: they can't be regrown without a GPU.
2. **Fresh subagents are the growers** (Opus 5.6, medium effort). They never see the champion's `controller.py`, Q05's code or this repository's history. They write everything around the networks.

**Arms,** 4 growers each, same budget (60 practice trials, 60 minutes): notes and networks; networks and interface only; the champion's code to patch, with the notes; the champion's code without notes.

**Score** all 16 bodies, the champion and Q05's candidate on 60 fresh practice trials (seeds 500,000 to 999,999) drawn after the last body is finished. The unit is the body, not the trial. Report every body, also the failed ones.

**Check for leaks.** Search each grower's tool calls for paths outside its folder. Give the results with and without any body that looked.

**Hand in** the best body as `candidate/`, whichever arm it came from, and the final `notes.md`. If the regrown bodies lose, list what the patched ones know that the notes left out. That list is the most useful result.
