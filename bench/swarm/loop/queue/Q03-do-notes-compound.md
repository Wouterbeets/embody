# Q03: do notes compound?

**This is the question the whole loop rests on.** Does a mind that gets the last round's notes build a better body than one that doesn't, and is
it better to patch the old body or regrow it from notes?

**World** `robo12`. **Minds** Fresh Opus 5.6 subagents at medium effort. One subagent grows one body.

| Arm | Gets |
|---|---|
| cold | the kit's interface only |
| notes | the interface and the cards (`loop.py digest robo12`), no code |
| code | the champion's files, no cards |
| both | the champion's files and the cards |

Four subagents per arm, 16 in all, at most four at once. Before starting, write down the prompt template (identical apart from the attachments), the
budget (60 practice trials and 40 minutes each) and the analysis. Keep every subagent in its own folder, and check afterwards that none read another arm's files.

**Score** all 16 bodies and the champion on the same 72 fresh trials (seeds you draw after the last body is finished, 500,000 to 999,999). The unit is the
body, not the trial: report all 16 scores, the arm medians, and exact permutation tests on body means. With four per arm only a large effect can show, so say what size you could have seen.

**Then one more generation.** Distil the logs of the best `notes` body and the best `both` body into new cards ([REGROW.md](../REGROW.md)) and repeat `notes` and `cold` once with the new
cards. Does the gap grow?

**Hand in** the table, each body, the prompts, token counts if you can see them, and what the notes were missing when they failed.
