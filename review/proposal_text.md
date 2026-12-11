# Touch to trust: physically grounded vision-language reasoning with electro-tactile fingertips for robotic manipulation in nuclear gloveboxes

PhD research proposal · University of Manchester and UKAEA (RAICo) · 2026-12-10 · Prathap Selvakumar

## Summary

A robot should treat what a vision-language model (VLM) says about an object as a hypothesis, test it by touch, and act only on what survives the test. This project builds that loop for manipulation in nuclear gloveboxes, where the same-looking container can hold air, solvent or sludge.

The core idea is an electro-tactile fingertip: capacitive electrodes stacked along each finger pad, plus an inductive coil. Pressed against a closed container, the electrodes read the liquid level and its permittivity and conductivity, so the robot knows what is inside and how much before it lifts. The VLM proposes; the fingertip and the wrist force sensor verify; disagreement between them triggers exploration, recovery, or a hand-over to the operator.

A working MuJoCo prototype (1,600 randomised episodes, same scenes for every agent) already shows the effect on a waste-sorting task:
- Success rises from 45% for an open-loop VLM to 92% with the grounded loop.
- Containers breached by excess force fall from 10% to 0%, and containers dropped or lost from 19% to 0%.
- The fingertip identifies the liquid in 97% of plastic and glass containers, estimates fill level to within 1% of container height, and catches 22 of 24 hidden dense fragments by cross-checking its predicted weight against the measured one.

The PhD will turn this into real hardware, learned models and RAICo glovebox trials, and answer where the approach fails: metal walls block the capacitive field, so sealed steel canisters need new exploratory actions.

## Background and motivation

VLMs give robots semantics, not physics. Systems such as SayCan [1], PaLM-E [2], RT-2 [3], OpenVLA [4] and π0 [5] map instructions and images to plans or actions. They know that glass is fragile and that a sealed canister is "probably heavy". They cannot know that this canister holds 1.5 kg of sludge. Gao et al. [6] showed that fine-tuning a VLM on physical concepts (mass, fragility, material) improves planning, but the estimates still come from appearance alone.

Touch closes part of the gap. Vision-based tactile sensors such as GelSight [7] and DIGIT [8] measure contact geometry and incipient slip. Calandra et al. [9] used vision plus touch to decide when to regrasp. Humans set grip force from a predicted weight and correct it reflexively, in under a tenth of a second, when the object starts to slip [10], and they use stereotyped exploratory movements (lifting, squeezing, shaking) to learn properties they cannot see [11]. Interactive perception formalises this idea for robots [12].

Contents of closed containers are an open problem. Matl et al. [13] estimated liquid properties in a container by shaking it and reading the wrist forces. Capacitive proximity sensing is mature on robot skins [14], but it has not been used, to our knowledge, as a fingertip contents sensor inside a language-driven manipulation loop.

The nuclear case makes this urgent. Glovebox work is still mostly manual or teleoperated. UKAEA's RACE team has shown robot-assisted glovebox teleoperation [15], and operator workload remains the limiting factor. Waste acceptance rules typically restrict free liquids in solid-waste routes. A robot that can tell a dry container from a part-filled one, without opening it, removes a characterisation step and a source of non-compliance.

## Research gap and questions

Current VLM-driven manipulators decide from appearance and rarely check the physical consequences of their actions. When they do detect failure, they replay the plan without asking why it failed, which is what our retry baseline does: it detects drops but still succeeds only 46% of the time. The gap is a loop that states physical hypotheses, tests them with the right sensor, and revises the plan from the result.
- RQ1 – Sensing. Can a fingertip that combines capacitive, inductive and force sensing infer the contents of a closed container (liquid type, fill level, hidden solids) reliably enough to plan a grasp?
- RQ2 – Verification. How should a VLM's physical hypotheses (mass, fragility, contents) be represented with uncertainty, and fused with touch so that a disagreement is detected and explained in language?
- RQ3 – Exploration. When the hypotheses are uncertain, which exploratory action (squeeze, heft, tilt, shake) gives the most information per second and per unit of risk, and can the VLM choose it from the physics of the situation, for example "a steel wall shields the capacitive field, so weigh it instead"?
- RQ4 – Recovery and autonomy. How can the robot detect, classify and recover from slips, drops and wrong placements, and decide when to hand over to a human operator, so that autonomy rises without loss of safety?

