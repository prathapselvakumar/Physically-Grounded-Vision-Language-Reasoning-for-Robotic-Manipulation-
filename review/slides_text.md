<!-- Slide number: 1 -->
![Simulated glovebox: gripper lifts a sludge-filled bottle and routes it to the liquid-waste bin](Simulation frame)
PhD RESEARCH PROPOSAL
Touch to trust
Physically grounded vision-language reasoning with electro-tactile fingertips for robotic manipulation in nuclear gloveboxes
Working MuJoCo prototype: the robot identified sludge through the bottle wall before lifting it
University of Manchester  ·  UKAEA  ·  RAICo

### Notes:
This proposal is about a robot that does not take a vision-language model at its word. The VLM proposes what an object is and how heavy or fragile it is; the robot checks that by touch before acting. The novel part is an electro-tactile fingertip that senses what liquid is inside a closed container, and how much. I built a working simulation to test the idea, and I will show its results.

<!-- Slide number: 2 -->
A VLM can name the canister, but not what is inside it
![Open-loop agent arrives at the drum with an empty gripper; the bottle is left behind](Open-loop failure frame)
Decides from appearance
![Decides from appearance](Decides from appearance icon)
Mass, fragility and contents are guessed from pixels.
Acts open-loop
![Acts open-loop](Acts open-loop icon)
Grip force is fixed before the object is even touched.
Cannot explain failure
![Cannot explain failure](Cannot explain failure icon)
A retry replays the same plan without asking why it failed.
Simulation: the open-loop agent under-grips a 1.5 kg sludge bottle. It slips out, and the gripper reaches the drum empty.
2

### Notes:
Current VLM-driven systems such as SayCan, RT-2 or OpenVLA get the semantics right. But this bottle looks light, and it is full of sludge. The open-loop agent sets its grip from appearance, the bottle slips out, and it never finds out why.

<!-- Slide number: 3 -->
In a glovebox, a wrong guess means a spill or a breach
![Identical containers](Identical containers icon)
![Liquids must be segregated](Liquids must be segregated icon)
![Operator time is scarce](Operator time is scarce icon)
Identical containers
Liquids must be segregated
Operator time is scarce
Sealed canisters look the same whether they hold air, solvent or sludge. Vision cannot see inside.
Waste routes typically restrict free liquids in solid-waste drums, so the contents decide the destination.
Glovebox work is slow, tiring and dose-limited. Autonomy has to rise without losing safety.
Goal: a robot that verifies its physical understanding before it commits, and hands over when it cannot.
3

### Notes:
The nuclear setting raises the stakes. Containers look identical, contents decide which waste route they go down, and every minute an operator spends in a glovebox costs dose and attention. The robot needs to know what it is holding, and to know when it does not know.

<!-- Slide number: 4 -->
VLM output is a hypothesis; the robot tests it by touch
1
2
3
4
Hypothesise
Probe
Verify
Act
VLM picks the target and predicts mass, fragility and contents, with uncertainty
Electro-tactile read through the wall, then a small exploratory lift (heft)
Compare prediction with measurement; a disagreement is explained, not ignored
Grip from verified mass, slip reflex in transit, camera confirms the bin
conflict, slip or drop
Only verified quantities set grip force, route and destination.
Recover
Hand over
Re-perceive, regrip harder, update friction, retry
Safe limit or retry budget reached: operator decides, with the evidence
4

### Notes:
The loop has four steps. The VLM states hypotheses with uncertainty. The fingertip and a small exploratory lift test them. The verify step is where the novelty sits: a disagreement is flagged and explained. Only then does the robot act. If a check fails it recovers, and if it reaches a safe limit it stops and hands over to the operator with its evidence, which is human-supervised autonomy.

<!-- Slide number: 5 -->
An electro-tactile fingertip reads inside closed containers
Capacitive taxel column
Loss channel
Inductive coil
![Capacitive taxel column](Capacitive taxel column icon)
![Loss channel](Loss channel icon)
![Inductive coil](Inductive coil icon)
Wetted taxels give the fill level; permittivity separates oil, solvent and water.
AC impedance adds conductivity, which separates water from sludge.
Eddy currents reveal steel or lead walls and hidden metal fragments.
![Taxel profiles act as a level gauge, liquids separate by permittivity and loss, fill estimates match ground truth](Electro-tactile figure)
5

