# Q10 plan, written before any body was grown

**Question.** Does a G1 controller regrown from notes match one patched from the champion's code, when both get the same budget and the same trained networks?

**Arms**, 4 growers each, all with the same interface description and the two sealed networks:

| Arm | Gets the notes | Gets the champion's code |
|---|---|---|
| `notes` | yes | no |
| `none` | no | no |
| `both` | yes | yes |
| `code` | no | yes |

Growers are fresh subagents (Opus 5.6, medium effort). The prompt is [PROMPT.md](PROMPT.md), the same for all but one line per extra. Folder names are random. Each gets
60 practice trials and 60 minutes, metered by [grow.py](tools/grow.py), adapted from Q03. The interface description holds how the networks are fed, because the brief gives that to
everyone. It leaves out when to switch between them, mirroring, falls and every reflex: that is what the notes or the code add. All 16 run side by side.

**The notes** hold no code. They come from the cards, Q05's report and the raw logs. The notes therefore know Q05's three reflexes, and the champion's code doesn't:
`both` against `code` and `notes` against `none` measure the notes, `notes` against `code` compares the two ways to inherit.
Before growing, a fresh reader answers questions from the notes alone, and what it gets wrong is fixed.

**Score.** After the last body is finished, 12 fresh seeds per family are drawn at random from 500,000 to 999,999. All 16 bodies, the champion and Q05's candidate play the
same 60 trials. A body that crashes scores zero and stays in.

**Reading it.** The unit is the body: a body's score is its mean over the 60 trials.
1. Main comparison: `notes` minus `both`, regrown against patched with the same knowledge. Two-sided permutation test over the 8 bodies (the smallest possible p is 0.029).
2. Then `notes` minus `code`, and the two effects of the 2 x 2 table (notes, code), each with the same kind of test.
3. Every body against the champion and Q05's candidate, per family, with falls. Paired differences over trials describe one body, not an arm.

Four bodies per arm can only show large differences. With no clear difference, the report says so and gives the range that remains possible.

**What would make me drop the idea of regrowing here:** `notes` bodies more than 0.01 below `both` on average, or two of four that don't reach the champion.

**Leaks.** Every tool call of every grower is searched for paths outside its folder. Results are given with and without bodies that looked.

**Hand-in.** The best body on the 60 trials becomes `candidate/`. Being the best of 16, its score is flattered, so it is played again on 60 new trials beside the champion
and Q05's candidate, and that second score is the one to believe.

## Added at 14:35 UTC, before any body was finished or compared

All 16 growers were cut off at the same moment, 20 minutes in, when the account's usage limit ran out. Each had used 28 to 42 trials. They can't be woken again, so a fresh grower
carries on in each folder with the remaining trials and 40 minutes. It gets its predecessor's files, results and every body version ([CONTINUE.md](CONTINUE.md)),
but not the predecessor's thoughts. This hits all arms alike, but it makes every body the work of two minds, and the code arms may hand over more easily. They run in two blocks of eight, two of each arm.
From here on [watch_opens.py](tools/watch_opens.py) also logs every file that is opened outside a grower's folder.