## Proposed approach

The robot runs a hypothesise–probe–verify–act loop. The VLM supplies the hypotheses, the fingertip and wrist test them, and only verified quantities set the grip force, the route and the destination.
[Diagram: hypothesise–probe–verify–act loop · as built in the prototype]


The verify step is where the project's novelty sits: a disagreement between the electro-tactile prediction and the measured weight is a finding, not noise, and it is explained back to the operator in language.

Electro-tactile fingertip (RQ1). Flexible electrodes on each pad form a column of mutual-capacitance taxels. Driving them with AC at several frequencies gives the real part (permittivity, which separates oil, solvent and water) and the loss part (conductivity, which separates water from sludge). The wetted taxels give the fill level. A planar coil reads eddy currents, which identify steel or lead walls and metal fragments. The design builds on the multi-layer e-skin work in the supervisory team [16], and will be calibrated per wall material and thickness.

Physical hypotheses from the VLM (RQ2). The VLM returns a structured claim: target, material, typical mass with a range, a safe force limit, the likely contents and the sensing modality that will work through this wall. Each claim carries an uncertainty, so the planner knows which ones to test. Learned models map raw sensor signals to properties; representation learning for multimodal signals is a strength of Prof. Yin's group.

Verification and fusion (RQ2). Predictions and measurements are fused in a belief over contents and mass. A disagreement beyond three standard deviations is flagged and explained ("weighs 1.51 kg, contents predict 1.01 kg: hidden solid likely"); the robot then acts on the measured weight.

Exploratory actions (RQ3). Heft, squeeze, tilt and shake each reveal different properties at different risk. The planner will choose the action with the best information gain per second and per unit of risk. For metal containers, where capacitance fails, a shake test that reads the sloshing response at the wrist [13] is the first candidate.

Recovery and shared autonomy (RQ4). A failure taxonomy (missed grasp, lid contact, incipient slip, drop, wrong bin, unsafe force) maps each failure to a recovery: re-perceive, regrip harder, reflexive grip increase, or re-route. When the safe force limit or the retry budget is reached, the robot stops and hands over to the operator with its evidence, in line with Dr Cheng's work on human-supervised autonomy.

## Preliminary work: a working simulation

I built the loop in MuJoCo [18] before applying, to test whether the idea holds up. The task: "Pick up the grey sealed steel canister and sort it: anything holding liquid goes in the blue bin, dry waste in the yellow drum." Each scene has a target container and two distractors. Liquid type (none, oil, solvent, water, sludge), fill level, friction, crush limit and a 10% chance of a hidden dense fragment are randomised and hidden from the agent. Camera pose estimates are noisy, with occasional outliers from glare.

[Image: Simulated glovebox cell: the gripper carries a sludge-filled plastic bottle to the blue liquid-waste bin]

The simulated cell mid-episode: the grounded agent lifts a plastic bottle whose contents its fingertip identified as sludge, and routes it to the blue liquid-waste bin. The caption bar shows its current reasoning step.
[Diagram: MuJoCo prototype, results/summary.json · 1,600 episodes, 4 container types × 100 seeds × 4 agents]


