# Touch to Trust: Verifying Vision-Language Hypotheses by Electro-Tactile Sensing for Glovebox Manipulation

**Prathap Selvakumar**

Simulation study supporting a PhD application to *Physically Grounded Vision-Language Reasoning for Robotic Manipulation* (University of Manchester and UKAEA, RAICo). [Research proposal](https://claude.ai/artifact/9vrS9JRQLs2K8XWSCrFyFq) · [Slides](presentation/Touch_to_Trust_PhD_Proposal.pptx) · [Code](code/) · [Data](results/episodes.csv)

![The simulated glovebox cell: the gripper lifts a plastic bottle that its fingertip has identified as holding sludge](results/demo_main/grounded_frame075.png)

## Abstract

Vision-language models (VLMs) let robots interpret open-ended instructions, but they infer physical properties from appearance and cannot observe what a closed container holds. In nuclear gloveboxes this matters because the contents determine both the grip force and the waste route. This study develops a control loop that treats VLM output as a hypothesis, tests it by touch, and revises the plan when the two disagree. Its main sensing component is a proposed electro-tactile fingertip, which combines a column of capacitive electrodes with an inductive coil to estimate liquid type and fill level through the container wall. Four agents are compared on a waste-sorting task in MuJoCo, with 400 matched episodes per agent. Success rises from 45.2% for open-loop execution to 89.0% with haptic feedback and 92.2% with the fingertip added. Haptic feedback accounts for most of the gain. The fingertip adds 3.25 percentage points (95% CI 1.5 to 5.0), concentrated in plastic and glass containers, where it removes every sorting error. Steel and lead walls shield the capacitive field, and all 26 remaining sorting errors occur there. The sensor and the VLM are both idealised models, so these results support the feasibility of the approach and do not predict hardware performance.

## 1. Introduction

VLM-driven manipulation systems map images and instructions to plans or actions [1–3]. Fine-tuning on physical concepts improves their estimates of properties such as mass and fragility [4], but those estimates still come from appearance. Two identical canisters may hold air or sludge, and no image distinguishes them.

People resolve this by touch. They set grip force from a predicted weight, correct it when the object slips [5], and use characteristic movements, such as lifting, to learn what they cannot see [6]. In robotics, interactive perception develops the same principle [7], and liquids have been characterised by shaking their container and measuring the wrist forces [8]. Capacitive sensing is well established for robot proximity perception [9]. To the author's knowledge, it has not been used at the fingertip to sense container contents within a language-driven manipulation loop.

The study asks three questions:

- **Q1.** How much does checking VLM hypotheses by touch improve task success over open-loop execution?
- **Q2.** What does electro-tactile sensing add beyond force and slip feedback?
- **Q3.** Under what conditions does the approach fail?

## 2. Method

### 2.1 Task

The robot receives an instruction such as *"Pick up the grey sealed steel canister and sort it: anything holding liquid goes in the blue liquid-waste bin, dry waste goes in the yellow solid-waste drum."* Each scene contains one target and two distractors. An episode succeeds if the target reaches the correct bin intact and without handing over to the operator.

### 2.2 Hypothesise, probe, verify, act

1. **Hypothesise.** The VLM identifies the target and proposes its material, mass, friction, safe force limit and contents.
2. **Probe.** The gripper makes a guarded approach, reads the contents through the wall, and lifts the container 3 cm to weigh it.
3. **Verify.** The measured weight is compared with the weight predicted from the sensed contents.
4. **Act.** The robot sets its grip and destination. It tightens its grip on slip, retries after a drop, and hands over to the operator when it reaches the safe force limit or its retry budget.

### 2.3 Electro-tactile fingertip model

Each pad carries eight capacitive taxels covering 10% to 90% of the container height. For taxel $i$, with a fraction $w_i$ of its band below the liquid surface, the capacitance shift $c_i$ and loss $\ell_i$ are

$$c_i = \kappa\, w_i\, \frac{\varepsilon_r - 1}{\varepsilon_r + 2} + \eta_c, \qquad \ell_i = \kappa\, w_i\, \frac{\sigma}{\sigma + \sigma_0} + \eta_\ell$$

where $\varepsilon_r$ and $\sigma$ are the liquid's relative permittivity and conductivity, $\sigma_0 = 0.05$ S/m, and the noise terms have standard deviations 0.025 and 0.02. The coupling $\kappa$ is 1.0 for plastic, 0.85 for glass, 0.02 for steel and 0.01 for lead, which represents electrostatic shielding by metal. The coil separates metal from non-metal walls and responds weakly to metal inside the container.

The liquid is the nearest signature in $(c, \ell)$ space, and the fill level $f$ follows from the highest wetted taxel. Predicted mass is $\hat m = m_\text{shell} + \rho V f$. A container is flagged as holding something unexpected when

$$\frac{|m - \hat m|}{s_{\hat m} + 0.05\ \text{kg}} > 3$$

where $m$ is the measured mass and $s_{\hat m}$ the standard deviation of the prediction. Grip force is $F = 1.43\, m g / 2\mu$, limited to the range from 3 N to the VLM's safe force. Before lifting, the fingertip-equipped agent uses $\hat m + 2 s_{\hat m}$ in place of $m$.

## 3. Experimental setup

**Agents.** Each agent adds one capability to the one before it.

| Agent | Added capability | Basis for choosing the bin |
| --- | --- | --- |
| `open_loop` | Executes the VLM plan without feedback | Appearance |
| `retry` | Camera check, then replay of the same plan | Appearance |
| `haptic` | Guarded approach, weighing, slip response, recovery, hand-over | Weight |
| `grounded` | Electro-tactile fingertip and mass verification | Sensed contents; weight if shielded |

**Randomisation.** The target is a plastic bottle, glass jar, steel canister or lead-shielded pot (100 scenes each). Contents are drawn uniformly from empty, oil, solvent, water and sludge, with fill between 15% and 95% when not empty. Shell mass, friction and crush limit vary by container type. One container in ten hides a dense fragment of 0.3 to 0.6 kg. Camera position error has a standard deviation of 10 mm, rising to 45 mm in 12% of observations.

**Analysis.** All agents face the same scenes and initial VLM guesses. Success rates carry Wilson 95% intervals, and agents are compared on matched episodes with exact McNemar tests and Wald 95% intervals.

## 4. Results

### 4.1 Touch verification and task success (Q1)

| Agent | Success [95% CI] | Wrong bin | Lost | Breached | Safe stop |
| --- | --- | --- | --- | --- | --- |
| `open_loop` | 45.2% [40.4, 50.1] | 26.0% | 18.8% | 10.0% | 0% |
| `retry` | 46.2% [41.4, 51.1] | 26.0% | 13.0% | 14.8% | 0% |
| `haptic` | 89.0% [85.6, 91.7] | 9.8% | 0% | 0% | 1.2% |
| `grounded` | **92.2%** [89.2, 94.5] | 6.5% | 0% | 0% | 1.2% |

*Table 1. Outcomes over 400 episodes per agent. Rows may not sum to 100% because of rounding.*

Haptic feedback raises success by 43.75 points (95% CI 38.2 to 49.3) and eliminates losses and breaches. Replaying the plan after a camera check does not produce a detectable improvement (+1.0 point, *p* = 0.125), and breaches rise from 10.0% to 14.8%. Detecting a failure without diagnosing it repeats the conditions that caused it.

### 4.2 Contribution of electro-tactile sensing (Q2)

| Container | `haptic` | `grounded` | Slips per episode, `haptic` → `grounded` |
| --- | --- | --- | --- |
| Plastic bottle | 95% | 100% | 0.82 → 0.23 |
| Glass jar | 91% | 96% | 0.43 → 0.18 |
| Steel canister | 92% | 93% | 0.17 → 0.17 |
| Lead-shielded pot | 78% | 80% | 0.05 → 0.05 |

*Table 2. Success and slips by container type, 100 episodes per cell.*

The fingertip adds 3.25 points overall (95% CI 1.5 to 5.0; *p* = 0.0002): it gains 13 episodes and loses none. Ten of these are plastic or glass containers (*p* = 0.002), where weight alone had misread nearly empty containers as dry or hidden fragments as liquid. The three gains on metal containers are not distinguishable from chance (*p* = 0.25). Predicting mass before lifting also reduces slips on plastic and glass.

Across the 200 plastic and glass containers, liquid identity is correct in 97.0% (95% CI 93.6 to 98.6). All six errors read water as solvent, which does not change the bin. Mean absolute fill error is 0.8% of container height (*n* = 148). The mass check flags 22 of 24 hidden fragments, with no false alarms among the other 176 containers.

![Electro-tactile sensing: taxel profiles, liquid signatures and fill estimates](results/figures/fig_electro.png)

*Figure 1. (a) The taxel column acts as a level gauge but reads nothing through steel. (b) Permittivity and loss separate the four liquids. (c) Estimated against true fill in closed-loop episodes.*

### 4.3 Failure analysis (Q3)

All 26 sorting errors of the `grounded` agent involve steel or lead containers, where it must decide from weight alone. They are not equally serious. In 21 cases liquid is sent to the solid-waste drum, the more hazardous direction, because a partial fill weighs less than the variation between shells allows the agent to detect. In the other five, a fragment in a dry container is mistaken for liquid.

The agent recognises that metal contents are unobservable, yet it still commits to a bin instead of handing over. Propagating that uncertainty into the hand-over decision is the most direct improvement available. The remaining failures are five safe stops, four of them glass jars that could not be held within the safe force limit.

## 5. Limitations

1. **Shared sensor model.** The estimator uses the same equations and constants that generate the readings. Identification and fill accuracy are therefore best cases. Fringe fields, wall thickness, air gaps, drift and electrode misalignment are not modelled.
2. **Simulated VLM.** A rule-based stand-in supplies the hypotheses. Its accuracy in guessing contents from appearance (50% to 85% by container) was chosen by hand, and largely determines the wrong-bin rate of the two open-loop agents.
3. **Favourable priors.** The VLM always names the material correctly, and its safe force always lies below the true crush limit. The absence of breaches depends partly on this, because the robot does not verify the limit.
4. **Privileged information.** Slip sensing, pad alignment and the placement check derive from simulator state, and the weight threshold uses the true range of shell masses.
5. **Narrow scope.** Containers share one rigid shape, liquids are represented as added mass without sloshing, and results come from one set of seeds. No hardware experiments have been carried out.

The proposed PhD addresses limitations 1 and 5 with a fabricated, calibrated fingertip and glovebox trials, limitation 2 with a VLM that reports its uncertainty, and the metal-container failures with exploratory actions such as shaking and tilting.

## 6. Reproducing the results

Requires Python 3.9 or later. The reported results used Python 3.9 and MuJoCo 3.2.7 [10] on an Apple M2 Max, where the full experiment takes about 75 s. On macOS, create the virtual environment outside any exFAT drive, since the `._*` files written there prevent Python from starting.

```bash
python3 -m venv ~/.venvs/pgvlr
source ~/.venvs/pgvlr/bin/activate
pip install -r code/requirements.txt
cd code

python run_experiments.py --episodes 100   # 1,600 episodes: overwrites results/episodes.csv and summary.json
python analyse_results.py                  # confidence intervals, paired tests and failure counts
python make_figures.py                     # figures, plus slip rates added to summary.json
python run_demo.py --seed 1323 --agents open_loop haptic grounded   # demonstration episode
```

| Path | Contents |
| --- | --- |
| [code/pgvlr/scene.py](code/pgvlr/scene.py) | Scene, container and liquid parameters |
| [code/pgvlr/env.py](code/pgvlr/env.py) | Simulation, sensor noise and damage model |
| [code/pgvlr/sensing.py](code/pgvlr/sensing.py) | Fingertip model and contents estimator (Section 2.3) |
| [code/pgvlr/vlm.py](code/pgvlr/vlm.py) | VLM interface and simulated VLM |
| [code/pgvlr/agents.py](code/pgvlr/agents.py) | The four agents |
| [results/](results/) | Episode data, figures and the demonstration episode |
| [presentation/](presentation/) | Slides and the script that builds them |

To substitute a real VLM, implement `VLMInterface` in [vlm.py](code/pgvlr/vlm.py); `build_prompt` provides a prompt and JSON schema.

## References

1. Ahn, M. et al. (2022). Do As I Can, Not As I Say: Grounding Language in Robotic Affordances. *CoRL*. arXiv:2204.01691.
2. Brohan, A. et al. (2023). RT-2: Vision-Language-Action Models Transfer Web Knowledge to Robotic Control. *CoRL*.
3. Kim, M. J. et al. (2024). OpenVLA: An Open-Source Vision-Language-Action Model. arXiv:2406.09246.
4. Gao, J. et al. (2024). [Physically Grounded Vision-Language Models for Robotic Manipulation](https://arxiv.org/abs/2309.02561). *ICRA*.
5. Johansson, R. S. and Westling, G. (1984). Roles of glabrous skin receptors and sensorimotor memory in automatic control of precision grip when lifting rougher or more slippery objects. *Experimental Brain Research* 56, 550–564.
6. Lederman, S. J. and Klatzky, R. L. (1987). Hand movements: A window into haptic object recognition. *Cognitive Psychology* 19(3), 342–368.
7. Bohg, J. et al. (2017). Interactive Perception: Leveraging Action in Perception and Perception in Action. *IEEE Transactions on Robotics* 33(6).
8. Matl, C., Matthew, R. and Bajcsy, R. (2019). [Haptic Perception of Liquids Enclosed in Containers](https://dl.acm.org/doi/10.1109/IROS40897.2019.8968528). *IROS*.
9. Navarro, S. E. et al. (2022). Proximity Perception in Human-Centered Robotics: A Survey on Sensing Systems and Applications. *IEEE Transactions on Robotics* 38(3).
10. Todorov, E., Erez, T. and Tassa, Y. (2012). MuJoCo: A physics engine for model-based control. *IROS*.
# Physically-Grounded-Vision-Language-Reasoning-for-Robotic-Manipulation-
# Physically-Grounded-Vision-Language-Reasoning-for-Robotic-Manipulation-
