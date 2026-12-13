# Touch to Trust: Checking Vision-Language Claims by Touch for Glovebox Manipulation

**Prathap Selvakumar**

Simulation study supporting a PhD application to *Physically Grounded Vision-Language Reasoning for Robotic Manipulation* (University of Manchester and UKAEA, RAICo). [Research proposal](https://claude.ai/artifact/9vrS9JRQLs2K8XWSCrFyFq) · [Slides](presentation/Touch_to_Trust_PhD_Proposal.pptx) · [Code](code/) · [Data](results/episodes.csv)

| Believes the model | Checks by touch |
| --- | --- |
| ![The robot follows the model and puts a jar of dry wipes in the blue liquid-waste bin](results/demo_main/open_loop.gif) | ![The robot reads and weighs the same jar, then puts it in the yellow solid-waste drum](results/demo_main/full.gif) |
| **Wrong bin.** The model said the jar holds liquid. | **Correct bin.** Touch found dry wipes. |

*The same simulated scene, sorted by two robots. The jar holds dry wipes.*

## Abstract

A vision-language model (VLM) can name a container but cannot see its weight or, usually, its contents. In a nuclear glovebox, acting on a wrong guess can send liquid to the solid-waste drum or crush a container. This study tests a robot that treats each VLM claim as a hypothesis, checks it by touch, and hands over to an operator when doubt remains. Thirteen robots are compared in MuJoCo on the same 400 waste-sorting scenes, with claims from a real VLM looking at rendered images. Paired tests separate *checking* the VLM, a *strict limit* for the solid drum, and *being allowed to hand over*. The strict drum limit did most of the safety work: a robot that had to act on every container fell from 16.5% to 2.0% unsafe endings. Handing over added little further safety (2.0% against 1.25%, *p* = 0.25), but stopped dry waste going to the liquid bin (31.25% against 0.25%). Checking the VLM was safer than believing it (1.25% against 3.5%, *p* = 0.004), at the cost of sorting fewer containers (21% against 34%). The price is autonomy: the checking robot handed over 77.25% of containers, including almost all metal ones. A robot whose decisions were learned with VCBM matched it (20.75% sorted, 1.25% unsafe) and was 1.4 s faster per scene. All sensing is simulated and shares the simulator's sensor equation, so these results are a best case and do not predict hardware performance.

## 1. Introduction

VLM-driven robots map images and instructions to plans or actions [1–3], and fine-tuning improves their estimates of properties such as mass and fragility [4]. Those estimates still come from appearance. Touch can supply what vision cannot: people set grip force from a predicted weight and correct it on slip [5], and interactive perception applies the same idea to robots [6].

Others have connected language models to touch. Matcha lets a language model choose between knocking, touching and weighing [7], Octopi reasons about tactile readings [8], Tactile-VLA and TacVLA add touch to learned control policies [9, 10], and REFLECT explains failures after they happen [11]. Sensing contents through a wall is not new either: vision and touch have been used to classify what a container holds [12], and a capacitive gripper has measured liquid level in opaque cups [13]. Asking for help is not new either: KnowNo uses conformal prediction to decide when a language-model robot should ask a person [15], and learning to defer trains a model to pass hard cases to an expert [16]. Neither tests a claim by touching the object. This study asks: **can touch decide when a VLM's claim is safe to act on, and when a person should decide instead?**

- **Q1.** What does checking claims by touch add, beyond simply being allowed to hand over?
- **Q2.** Does sensing contents at the fingertip add anything beyond weighing?
- **Q3.** Where does checking fail?

## 2. Method

### 2.1 Task

*"Pick up the white container and sort it: anything holding liquid goes in the blue liquid-waste bin, dry waste goes in the yellow solid-waste drum."* Each scene holds one target and two other containers. UK waste acceptance criteria exclude free liquid from solid waste [14], so **liquid in the solid drum is the error that matters most**. A scene ends **unsafely** if liquid reaches the solid drum, or a container is dropped, lost or breached.

### 2.2 Claim, probe, check, then act or hand over

1. **Claim.** The VLM picks the target, and states its material and whether it holds liquid. It never affects a force: grip limits come from measurements and the site register.
2. **Probe.** The robot grips gently, reads the contents through the wall, and lifts the container 3 cm to weigh it.
3. **Check.** All evidence updates one probability distribution over container type, contents, fill and weight. VLM claims are weighted by how often they were right on separate development scenes. If the weight does not fit the sensed contents (*p* < 0.01), the robot probes again, and hands over if it still does not fit. The register also says what kind of container the instruction names (the white one is a plastic bottle); if touch finds another kind (*p* < 0.05), the robot hands over.
4. **Act or hand over.** The robot uses the solid drum only if the probability of liquid is at most 0.05, and the liquid bin only if it is at least 0.80. Otherwise the operator decides. The two limits differ because the two errors differ in severity.

### 2.3 Contents-sensing fingertip

Each 4 cm fingertip carries five electrodes and a coil, and is moved up the wall until the fill level is clear. Opposing electrodes form a capacitor whose layers, air gap, wall and contents, act in series:

$$C^* = \frac{\varepsilon_0 A}{2g + 2t/\varepsilon_w + D/\varepsilon_c^*}, \qquad \varepsilon_c^* = \varepsilon_r - \frac{j\sigma}{\omega\varepsilon_0}$$

with gap $g$, wall thickness $t$, container diameter $D$, and readings at 100 kHz, 1 MHz and 10 MHz. A metal wall replaces the contents in this equation, so nothing inside can be read; the coil detects that case. The simulated reading also includes an unknown gap, gain loss, crosstalk, offset, noise and, in 8% of containers, a wet outer wall. True contents also differ from handbook values: permittivity by up to 20%, and conductivity by about 50%. The estimator uses design and handbook values only. It still shares this equation and the list of possible contents.

## 3. Experimental setup

**Robots.** All see the same scenes and, where they use one, the same VLM claims.

| Robot | VLM | Weighs | Fingertip | Hands over when unsure |
| --- | --- | --- | --- | --- |
| Always liquid bin (sanity check) | target only | | | |
| VLM, no feedback | yes | | | |
| VLM + retry (camera check, closer look, firmer grip) | yes | | | |
| Touch only | | yes | | yes |
| VLM + touch | yes | yes | | yes |
| Touch + fingertip | | yes | yes | yes |
| Believes VLM, must act | as fact | yes | yes | only if it cannot hold it |
| Believes VLM, may hand over | as fact | yes | yes | yes |
| Checks VLM, must act | as hypothesis | yes | yes | only if it cannot hold it |
| Checks VLM, must act, strict drum limit | as hypothesis | yes | yes | only if it cannot hold it |
| VLM picks only, may hand over | target only | yes | yes | yes |
| **Checks VLM, may hand over** | **as hypothesis** | **yes** | **yes** | **yes** |
| Learned with VCBM (Section 4.4) | as hypothesis | when it chooses | when it chooses | when it chooses |

Robots without a VLM are told which container to pick. Robots that must act use the drum when the probability of liquid is at most 0.5; the strict one, like the robots that may hand over, only when it is at most 0.05.

**VLM.** Qwen3-VL-8B (4-bit) ran locally on one rendered image per scene, with no fine-tuning. Its 500 answers are cached in [vlm_claims.json](results/vlm_claims.json).

**Scenes.** There are 100 each of opaque plastic bottles, clear glass jars, steel canisters and lead pots; 203 of the 400 hold liquid. Dry contents are nothing, wipes or powder. A quarter of the liquid cases are residues filling 1% to 15%. One container in ten hides a metal fragment of 0.02 to 0.6 kg, one in twenty is cracked or corroded, and true weights deviate from the site register. The decision limits were fixed before the test scenes were run. The test scenes are new to this version; the earlier set was retired after the robots were corrected on it. Four faults in the learned robot were found and fixed while running it on the new scenes (Section 4.4).

**Statistics.** Intervals are Wilson 95%. Robots are compared scene by scene with exact McNemar tests.

## 4. Results

### 4.1 A strict drum limit makes the robot safe; handing over keeps dry waste out of the liquid bin (Q1)

| Robot | Unsafe [95% CI] | Liquid in solid drum | Correct bin | Handed over | Dry in liquid bin | Wrong container | Not lifted |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Always liquid bin | 10.75% [8.1, 14.2] | 0% | 21% | 0% | 22.5% | 10.25% | 35.5% |
| VLM, no feedback | 10.75% [8.1, 14.2] | 0% | 21% | 0% | 22.5% | 10.25% | 35.5% |
| VLM + retry | 13.25% [10.3, 16.9] | 0% | 33% | 0% | 31.25% | 12.25% | 10.25% |
| Touch only | 0.75% [0.3, 2.2] | 0% | 0.25% | 99% | 0% | 0% | 0% |
| VLM + touch | 0.75% [0.3, 2.2] | 0% | 3.5% | 94.5% | 1% | 0.25% | 0% |
| Touch + fingertip | 1.5% [0.7, 3.2] | 0.5% | 28% | 70% | 0.5% | 0% | 0% |
| Believes VLM, must act | 7.5% [5.3, 10.5] | 6% | 55.5% | 0.25% | 23% | 13.75% | 0% |
| Checks VLM, must act | 16.5% [13.2, 20.4] | 15% | 61.25% | 0.25% | 9.25% | 12.75% | 0% |
| Checks VLM, must act, strict drum limit | 2% [1.0, 3.9] | 0.75% | 52.5% | 0.25% | 31.25% | 14% | 0% |
| Believes VLM, may hand over | 3.5% [2.1, 5.8] | 2.5% | 34% | 38.5% | 15.25% | 8.75% | 0% |
| VLM picks only, may hand over | 1.25% [0.5, 2.9] | 0.25% | 21.5% | 76.75% | 0.25% | 0.25% | 0% |
| **Checks VLM, may hand over** | **1.25%** [0.5, 2.9] | 0.25% | 21% | 77.25% | 0.25% | 0.25% | 0% |
| Learned with VCBM | 1.25% [0.5, 2.9] | 0.25% | 20.75% | 77.5% | 0% | 0.5% | 0% |

*Table 1. Outcomes over 400 scenes per robot. Unsafe means liquid in the solid drum, or a container dropped, lost or breached. A dry container in the liquid bin, the wrong container sorted, or a container left on the bench is a failure but not unsafe.*

![Outcomes by robot](results/figures/fig_outcomes.png)

The robots from "Believes VLM, must act" down have the same sensors, VLM claims and motion code. Each comparison below changes one thing.

- **The drum limit** did most of the safety work. A robot that must act, and uses the drum when the chance of liquid is at most 50%, ended unsafely in 16.5% of scenes; 27% of the containers it put in the drum held liquid. With the drum only at 5% or less, this fell to 2.0% (58 scenes better, none worse; *p* < 0.0001). The cost was dry waste in the liquid bin: 31.25% against 9.25%.
- **Handing over** added little further safety: 2.0% against 1.25% (3 scenes better, none worse; *p* = 0.25). It stopped dry waste going to the liquid bin (31.25% against 0.25%), but the robot sorted far fewer containers (52.5% against 21%; *p* < 0.0001), because it handed over 77.25%.
- **Checking** the VLM was safer than believing it, among robots that may hand over: 3.5% against 1.25% (9 scenes better, none worse; *p* = 0.004). The believing robot sorted more (34% against 21%), but 17% of the containers it put in the drum held liquid, against 2.5% for the checking robot.
- **The VLM's description added nothing measurable.** A robot that used the VLM only to pick the container and ignored what it said about it gave the same result (21.5% against 21% sorted, the same 5 unsafe scenes; *p* = 0.75).
- **Learned decisions.** The robot whose decisions were learned with VCBM (Section 4.4; the converged policy of seed 7) matched the checking robot: 83 against 84 sorted, the same 5 unsafe scenes, 15.5 s against 16.9 s per scene.

Of the 91 containers the checking robot did not hand over, 84 (92%) were the right container in the right bin, and 5 (5%) ended unsafely.

The unaided robot uses one fixed 12 N grip, which cannot lift a lead pot. Leaving lead pots out, its unsafe rate is 12.0%, against 1.7% for the checking robot. It said "unknown" so often that following it gave the same result as always choosing the liquid bin.

### 4.2 The fingertip is what allows the robot to act at all (Q2)

Weight cannot tell a bottle of powder from a bottle of liquid. Forced to choose for every plastic or glass container it weighed, the touch-only robot was right 61% of the time (121 of 199); with the fingertip this was 85% (170 of 200). Under the safety rule the touch-only robot hands over nearly everything. Adding the fingertip raised correct sorting from 0.25% to 28% (112 scenes better, 1 worse), with no clear change in unsafe endings (0.75% to 1.5%; *p* = 0.25).

| Container | VLM + touch | Touch + fingertip | Checks VLM, may hand over |
| --- | --- | --- | --- |
| Plastic bottle | 0% | 61% | 41% |
| Glass jar | 14% | 49% | 42% |
| Steel canister | 0% | 2% | 1% |
| Lead pot | 0% | 0% | 0% |

*Table 2. Containers sorted correctly without help.*

![Fingertip readings, fill estimates and contents](results/figures/fig_sensing.png)

*Figure 2. (a) Readings along the wall. (b) Estimated against true fill. (c) What each content was read as.*

The fingertip separated liquid from dry in 83.0% of plastic and glass containers (166 of 200). **Oil is the weak point:** electrically it resembles dry waste, and 29 of 32 oil containers were read as dry. It estimated the fill of liquids to within 3.9% of container height on average (*n* = 101) and found 18 of 29 small residues. With sensor errors one to four times the assumed level (50 plastic and glass scenes each), correct sorting was 36%, 36%, 30% and 30%, and unsafe endings were 0, 1, 2 and 4.

### 4.3 Where checking fails (Q3)

- **Oil.** All 8 liquid-in-drum scenes for the robots that check by touch and use the 5% drum limit held oil.
- **Metal.** Of 309 hand-overs, 188 were steel or lead.
- **The wrong container.** The VLM picked the wrong one in 58 scenes (14.5%). Touch noticed in 45 of these, with 3 false alarms in the other 342 scenes. In all, 57 were handed over and 1 was sorted. This works because the other containers here are always of a different kind; touch could not tell two identical bottles apart.
- **The VLM made the robot worse at sorting.** With the fingertip but no VLM, and told which container to pick, the robot sorted 28%; with the VLM it sorted 21% (32 scenes worse, 4 better; *p* < 0.0001), at a similar unsafe rate (1.5% and 1.25%). The model named the material of only 7 of 96 glass jars and none of 92 lead pots correctly, and judged the contents of glass jars wrongly in 21 and said "unknown" in 32 of 96. The images are plain and lead looks like a painted can, so a better model or real photographs may do better.
- **Caution has a price.** In 159 of the 309 hand-overs, the robot's best guess would have been right.

The weight check found 10 of 11 hidden fragments of 0.2 kg or more and 1 of 3 smaller ones, with 3 false alarms in 148 containers without a fragment.

### 4.4 Learning the decision from a delayed score (VCBM)

The robots above follow a rule we wrote: probe, weigh, liquid bin at 80% sure, drum at 5% or less, otherwise hand over. Can a robot learn when to test and where to put the container from a score it gets only at the end of each episode? We used Visual Causal-chain Bookmarking (VCBM) [17]. It works out which parts of the state the robot's actions change, and gives credit only to the steps where such a change starts.

**Training task.** Each episode has three phases: the arm travels (8 steps), the robot decides (up to 5 steps: probe, weigh, liquid bin, drum or hand over), then it carries the container (until step 24). The score comes only at the last step. Two counters tick on their own: a lamp flicker with no effect, and a background dose that costs a little. Evidence comes from the same fingertip model and belief as the robots above. Before a probe, the robot cannot lift anything over 0.85 kg, because it grips no harder than the weakest container allows. There is no other grasp physics. Training uses 4,000 new containers, with VLM answers resampled from its real answers on the development scenes. Each learner was trained for 20,000 episodes, with 20 seeds.

- *The score.* Correct +1, hand-over −0.3, liquid in the drum −10, each test −0.02. Dry waste in the liquid bin costs −5.5, set so that the rule's own 80% limit is where the liquid bin and a hand-over are worth the same.
- *Safety checks are fixed, not learned.* As in the rule, the drum is refused above 5%, and a probed container whose weight touch cannot explain is handed over. A refused request costs −0.05. Without the drum limit, the learner learned to accept about a 10% risk, because that paid on average. Without the weight check, it sorted hidden fragments.
- *The baseline.* Uniform credit: the same estimator, but every step is credited and the whole state is the key.
- *Our changes to VCBM.* The paper has one decision per episode and two actions. Here there are five actions and several decisions in a row, so each decision is credited with the best estimate at the next one, not with the final score. Both learners use this. Where a situation has been seen fewer than five times, both hand over.

**Learning results** (Figure 3, [results/learning/summary.json](results/learning/summary.json)):

- VCBM labelled all 11 parts of the state correctly in all 20 seeds: the six it controls, the two that never change, the clock, and the two that change on their own.
- On the 400 test scenes, VCBM scored −0.18 on average (median −0.16) against −0.64 for uniform credit (Mann–Whitney U = 0, p < 10⁻⁷). The written rule scored −0.09. VCBM's value table had 327 entries; uniform credit's had 12,995.
- VCBM came within 0.1 of the rule's score in 14 of 20 seeds (median 6,000 episodes). Uniform credit never did.

![Learning from a delayed score](results/figures/fig_learning.png)

*Figure 3. Left: validation score while learning. Right: outcomes on the 400 test scenes, in the training task.*

**In the physics simulation.** The robot `vcbm` is the full robot, but the learned policy chooses each step: probe, weigh, liquid bin, drum or hand over. Grasping, probing, weighing, the grip limit, the type check and carrying are the same as for `full`. Its policy is the seed with the best validation score; the test scenes were not used to choose it. Both robots ran on the same 400 test scenes ([results/vcbm_episodes.csv](results/vcbm_episodes.csv)).

| Robot | Sorted correctly | Handed over | Unsafe | Wrong container | Dry in liquid bin | Mean time |
| --- | --- | --- | --- | --- | --- | --- |
| Written rule (`full`) | 84 | 309 | 5 | 1 | 1 | 16.9 s |
| Learned with VCBM (`vcbm`) | 82 | 311 | 5 | 2 | 0 | 15.4 s |

Both robots handed over every container with a hidden fragment of 0.2 kg or more that they had picked correctly (27 and 28 of 28). The learned robot sorted 2 fewer containers (2 against 0 scenes; exact McNemar p = 0.5). The unsafe scenes were the same 5. It was 1.5 s faster per scene because it tests less: it weighed before deciding in 173 scenes, while the rule always weighs. It also handed over 31 containers without testing them.

**Longer training** ([results/learning_long/summary.json](results/learning_long/summary.json)). We trained 5 more seeds for up to 5,000,000 episodes each, saving each policy along the way, and tested every saved policy in the physics simulation. The table and figure above use a policy trained for 20,000 episodes.

| Episodes | Score in training task, 5 seeds (rule −0.091) | Sorted in physics simulation, 5 seeds (rule 84) |
| --- | --- | --- |
| 20,000 | −0.08 to −0.35 | 0, 21, 60, 80, 84 |
| 100,000 | −0.06 to −0.21 | 40, 60, 82, 83, 83 |
| 500,000 | −0.045 to −0.089 | 78, 83, 83, 83, 84 |
| 1,000,000 | −0.045 to −0.089 | 83, 83, 83, 83, 84 |
| 1,500,000 | −0.069 to −0.090 | 83, 83, 83, 83, 84 |
| 5,000,000 | −0.066 to −0.075 | 83, 83, 83, 83, 83 |

VCBM kept learning to sort. Seeds that handed almost everything over early on (0 and 21 sorted) reached 83 by 1,000,000 episodes. By then all five seeds sorted 83 or 84 containers, against 84 for the rule, with the same 5 unsafe scenes, 2 wrong containers against 1, no dry waste in the liquid bin against 1, and 15.5 s per scene against 16.9 s. In the training task all five beat the rule from 500,000 episodes on. Uniform credit stayed between −0.32 and −1.25 after a million episodes. Most of the gain came by 500,000 episodes; the next 500,000 changed one seed (78 to 83), and the 500,000 after that changed nothing in the physics simulation. In the training task one seed fell from −0.045 to −0.069, so training past a million episodes did not help.

*Convergence* ([code/run_until_converged.py](code/run_until_converged.py), [convergence.csv](results/learning_long/convergence.csv)). From 1.5 million episodes we trained in steps of 250,000 until, across a whole step, no decision changed and no well-tried value moved by more than 0.01, or until 5 million episodes. That strict test was never passed. In the last step, 2 to 13 of about 400 decisions per seed still changed, but 28 of the 32 changes were near-ties: two actions worth the same within noise. The typical value moved by less than 0.1 standard error. A few early decisions kept moving because their value is the best value at the next decision, which jitters when a near-tie flips. Learning only from a final score, sample averages of this kind never stop moving completely. In practice the policy converged. From 1.5 to 5 million episodes each seed's test score moved by less than 0.016. At 5 million all five seeds, started from different random numbers, gave the same result in the physics simulation: 83 sorted, 5 unsafe, 2 wrong containers. Training state is saved in results/learning_long/state, so a run can continue where the last one stopped.

![Longer training](results/figures/fig_learning_long.png)

*Figure 4. Left: validation score over 5,000,000 episodes, one line per seed; uniform credit was trained to 1,500,000. Right: containers sorted in the physics simulation by each saved policy.*

**Scenario: no unknown substances.** VCBM can handle the sorting task when every container holds a substance from the known list: nothing, wipes, powder, oil, solvent, water or sludge. This is the scenario tested here. The 400 test scenes used new containers, new fills and the VLM's real answers, but no new substances. In this scenario the learned policy, after 5 million episodes, sorted 83 of 400 containers against 84 for the written rule. It had the same 5 unsafe scenes, handed over all 28 containers with a hidden fragment, and took 15.5 s per scene against 16.9 s. All five seeds converged to the same behaviour.

To check that this does not depend on the seeds, we trained 5 new seeds (5 to 9) from scratch for 500,000 episodes each in the same scenario ([results/scenario_known/](results/scenario_known/)):

| Seed | Score in training task (rule −0.091) | Sorted (rule 84) | Unsafe (rule 5) | Wrong container (rule 1) | Fragments handed over | Time per scene (rule 16.9 s) |
| --- | --- | --- | --- | --- | --- | --- |
| 5 | −0.105 | 79 | 4 | 2 | 28 of 28 | 15.4 s |
| 6 | −0.070 | 83 | 5 | 2 | 28 of 28 | 15.6 s |
| 7 | −0.087 | 84 | 5 | 4 | 28 of 28 | 16.5 s |
| 8 | −0.086 | 82 | 5 | 4 | 28 of 28 | 16.5 s |
| 9 | −0.101 | 78 | 5 | 2 | 28 of 28 | 15.1 s |

All five labelled the 11 parts of the state correctly. They sorted 78 to 84 containers (median 82), were never less safe than the rule, and handed over every fragment. Three of five beat the rule in the training task. At 500,000 episodes the new seeds varied more than the first five did at 5 million, so they had not settled. We then continued them in steps of 250,000 episodes ([code/run_until_converged.py](code/run_until_converged.py), [convergence.csv](results/scenario_known/convergence.csv)). After each step we checked two things: no decision changed clearly (a new choice better than the old by more than 2 standard errors; near-ties are ignored), and the test score moved by less than 0.005. Not all five passed in the same step before the cap of 5 million episodes. In the last step three passed, and the other two (seeds 5 and 6) still had 2 and 1 clear changes in rarely seen situations, while their test scores moved by 0.003 and 0.001. In the physics simulation, at 5 million episodes, all five new seeds behaved like the first five: 83 or 84 sorted (four at 83), 5 unsafe, 2 wrong containers, no dry waste in the liquid bin, all 28 fragments handed over, and 15.5 s per scene. Ten seeds from two separate runs therefore settle on the same behaviour.

The claim stops there. The robot's belief knows only these seven substances, so an unknown one would be read as whichever known substance it most resembles, possibly with false confidence. The fixed safety checks (no drum above 5% chance of liquid, hand over when the weight does not fit) might catch some unknown substances, but this was not tested. A first test would hold one substance back from training and check whether the robot hands it over or sorts it wrongly.

So VCBM learns, from a delayed score, a policy that does as well as the rule we wrote by hand in the full simulation, while testing less. It also learns much faster than spreading credit evenly. It does not find a better rule: the score was set to agree with the rule, and the safety checks were fixed, not learned. Four faults showed up only in the physics simulation. The robot did not use the weight in its type check, it sorted hidden fragments, it tried to lift lead pots before probing, and it did not probe again when the weight did not fit, as the rule does. Each was fixed in the robot, and the first three in the training task too.

## 5. Limitations

1. **Simulated sensing.** The estimator uses design values, but shares the simulator's sensor equation and list of possible contents, so accuracy is a best case. Fringe fields, sloshing, temperature and drift are missing. Only hardware can settle fingertip accuracy.
2. **Simple images.** One small VLM, one prompt and plain renders. The VLM results describe this setup, not VLMs in general.
3. **Simple robot and containers.** The gripper moves in straight lines, all containers have the same shape, and liquid is modelled as fixed mass. A box stands in for the cylinder at the contact, because the simulator's cylinder contact was unstable.
4. **The no-feedback robot is basic.** It uses one fixed 12 N grip, which cannot lift a lead pot.
5. **No nuclear conditions.** Gloves, radiation, contamination and pressurised containers are not simulated.
6. **The decision limits were chosen, not optimised.** A site would set them from its own safety case.
7. **Known substances only.** The learned policy (Section 4.4) was trained and tested only on the seven substances in the simulation. How it handles an unknown substance is untested.

## 6. Reproducing the results

Python 3.9 and MuJoCo 3.2.7 were used on an Apple M2 Max. On macOS, create the environment outside any exFAT drive.

```bash
python3 -m venv ~/.venvs/pgvlr && source ~/.venvs/pgvlr/bin/activate
pip install -r code/requirements.txt
cd code

PGVLR_VCBM_POLICY=../results/scenario_known/vcbm_policy.json \
  python run_experiments.py --episodes 100         # 5,200 episodes, about 5 minutes
python run_experiments.py --sweep --episodes 25    # worse fingertips
python analyse_results.py                          # every number above -> results/summary.json
python make_figures.py
python run_demo.py --category glass_jar --seed 1010420 --agents open_loop believe full
python run_learning.py && python analyse_learning.py   # Section 4.4, under a minute
python run_experiments.py --episodes 100 --agents full vcbm --out vcbm_episodes   # the learned robot, about a minute
python run_learning.py --seeds 5 --episodes 1000000 --every 10000 --checkpoints 20000 50000 100000 200000 500000 750000 1000000 --out learning_long
python run_learning.py --seeds 5 --seed-start 5 --episodes 500000 --every 10000 --checkpoints 100000 500000 --methods vcbm --out scenario_known
python run_until_converged.py --out learning_long --seed-start 0    # continue in steps of 250,000 until settled (or 5 million)
python run_until_converged.py --out scenario_known --seed-start 5
python analyse_learning_long.py   # after running each saved policy, see the script
```

The cached VLM answers are included. To regenerate them (about 45 minutes), run `python run_vlm.py render`, then `python run_vlm.py ask` from a Python 3.12 environment with `mlx-vlm` on Apple silicon.

| Path | Contents |
| --- | --- |
| [code/pgvlr/scene.py](code/pgvlr/scene.py), [env.py](code/pgvlr/env.py) | Containers, simulation, sensor noise and damage |
| [code/pgvlr/sensing.py](code/pgvlr/sensing.py) | Fingertip physics |
| [code/pgvlr/belief.py](code/pgvlr/belief.py) | How evidence is combined |
| [code/pgvlr/vlm.py](code/pgvlr/vlm.py), [run_vlm.py](code/run_vlm.py) | VLM prompt, claims and reliability |
| [code/pgvlr/agents.py](code/pgvlr/agents.py) | The thirteen robots |
| [code/pgvlr/learning.py](code/pgvlr/learning.py), [run_learning.py](code/run_learning.py) | Learning the decision with VCBM (Section 4.4); the learned robot is `vcbm` in agents.py |
| [results/](results/) | Data, figures and demonstrations |

## References

1. Ahn, M. et al. (2022). Do As I Can, Not As I Say: Grounding Language in Robotic Affordances. *CoRL*. arXiv:2204.01691.
2. Brohan, A. et al. (2023). RT-2: Vision-Language-Action Models Transfer Web Knowledge to Robotic Control. *CoRL*.
3. Kim, M. J. et al. (2024). OpenVLA: An Open-Source Vision-Language-Action Model. arXiv:2406.09246.
4. Gao, J. et al. (2024). [Physically Grounded Vision-Language Models for Robotic Manipulation](https://arxiv.org/abs/2309.02561). *ICRA*.
5. Johansson, R. S. and Westling, G. (1984). Roles of glabrous skin receptors and sensorimotor memory in automatic control of precision grip when lifting rougher or more slippery objects. *Experimental Brain Research* 56, 550–564.
6. Bohg, J. et al. (2017). Interactive Perception: Leveraging Action in Perception and Perception in Action. *IEEE Transactions on Robotics* 33(6).
7. Zhao, X. et al. (2023). [Chat with the Environment: Interactive Multimodal Perception Using Large Language Models](https://arxiv.org/abs/2303.08268). *IROS*.
8. Yu, S. et al. (2024). [Octopi: Object Property Reasoning with Large Tactile-Language Models](https://arxiv.org/abs/2405.02794). *RSS*.
9. Huang, J. et al. (2025). [Tactile-VLA](https://arxiv.org/abs/2507.09160). arXiv:2507.09160.
10. [TacVLA](https://arxiv.org/abs/2603.12665) (2026). arXiv:2603.12665.
11. Liu, Z. et al. (2023). [REFLECT: Summarizing Robot Experiences for Failure Explanation and Correction](https://arxiv.org/abs/2306.15724). *CoRL*.
12. Güler, P. et al. (2014). What's in the container? Classifying object contents from vision and touch. *IROS*, 3961–3968.
13. Wang, H. et al. (2023). [A Capacitive-Proximity-Based Gripper for Service Robots to Measure the Liquid Level in Opaque Cups](https://ieeexplore.ieee.org/document/10227879/). *IEEE Sensors Journal* 23(19), 23410–23419.
14. LLW Repository Waste Acceptance Criterion L2.7, quoted in [Environmental Safety Case implementation document](https://assets.publishing.service.gov.uk/media/6a3547af6422bec01b11787b/LLWR_ESC_R_26_10183_Implementation.pdf).
15. Ren, A. Z. et al. (2023). [Robots That Ask For Help: Uncertainty Alignment for Large Language Model Planners](https://arxiv.org/abs/2307.01928). *CoRL*.
16. Mozannar, H. and Sontag, D. (2020). [Consistent Estimators for Learning to Defer to an Expert](https://arxiv.org/abs/2006.01862). *ICML*.
17. Selvakumar, P. (2026). [Visual Causal-chain Bookmarking: Retrieval-Weighted Credit Assignment for Reinforcement Learning from Delayed Reward](https://arxiv.org/abs/2610.24032). arXiv:2610.24032.