### Notes:
Each pad carries a column of capacitive electrodes. Taxels level with liquid show a capacitance shift that grows with permittivity, so the column is a level gauge and the size of the shift identifies the liquid. Measuring the loss as well separates water from conductive sludge. A coil detects metal. One piece of physics matters a lot: a grounded steel wall is a Faraday shield, so the capacitive signal disappears, as the grey dashed line shows. The robot has to know that and switch to weighing. These panels come from a first-order sensor model, so treat them as an upper bound.

<!-- Slide number: 6 -->
I built the loop in MuJoCo to test it before applying
![Gripper approaching containers in the simulated glovebox cell](Simulation frame)
4 container types × 5 contents; mass, friction and crush limit hidden
10% hide a dense fragment no sensor sees directly
Noisy camera poses with glare outliers
Four agents on identical scenes, 1,600 episodes

| Agent | Adds |
| --- | --- |
| Open-loop VLM | Plan from appearance only |
| VLM + retry | Camera check, replay the plan |
| VLM + haptics | Guarded approach, heft, slip reflex, recovery |
| + electro-tactile | Contents sensed before lifting; cross-check |

Task: “Pick up the white plastic sample bottle and sort it: liquids to the blue bin, dry waste to the yellow drum.”
6

### Notes:
To check the idea holds up, I built it. MuJoCo, a gripper with force-controlled fingers and tactile pads, and containers whose contents are random and hidden. The VLM is a deterministic mock so runs are reproducible; a real VLM plugs into the same interface. Every agent sees exactly the same scenes, so differences come from the agent alone.

<!-- Slide number: 7 -->
Touch verification doubles success and ends drops and breaches

### Chart

| Category | Success | Wrong bin | Dropped / lost | Breached | Safe stop |
| --- | --- | --- | --- | --- | --- |
| Open-loop VLM | 45.3 | 26.0 | 18.8 | 10.0 | 0.0 |
| VLM + retry | 46.3 | 26.0 | 13.0 | 14.8 | 0.0 |
| VLM + haptics | 89.0 | 9.8 | 0.0 | 0.0 | 1.3 |
| + electro-tactile | 92.3 | 6.5 | 0.0 | 0.0 | 1.3 |

92%
success with the grounded loop (open-loop VLM: 45%)
0%
containers dropped or breached (open-loop VLM: 29%)
400 episodes per agent
7

### Notes:
Headline: success goes from 45 to 92 percent. The haptic loop removes all drops and breaches; notice the camera retry makes breaches worse, because it replays the same physics. The electro-tactile fingertip then removes most of the wrong-bin errors. All numbers are from simulation with a first-order sensor model.

<!-- Slide number: 8 -->
The fingertip wins through plastic and glass; metal stays open

### Chart

| Category | Open-loop VLM | VLM + retry | VLM + haptics | + electro-tactile |
| --- | --- | --- | --- | --- |
| Plastic bottle | 31.0 | 32.0 | 95.0 | 100.0 |
| Glass jar | 64.0 | 65.0 | 91.0 | 96.0 |
| Steel canister | 41.0 | 42.0 | 92.0 | 93.0 |
| Lead pot | 45.0 | 46.0 | 78.0 | 80.0 |

Plastic and glass
No container in the wrong bin
97% liquid identification
Fill-level error under 1% of height
Steel and lead
The wall shields the capacitive field, so the robot falls back on weight, which cannot separate a little liquid from a heavy shell. All remaining wrong-bin errors are here: RQ3.
8

### Notes:
Broken down by container, the fingertip helps exactly where physics says it should: through plastic and glass. On steel and lead it adds nothing, because the wall blocks the field. That is not a flaw to hide; it defines the next research question: which exploratory action, for example shaking and reading the slosh at the wrist, reveals contents through metal.

<!-- Slide number: 9 -->
Predicting mass first replaces slip-and-regrip with one grasp
![Haptic-only agent: three slips while grip force ratchets up](Haptic traces)
![Grounded agent: grip set correctly at first, no slip](Grounded traces)
Haptics only: three slips as grip ratchets 5 → 8 → 12 → 18 N
With electro-tactile: grip set to 20 N first time, no slip
9

