# L15 review: learning from peers

**Verdict: valid and ready to freeze, with a narrower claim.** Nominee: E, claim plus check. The headline "facts about the task cross and facts about the body do not" should be rejected as a finding, because the generator builds it in. What can be tested is whether E beats practising alone, including when half the lessons are false.

## Pass mark (preregistered)
All of: mean gain at least +0.05; no regime below -0.03; earlier skills no more than 0.03 below base in any regime; wrong approach no more than 0.03 above base in any regime. E meets all four on discovery (+0.350, +0.307, +0.115; mean +0.257).

The likeliest failure is wrong approach under contradiction. It was +0.011 in discovery and +0.026 on my first 12 fresh blocks, but +0.007 on 24 more. From those 24, I estimate about a 2% chance of breaking the limit.

## Is the result built in?
**The headline is.** "Different calibrations" is defined as a new body with exactly the same contact points and rules, and the record stores those separately. A body-free record must survive that. The lab says so itself.

**E's gain is not entirely.** I broke the clean split by making part of each contact point belong to the body, without telling the learner. Different calibrations, change against solo:

| Contact variance owned by the body | Rule shift (sd) | E | F, no check |
|---|---|---|---|
| none (as delivered) | none | +0.318 | +0.339 |
| 25% | none | +0.263 | +0.298 |
| 50% | none | +0.234 | +0.258 |
| 100% | none | +0.214 | +0.186 |
| 50% | 0.15 | +0.124 [.069, .177] | +0.068 [-.001, .127] |

E also gained +0.196 with an unmodelled 30 mm fingertip error. So its gain shrinks but survives. With an unrelated donor E loses 0.046 [-.087, .003], so it can fail.

## Other tests
Fresh seeds, 12 blocks of 10 episodes unless stated.

- **Does checking pay?** At the lab's trust settings E beats F by +0.117 under contradiction. Much of that is F trusting too strongly. Against F with looser trust (picked on one seed set, tested on 24 blocks of another), E still leads by +0.025, +0.026 and +0.035 [.012, .060]. The benefit is real but far smaller than reported.
- **"Raw experience does serious damage" is about naive replay.** When I let the receiver model the donor's body separately, the same raw trials gained +0.370 with different calibrations, more than any delivered arm. It still loses under contradiction (-0.072), and it breaks when contacts depend on the body (-0.153 at 25%).
- **Effort is not equal in total.** Each donor adds 30 inherited trials. A solo learner scores 0.862 with 32 trials and 0.918 with 46. E reaches about 0.84 with 16 of its own when lessons are true. The benefit is saving the receiver's trials, not total practice.
- **Baseline:** strong. Other exploration settings scored 0.492 to 0.540 against 0.525 as delivered.

## Checks

| Check | Result |
|---|---|
| Discovery rerun, four shards merged | byte-identical, sha256 `1a587853...` |
| Lab tests | 12 of 12 pass |
| Files against preregistered checksums | match; the zip and the folder hold the same code |
| Method names | only select policy options |
| Leaks | none found: the learner sees noisy trial results and the donor's record, never hidden values |
| Luck | same targets, slips and noise per trial in every arm |
| Mechanism ran | yes: checks accept 98% of true and 14% of false lessons (lab's log, not rerun) |

## Claim to freeze
"In this synthetic world, a receiver that tests a donor's claims with two trials per skill beats practising alone for the same number of its own trials, when no more than half the lessons are false." With all lessons false it loses about 0.09 (lab's sensitivity run). E's lead over G is a coin flip.

Scripts and logs: `scripts/l15_adversarial.py`, `scripts/l15_followup.py`.