Four agents share the same VLM layer (a deterministic mock, so runs are reproducible): open-loop execution; open loop plus a camera retry; haptics (guarded approach, heft, slip reflex, drop recovery, escalation); and haptics plus the electro-tactile fingertip.
- Haptics remove the physical failures. Drops and breaches go from 29% of open-loop episodes to 0%; the guarded approach alone stopped pads from crushing lids after a bad pose estimate. A camera retry does not help: it re-runs the same physics and breaches more containers (15%).
- The fingertip fixes the reasoning failures. On plastic and glass containers the grounded agent never puts a container in the wrong bin, identifies the liquid in 97% of cases and estimates fill level to under 1% of container height. Predicting mass before lifting cuts slips on plastic bottles from 0.82 to 0.23 per episode.
- Disagreement is informative. In 22 of 24 containers with a hidden fragment, the measured weight contradicted the electro-tactile prediction by more than 3σ, and the agent reported it.
- The remaining 6.5% wrong-bin errors are all metal containers. Steel and lead walls shield the capacitive field, so the agent falls back on weight, which cannot tell a little liquid from a heavier shell. This is RQ3's starting point.

[Image: Electro-tactile sensing: taxel profiles, liquid signatures, and fill estimates]

(a) The taxel column works as a level gauge; through a steel wall it reads nothing. (b) Permittivity and loss separate the four liquids. (c) Fill estimates against ground truth in closed-loop episodes.

The sensor model is first-order (no fringe fields, wall thickness or drift), so these numbers are an upper bound on what hardware will achieve. Code, figures and an annotated video are in the accompanying repository.

## Work plan

The plan runs hardware first, because every later question depends on real sensor data, and places the glovebox trials at month 30 so there is time to act on what they show.
[Diagram: proposed plan · 42 months, months counted from the start date]

1. WP1 Foundations (M0–M6). Literature review, radiation-area and glovebox safety training, and porting the simulation to the RAICo robot's kinematics.
2. WP2 Fingertip (M3–M18). Electrode and coil design on flexible PCB, an impedance front end, and calibration on liquids and wall materials (plastic, glass, steel, lead). Target paper: sensor and dataset (IEEE RA-L or ICRA).
3. WP3 Verification (M9–M24). Structured VLM hypotheses with uncertainty, Bayesian fusion with touch, and language explanations of disagreements. Target paper: CoRL or RSS.
4. WP4 Exploration (M18–M32). Information-per-risk action selection; shake and tilt tests for metal containers.
5. WP5 Recovery and autonomy (M24–M38). Failure taxonomy, recovery policies and operator hand-over, evaluated in RAICo glovebox mock-ups with UKAEA. Target paper: IEEE T-RO or IJRR.
6. WP6 Thesis (M36–M42).

## Evaluation, facilities and contributions

Every method is judged against the same four baselines as the prototype, on the same scenes, in simulation first and then on hardware.
| Measure | What it tests | Prototype result (grounded agent) | 
| Task success (correct bin, intact container) | Whole loop | 92% (open-loop VLM: 45%) | 
| Containers breached or dropped | Physical safety | 0% (open-loop VLM: 29%) | 
| Liquid identification accuracy | RQ1 sensing | 97% through plastic and glass | 
| Fill-level error | RQ1 sensing | under 1% of container height | 
| Hidden-content detection | RQ2 verification | 22 of 24 fragments flagged | 
| Slips before a secure grasp | RQ2/RQ3 efficiency | 0.23 per episode on bottles (haptics only: 0.82) | 
| Operator hand-overs, and whether each was justified | RQ4 autonomy | 1.2% of episodes | 

Facilities. Bench work uses a parallel gripper fitted with the fingertip on a collaborative arm in Manchester. Integrated trials use RAICo's glovebox mock-ups with UKAEA engineers, with surrogate (non-active) liquids and containers. Hardware results will be released as an open dataset of electro-tactile readings, labelled with contents.

Expected contributions.
1. An electro-tactile fingertip that senses the contents of closed containers, with a calibrated model and open dataset.
2. A method for turning VLM output into testable physical hypotheses and verifying them by touch.
3. Risk-aware exploratory action selection, including methods for metal containers.
4. A failure-recovery and hand-over framework evaluated in glovebox conditions with an industrial partner.

## Fit, risks and safety