### Notes:
Same bottle, two agents. On the left the haptic agent discovers the weight by slipping three times. On the right the fingertip predicts the mass from the liquid level and type, so the first grip holds. Across all plastic bottles, slips drop from 0.82 to 0.23 per episode. With real liquids, fewer slips means fewer spills.

<!-- Slide number: 10 -->
When sensors disagree, the robot reports it as a finding
22 / 24
Agent log, same sludge bottle
electro-tactile: sludge, fill 0.83, predicted 1.01 kg
electro-tactile: inductive 0.13 on a plastic wall → metal inside
heft: holds at 19.7 N, measured 1.51 kg
VERIFY: weight contradicts prediction (z = 4.7)
       → hidden content; acting on measured weight
sort → liquid bin (capacitive column: sludge)
verify: object observed inside the target bin
hidden dense fragments flagged because the measured weight contradicted the electro-tactile prediction by more than 3σ
No sensor sees the fragment directly. The inconsistency reveals it.
10

### Notes:
This is the verification idea at work. The fingertip says sludge at 83 percent full, about one kilogram. The heft says one and a half. Rather than averaging them, the robot treats the gap as evidence of something it cannot see, here a metal fragment, acts on the measured weight, and says so in plain language. In 22 of 24 such containers it caught the discrepancy.

<!-- Slide number: 11 -->
Four questions, 42 months, glovebox trials at month 30
Y1
Y2
Y3
Y4
RQ1
Sensing
WP1 Foundations
Can a capacitive-inductive fingertip infer contents reliably enough to plan a grasp?
WP2 Fingertip
RQ2
Verification
WP3 Verification
How should VLM hypotheses carry uncertainty and be fused with touch?
WP4 Exploration
RQ3
Exploration
WP5 Recovery, trials
Which action (squeeze, heft, tilt, shake) gives most information per unit risk?
WP6 Thesis
RQ4
Recovery
M30: glovebox trials at RAICo with UKAEA
How to recover from failures and decide when to hand over to an operator?
Papers: sensor + dataset (RA-L/ICRA), verification (CoRL/RSS), glovebox system (T-RO/IJRR)
11

### Notes:
Four questions map onto five work packages. Hardware comes first because everything depends on real sensor data. Glovebox trials at RAICo are at month 30, which leaves eight months to act on what they show before the thesis.

<!-- Slide number: 12 -->
Where this team's work meets a real UKAEA need
Dr Xiaoxiao Cheng

| Risk | Mitigation |
| --- | --- |
| Weak signal through thick or wet walls | Multi-frequency impedance; per-wall calibration; heft fallback |
| Metal containers stay unobservable | Treat as a result: shake and tilt tests (RQ3) |
| VLM priors wrong or overconfident | Priors only choose the test; actions use verified values |
| Sim-to-real gap in contact | Bench calibration in WP2; model-free slip reflex |

![Dr Xiaoxiao Cheng](Dr Xiaoxiao Cheng icon)
Visuo-tactile perception, e-skin, glovebox manipulation, waste handling, human-supervised autonomy
Prof. Hujun Yin
![Prof. Hujun Yin](Prof. Hujun Yin icon)
Machine learning and vision systems for the learned sensor models and the VLM side
Dr Craig West, UKAEA
![Dr Craig West, UKAEA](Dr Craig West, UKAEA icon)
Requirements, RAICo glovebox trials and the route to deployment
All trials use surrogate, non-radioactive materials under RAICo and university risk assessments.
12

### Notes:
Dr Cheng's group works on visuo-tactile perception and e-skin, with stated applications in glovebox manipulation and waste handling, so the fingertip and the recovery loop sit in that programme. Prof. Yin's group brings the learning side. UKAEA anchors the requirements and the trials. The biggest risk is metal containers, and I have framed that as a research question rather than hoping it goes away.

<!-- Slide number: 13 -->
45% → 92%
Touch to trust
task success in simulation
97%
liquid identification through plastic and glass
The VLM proposes. Touch verifies. The robot acts, or hands over.
22 / 24
Thank you. Questions welcome.
hidden fragments caught by cross-checking

### Notes:
To close: the VLM proposes, touch verifies, and the robot acts or hands over. The simulation shows the loop works and shows exactly where it stops working, which is where the PhD starts. The code, the annotated video and the full proposal are available.
