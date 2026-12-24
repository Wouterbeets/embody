# L15 design, written before any simulation was run

Question: what actually crosses between two robot lineages? Synthetic world; the arm geometry is the public G1 chain.

## World
- Receiver and donor each drive the right arm through `prim_arm_fk`. Real joints = command + hidden 7-joint offset (the "calibration").
- Six skills. Each has a hidden contact offset (3-D, where the thing must really be touched relative to where it is seen) and a hidden approach rule: mode m1 below a threshold of a visible feature, m2 above it, three modes.
- A trial or test case succeeds if the mode is right, there is no random jam, and the tip is within tolerance of the contact point.
- Practice feedback: noisy tip position; jam or no jam; when not jammed, noisy displacement from tip to contact. Never the latent values.
- Skills 0 to 3 are new to the receiver. Skills 4 and 5 are earlier skills, already practised on its own body. The donor has practised 0 to 4 on its own body, in its own trials.
- Regimes: matching bodies (offsets nearly equal, same world); different calibrations (independent offsets, same world); contradictory lessons (nearly equal offsets, but two of the four new skills, and sometimes skill 4, have another contact offset and rule in the donor's world).

## Learner, the same for everyone including baseline
Joint Kalman filter on joint offsets and all contact offsets, plus a Bayesian posterior over approach rules. Practice goes round the four new skills; feature and mode are picked by information gain plus a bonus for making contact. Every arm has the same number of receiver trials. Checks are paid from that budget. Donor trials are inherited effort and are reported.

## Arms (each record is plain data, never executed)
- base: receiver alone.
- A copy code: donor's controller as a closed box for the new skills. Receiver may only trim the target it passes in.
- B parameters: donor's full belief (body, contacts, rules), widened by a fixed discount, fused with the receiver's own.
- C counterexamples: donor's jams (skill, mode, feature), nothing else.
- D test: two donor-chosen setups per skill, without answers.
- E claim plus check: contact and rule as point claims; two trials per skill decide accept or reject.
- F reauthoring: as B without anything about the donor's body.
- G combined: body belief accepted only if it predicts the receiver's own past trials; donor setups used as checks; contact, rule and counterexamples accepted per skill if the check passes.
- H replay: donor's raw trials treated as the receiver's own.

## Predictions
1. Matching: H and B best, since everything crosses. F close behind.
2. Different calibrations: F, E, G beat base. B and H lose much of their gain and damage earlier skills. A is poor.
3. Contradictory: B, F, H fall below their matching gain and may go below base; E and G lose least.
4. D has almost no effect, C a small positive one.
Disproof: if B or H do as well as F under different calibrations, body knowledge is not what fails to cross. If E or G do no better than F under contradiction, paying for checks is not worth it.
How a neutral learner wins: the body and contacts may be so quick to learn that nothing imported matters, and checks waste trials.

## Primary and guards
Score: success on fresh cases of the four new skills (read-only). Guards: success on earlier skills 4 and 5; share of new-skill test cases with a wrong approach (jam).
Extra controls outside the ledger: solo receiver given the donor's trial count too (data-matched); an unrelated donor (no-signal); an oracle for the ceiling.
What the world assumes: that knowledge splits into body, contact and rule. This is a real limit, and the lab cannot test it.