Fit with the supervisory team. Dr Xiaoxiao Cheng works on visuo-tactile perception, contact-rich manipulation and human-supervised autonomy, with stated applications in constrained glovebox manipulation and robotic waste handling [17]; the fingertip, the recovery loop and the operator hand-over sit directly in that programme. Prof. Hujun Yin's group brings machine learning and vision systems for the learned sensor models and the VLM side. Dr Craig West at UKAEA anchors the requirements, the glovebox trials and the route to deployment.
| Risk | Likelihood | Mitigation | 
| Electrode signals too weak through thick or wet walls | Medium | Multi-frequency impedance; calibrate per wall; fall back to heft and shake, which already work in simulation | 
| Metal containers stay unobservable | High | Treat as a research result: RQ3 shake and tilt tests; report the limit honestly | 
| VLM priors are wrong or overconfident | Medium | Priors only set initial grip and which test to run; every action uses verified quantities | 
| Sim-to-real gap in friction and contact | Medium | Calibrate on the bench in WP2; keep the reflexive slip controller independent of the model | 
| Limited glovebox access | Low | Fix trial windows with RAICo early; use a mock-up in Manchester for most testing | 

Safety and ethics. All trials use surrogate, non-radioactive materials and follow RAICo and university risk assessments. The robot is designed to stop and hand over rather than exceed a force limit. Human-participant studies of operator hand-over, if any, will go through university ethics review.

## References
1. Ahn, M. et al. (2022). Do As I Can, Not As I Say: Grounding Language in Robotic Affordances. CoRL 2022. arXiv:2204.01691.
2. Driess, D. et al. (2023). PaLM-E: An Embodied Multimodal Language Model. ICML 2023.
3. Brohan, A. et al. (2023). RT-2: Vision-Language-Action Models Transfer Web Knowledge to Robotic Control. CoRL 2023.
4. Kim, M. J. et al. (2024). OpenVLA: An Open-Source Vision-Language-Action Model. arXiv:2406.09246.
5. Black, K. et al. (2024). π0: A Vision-Language-Action Flow Model for General Robot Control. arXiv:2410.24164.
6. Gao, J. et al. (2024). Physically Grounded Vision-Language Models for Robotic Manipulation. ICRA 2024.
7. Yuan, W., Dong, S., Adelson, E. H. (2017). GelSight: High-Resolution Robot Tactile Sensors for Estimating Geometry and Force. Sensors 17(12), 2762.
8. Lambeta, M. et al. (2020). DIGIT: A Novel Design for a Low-Cost Compact High-Resolution Tactile Sensor with Application to In-Hand Manipulation. IEEE RA-L 5(3).
9. Calandra, R. et al. (2018). More Than a Feeling: Learning to Grasp and Regrasp Using Vision and Touch. IEEE RA-L 3(4).
10. Johansson, R. S., Westling, G. (1984). Roles of glabrous skin receptors and sensorimotor memory in automatic control of precision grip when lifting rougher or more slippery objects. Experimental Brain Research 56, 550–564.
11. Lederman, S. J., Klatzky, R. L. (1987). Hand movements: A window into haptic object recognition. Cognitive Psychology 19(3), 342–368.
12. Bohg, J. et al. (2017). Interactive Perception: Leveraging Action in Perception and Perception in Action. IEEE T-RO 33(6).
13. Matl, C., Matthew, R., Bajcsy, R. (2019). Haptic Perception of Liquids Enclosed in Containers. IROS 2019.
14. Navarro, S. E. et al. (2022). Proximity Perception in Human-Centered Robotics: A Survey on Sensing Systems and Applications. IEEE T-RO 38(3).
15. Tokatli, O. et al. (2021). Robot-Assisted Glovebox Teleoperation for Nuclear Industry. Robotics 10(3), 85.
16. Devillard, A. W. M., Dutta, A., Zhang, Z., Cheng, X., Kaboli, M., Burdet, E. (2025). Modular, Multi-Layer e-Skin for Robotics Investigations and Applications. IEEE World Haptics Conference 2025, 15–23.
17. Xiaoxiao Cheng, research profile. University of Manchester Research Explorer, accessed 10 December 2026.
18. Todorov, E., Erez, T., Tassa, Y. (2012). MuJoCo: A physics engine for model-based control. IROS 2012.
