"""One family = one common world, strong control, eight causal contrasts, three regimes."""

LABS = {}


def lab(code, title, baseline, regimes, interventions, guard):
    arms = interventions.split("|")
    worlds = regimes.split("|")
    if len(set(arms)) != 8 or len(set(worlds)) != 3 or code in LABS:
        raise ValueError(code)
    LABS[code] = {
        "question": title,
        "baseline": baseline,
        "regimes": worlds,
        "arms": dict(zip("ABCDEFGH", arms)),
        "guard": guard,
    }


lab(
    "L01",
    "Can changing torso pose rescue an otherwise unframed reach?",
    "Fixed torso, nine arm initializations",
    "low|middle|high",
    "yaw|pitch|coupled|yaw then pitch|yaw opposite pitch|small grid|wide grid|staggered fan",
    "Static public geometry only. Report reach and framing separately. This lab is the supplied calibration; reproduce without edits.",
)
lab(
    "L02",
    "When is the last useful look on a continuous approach?",
    "Fixed-duration Cartesian approach with a recent target estimate",
    "straight|side entry|high target",
    "look before reach|look halfway|late look|two glances|continuous servo|uncertainty trigger|planned occlusion handoff|motion slowed equally",
    "Solve the whole path, fixed world target. Charge extra motion and reject discontinuities. Measure usable correction before contact, not endpoint pose alone.",
)
lab(
    "L03",
    "Which observation clock makes a moving hand useful?",
    "Timestamped last observation with a fixed delay correction",
    "fixed delay|jitter and dropouts|drifting clock",
    "capture-time FK|median lag|interpolated pose history|velocity extrapolation|palm clock|scene clock|bounded fused clock|abstain when stale",
    "Delay delivery, not physical truth. No sample from the future. Include timestamps with a deliberate offset and distractors.",
)
lab(
    "L04",
    "When should a hand trust sight over its own position estimate?",
    "FK plus target re-anchoring",
    "camera offset|hand occlusion|moving target",
    "absolute image target|relative palm gap|predicted fingertip gap|pixel Jacobian|velocity lead|outlier gate|uncertainty fusion|touch-lock then release",
    "Score final true error under equal travel budgets; include wrong-hand identity, sign inversion and no motion. No perfect measurements as features.",
)
lab(
    "L05",
    "Can touch teach distance without teaching the wrong thing?",
    "A conservative per-attempt depth correction",
    "rigid handle|compliant target|wrong link hits first",
    "tracking stall|load residual|change point|multi-link veto|vision agreement|retrospective labels|censored misses|robust retained calibration",
    "Hold back a new depth per trial. Touching a counter is not touching a button. Evaluate harm on clean as well as biased estimates.",
)
lab(
    "L06",
    "How do we recognize a changed body rather than a changed world?",
    "Robust pooled bias estimate",
    "sensor drift|actuator drift|both with noise",
    "single static pose|two views|mirrored motion|wrist sweep|multi-speed probe|active information gain|separate slow and fast drift|ambiguity abstention",
    "Measure downstream error after a fixed number of observations, include an unidentifiable case, prohibit direct access to true offsets.",
)
lab(
    "L07",
    "Should a saved stumble teach the route planner?",
    "Replan after a failed walk, not after a save",
    "persistent blocker|harmless brush|blocker later removed",
    "hard blacklist|short TTL|soft spatial risk|per-stance penalty|two-hit confirmation|footprint evidence erasure|costed probe|hierarchical risk and revisit",
    "Use a synthetic placement world. Penalize paralysis, false detours and repeat hits. Same paths, opportunities and disturbances for all.",
)
lab(
    "L08",
    "Can an agent change a false precondition instead of retrying?",
    "Cost-aware routing around fixed obstacles",
    "movable|immovable|must remain open",
    "new stance|inspect then decide|move blocker|avoid creating blocker|resume saved parent|alternative hand|ask for missing effect|effect planner with preserve set",
    "A blocked-goal simulator, not an oven dynamics claim. Charge observations and interventions; any forbidden effect is a failure. Include reversible traps.",
)
lab(
    "L09",
    "Can we tell a catch that failed from a reach that was interrupted?",
    "Named attempt with timeout and neutral preemption",
    "unrelated preemption|physical defeat|late or missing receipt",
    "fail-before-void|explicit physical outcome|parent survives handoff|postcondition dwell|applied-only credit|competing causes|conservative unknown|hierarchical settlement",
    "Drive the public Loop with a synthetic observation stream. Judge independently labeled physical outcomes and follow-up behavior. Never modify the kernel.",
)
lab(
    "L10",
    "How can a cheap controller remember a new failure without forgetting old expertise?",
    "Tuned recency-weighted breaker with one probe",
    "clean noisy skill|abrupt reversal|alternating contexts",
    "lifetime ledger|sliding window|decayed counts|Bayesian change point|context keyed trust|consecutive miss veto|learned hazard gate|contextual single rearm",
    "Use the same losses, unavailable-action costs, tuning data and trial count. Score total utility over opportunities, not precision of attempted actions.",
)
lab(
    "L11",
    "When is paying for a visiting mind actually worth it?",
    "A tuned repeated-failure alarm",
    "rare fixable fault|unfixable obstruction|two faults during one visit",
    "pre-trouble trust|live trust|parent progress veto|decomposition change|deduplicated debt|warm nudge|cheap diagnosis first|expected value of information",
    "Simulate visitors as fixed-cost, delayed interventions. No real model calls. Charge missed opportunities and false wakes. Describe assumptions, not cognitive proof.",
)
lab(
    "L12",
    "Can a small learned predictor improve intervention choice over a rule?",
    "Best tuned phase-aware linear rule",
    "seen perturbations|held-out load|spurious background",
    "logistic risk|tiny MLP|residual dynamics|action-conditioned outcomes|shared latent forecast|action swap negative|action shuffled placebo|ensemble with abstention",
    "Build a synthetic dynamic plant with intervention-dependent outcomes. Match observations and labels. Split by independent episodes. Score closed-loop utility and report training cost; a latent proxy is not a JEPA replication.",
)
lab(
    "L13",
    "What is the cheapest useful kind of practice?",
    "Uniform practice with the same number of trials",
    "easy reset|costly recovery|unseen combinations",
    "hardest first|nearest success frontier|novelty|uncertainty|learning progress|recovery-tethered play|counterexample replay|mixed frontier and rehearsal",
    "Use an explicit toy skill DAG with measurable transfer and negative transfer. Charge returns; freeze the learner before testing and vary how the environment rewards novelty.",
)
lab(
    "L14",
    "Does birth order change the architecture a learner discovers?",
    "Interleaved sensory and task practice",
    "stable world|late sensor addition|new goal after practice",
    "sight first|task first|touch first|balance first|recovery first|random order|self-selected order|backward chaining",
    "Use an executable compositional learner, not a score table favoring a story. Same examples, final sensors, total steps and transfer test. Report architecture as well as success. These are proxies for real founder lives.",
)
lab(
    "L15",
    "What actually crosses between two robot lineages?",
    "Receiver practices alone for the same budget",
    "matching bodies|different calibrations|contradictory lessons",
    "copy code|transfer parameters|counterexample only|test only|claim plus check|receiver reauthoring|combined offer|shared experience replay",
    "Use disjoint donor and receiver histories, a data-matched solo control, an executable policy and read-only cases. Never execute instructions from an imported record. Measure retention of earlier skills.",
)
lab(
    "L16",
    "When does combining two improvements make a worse body?",
    "Select the stronger individual parent on development data",
    "compatible|hidden dependency|shifting environment",
    "unconditional merge|dependency-aware merge|gated specialist|learned selector|residual distillation|contextual fallback|consistency checks|negative-transfer veto",
    "Compare both specialties and a new composition on identical cases. Include textual clean merges with behavioral conflicts. Match total practice and separately report inherited training effort.",
)

if len(LABS) != 16:
    raise ValueError("incomplete design")
