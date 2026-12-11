# Touch to Trust: Checking Vision-Language Claims by Touch for Glovebox Manipulation

**Prathap Selvakumar**

Simulation study supporting a PhD application to *Physically Grounded Vision-Language Reasoning for Robotic Manipulation* (University of Manchester and UKAEA, RAICo). [Research proposal](https://claude.ai/artifact/9vrS9JRQLs2K8XWSCrFyFq) · [Slides](presentation/Touch_to_Trust_PhD_Proposal.pptx) · [Code](code/) · [Data](results/episodes.csv)

| Believes the model | Checks by touch |
| --- | --- |
| ![The robot follows the model and puts a jar of dry powder in the blue liquid-waste bin](results/demo_main/open_loop.gif) | ![The robot reads and weighs the same jar, then puts it in the yellow solid-waste drum](results/demo_main/full.gif) |
| **Wrong bin.** The model said the jar holds liquid. | **Correct bin.** Touch found dry powder. |

*The same simulated scene, sorted by two robots. The jar holds dry powder.*

## Abstract

A vision-language model (VLM) can name a container but cannot see its weight or, usually, its contents. In a nuclear glovebox, acting on a wrong guess can send liquid to the solid-waste drum or crush a container. This study tests a robot that treats each VLM claim as a hypothesis, checks it by touch, and hands over to an operator when doubt remains. Eight robots are compared in MuJoCo on the same 400 waste-sorting scenes, with claims from a real VLM looking at rendered images. Without feedback, the VLM-driven robot ended 42.5% of scenes unsafely. With checking, this fell to 1.8%. The price is autonomy: the checked robot sorted 27.3% of containers itself and handed over 66.0%, mostly steel and lead containers that its fingertip cannot read through. When it did sort the right container, it chose the correct bin 97.3% of the time. The main remaining error is upstream of touch: in 5.0% of scenes it confidently sorted a container the VLM had wrongly selected. All sensing is simulated, so these results support the idea and do not predict hardware performance.

## 1. Introduction

VLM-driven robots map images and instructions to plans or actions [1–3], and fine-tuning improves their estimates of properties such as mass and fragility [4]. Those estimates still come from appearance. Touch can supply what vision cannot: people set grip force from a predicted weight and correct it on slip [5], and interactive perception applies the same idea to robots [6].

Others have connected language models to touch. Matcha lets a language model choose between knocking, touching and weighing [7], Octopi reasons about tactile readings [8], Tactile-VLA and TacVLA add touch to learned control policies [9, 10], and REFLECT explains failures after they happen [11]. Sensing contents through a wall is not new either: vision and touch have been used to classify what a container holds [12], and a capacitive gripper has measured liquid level in opaque cups [13]. This study asks a narrower question, which that work leaves open: **can touch decide when a VLM's claim is safe to act on, and when a person should decide instead?**

- **Q1.** How much does checking claims by touch reduce unsafe outcomes, and what does it cost in autonomy?
- **Q2.** Does sensing contents at the fingertip add anything beyond weighing?
- **Q3.** Where does checking fail?

## 2. Method

### 2.1 Task

*"Pick up the white container and sort it: anything holding liquid goes in the blue liquid-waste bin, dry waste goes in the yellow solid-waste drum."* Each scene holds one target and two other containers. UK waste acceptance criteria exclude free liquid from solid waste [14], so **liquid in the solid drum is the error that matters most**. A scene ends **unsafely** if liquid reaches the solid drum, or a container is dropped, lost or breached.

### 2.2 Claim, probe, check, then act or hand over

1. **Claim.** The VLM picks the target, and states its material and whether it holds liquid. It never sets a force.
2. **Probe.** The robot grips gently, reads the contents through the wall, and lifts the container 3 cm to weigh it.
3. **Check.** All evidence updates one probability distribution over container type, contents, fill and weight. VLM claims are weighted by how often they were right on separate development scenes. If the weight does not fit the sensed contents (*p* < 0.01), the robot probes again, and hands over if it still does not fit.
4. **Act or hand over.** The robot uses the solid drum only if the probability of liquid is at most 0.05, and the liquid bin only if it is at least 0.80. Otherwise the operator decides. The two limits differ because the two errors differ in severity.

### 2.3 Contents-sensing fingertip

Each 4 cm fingertip carries five electrodes and a coil, and is moved up the wall until the fill level is clear. Opposing electrodes form a capacitor whose layers, air gap, wall and contents, act in series:

$$C^* = \frac{\varepsilon_0 A}{2g + 2t/\varepsilon_w + D/\varepsilon_c^*}, \qquad \varepsilon_c^* = \varepsilon_r - \frac{j\sigma}{\omega\varepsilon_0}$$

with gap $g$, wall thickness $t$, container diameter $D$, and readings at 100 kHz, 1 MHz and 10 MHz. A metal wall replaces the contents in this equation, so nothing inside can be read; the coil detects that case. The simulated reading also includes an unknown gap, gain loss, crosstalk, offset, noise and, in 8% of containers, a wet outer wall. The estimator is not told about these.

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
| VLM + fingertip, no checking | yes, as fact | yes | yes | only if it cannot lift |
| **VLM + fingertip, checked** | **yes, as hypothesis** | **yes** | **yes** | **yes** |

Robots without a VLM are told which container to pick.

**VLM.** Qwen3-VL-8B (4-bit) ran locally on one rendered image per scene, with no fine-tuning. Its 500 answers are cached in [vlm_claims.json](results/vlm_claims.json).

**Scenes.** There are 100 each of opaque plastic bottles, clear glass jars, steel canisters and lead pots; 201 of the 400 hold liquid. Dry contents are nothing, wipes or powder. A quarter of the liquid cases are residues filling 1% to 15%. One container in ten hides a metal fragment of 0.02 to 0.6 kg, one in twenty is cracked or corroded, and true weights deviate from the site register. The decision limits were fixed before the test scenes were run.

**Statistics.** Intervals are Wilson 95%. Robots are compared scene by scene with exact McNemar tests.

## 4. Results

### 4.1 Checking makes the robot safer and less autonomous (Q1)

| Robot | Unsafe [95% CI] | Liquid in solid drum | Correct bin | Handed over | Dry in liquid bin | Wrong container |
| --- | --- | --- | --- | --- | --- | --- |
| Always liquid bin | 42.5% [37.8, 47.4] | 0% | 22.0% | 0% | 25.2% | 10.2% |
| VLM, no feedback | 42.5% [37.8, 47.4] | 0% | 22.2% | 0% | 25.0% | 10.2% |
| VLM + retry | 21.8% [18.0, 26.1] | 0% | 34.2% | 0% | 33.8% | 10.2% |
| Touch only | 0.8% [0.3, 2.2] | 0% | 0% | 99.2% | 0% | 0% |
| VLM + touch | 1.0% [0.4, 2.5] | 0% | 3.0% | 93.2% | 2.0% | 0.8% |
| Touch + fingertip | 1.2% [0.5, 2.9] | 0.8% | 33.8% | 64.8% | 0.2% | 0% |
| VLM + fingertip, no checking | 6.5% [4.5, 9.3] | 5.2% | 49.2% | 18.8% | 15.5% | 10.0% |
| **VLM + fingertip, checked** | **1.8%** [0.9, 3.6] | 0.8% | 27.3% | 66.0% | 0% | 5.0% |

*Table 1. Outcomes over 400 scenes per robot.*

![Outcomes by robot](results/figures/fig_outcomes.png)

The cleanest test of checking is the last two rows, which have the same sensors and the same VLM claims. Checking cut unsafe outcomes from 6.5% to 1.8% (19 scenes better, none worse; *p* < 0.0001). It also removed all 62 dry containers sent to the liquid bin and half of the wrong-container errors. In exchange, the robot completed 22 percentage points fewer scenes itself.

The unaided robot looks worse than it might, because its fixed 12 N grip cannot lift a lead pot. Leaving lead pots out, its unsafe rate is 25.3%, against 2.3% with checking.

The unaided VLM decided almost nothing: it said "unknown" so often that following it gave the same result as always choosing the liquid bin. That is also why the robots without touch never put liquid in the solid drum.

### 4.2 The fingertip is what allows the robot to act at all (Q2)

Weight cannot tell a bottle of powder from a bottle of liquid. Forced to choose for every plastic or glass container it weighed, the touch-only robot was right 59% of the time (117 of 199), close to chance; with the fingertip this was 94% (167 of 177). Under the safety rule the touch-only robot therefore hands over nearly everything. Adding the fingertip raised correct sorting from 0% to 33.8% without a detectable rise in unsafe outcomes (*p* = 0.62).

| Container | VLM + touch | Touch + fingertip | VLM + fingertip, checked |
| --- | --- | --- | --- |
| Plastic bottle | 0% | 71% | 54% |
| Glass jar | 12% | 62% | 53% |
| Steel canister | 0% | 2% | 2% |
| Lead pot | 0% | 0% | 0% |

*Table 2. Containers sorted correctly without help.*

![Fingertip readings, fill estimates and contents](results/figures/fig_sensing.png)

*Figure 2. (a) Readings along the wall. (b) Estimated against true fill. (c) What each content was read as.*

The fingertip separated liquid from dry in 91.0% of plastic and glass containers (182 of 200) and estimated fill to within 3.7% of container height on average (*n* = 101). It found 19 of 25 small residues. Oil is hardest, because electrically it resembles dry powder. Performance declined gradually as the simulated fingertip was made worse: correct sorting on plastic and glass fell from 50% to 36% at four times the assumed imperfection (50 scenes per level).

### 4.3 Where checking fails (Q3)

- **The wrong container.** The VLM selected the wrong container in 11.5% of scenes. The checked robot caught or handed over about half of these, and sorted the rest. Touch can confirm what a container holds but not that it is the one the operator meant.
- **The VLM made the robot worse at sorting.** With the fingertip but no VLM, the robot sorted 33.8%; adding the VLM lowered this to 27.3%, mainly through wrong targets. The model called 91 of 100 glass jars and all 100 lead pots something else, usually plastic, and judged the contents of glass jars wrongly more often than rightly (45 against 33). The rendered images are plain, so a better model or real photographs may do better.
- **Metal.** Of 264 hand-overs, 191 were steel or lead.
- **Oil and residues.** Three scenes ended with liquid in the solid drum. Two were oil residues of about 2%; in the third, the VLM had picked the wrong container.
- **Caution has a price.** In at least 148 of the 264 hand-overs, the robot's best guess would have been right.

The weight check found 15 of 16 hidden fragments of 0.2 kg or more and 1 of 9 smaller ones, with 8 false alarms in 170 containers. Small fragments will pass unnoticed.

## 5. Limitations

1. **Simulated sensing.** The estimator does not know the simulated imperfections, but both use the same physical equation. Fringe fields, sloshing, temperature and drift are missing. Only hardware can settle fingertip accuracy.
2. **Simple images.** One small VLM, one prompt and plain renders. The VLM results describe this setup, not VLMs in general.
3. **Simple robot and containers.** The gripper moves in straight lines, all containers have the same shape, and liquid is modelled as fixed mass. A box stands in for the cylinder at the contact, because the simulator's cylinder contact was unstable.
4. **The no-feedback robot is basic.** It uses one fixed 12 N grip, which cannot lift a lead pot.
5. **No nuclear conditions.** Gloves, radiation, contamination and pressurised containers are not simulated.
6. **The decision limits were chosen, not optimised.** A site would set them from its own safety case.

## 6. Reproducing the results

Python 3.9 and MuJoCo 3.2.7 were used on an Apple M2 Max. On macOS, create the environment outside any exFAT drive.

```bash
python3 -m venv ~/.venvs/pgvlr && source ~/.venvs/pgvlr/bin/activate
pip install -r code/requirements.txt
cd code

python run_experiments.py --episodes 100           # 3,200 episodes, about 2 minutes
python run_experiments.py --sweep --episodes 25    # worse fingertips
python analyse_results.py                          # every number above -> results/summary.json
python make_figures.py
python run_demo.py --category glass_jar --seed 1010310 --agents open_loop fingertip_trust full
```

The cached VLM answers are included. To regenerate them (about 45 minutes), run `python run_vlm.py render`, then `python run_vlm.py ask` from a Python 3.12 environment with `mlx-vlm` on Apple silicon.

| Path | Contents |
| --- | --- |
| [code/pgvlr/scene.py](code/pgvlr/scene.py), [env.py](code/pgvlr/env.py) | Containers, simulation, sensor noise and damage |
| [code/pgvlr/sensing.py](code/pgvlr/sensing.py) | Fingertip physics |
| [code/pgvlr/belief.py](code/pgvlr/belief.py) | How evidence is combined |
| [code/pgvlr/vlm.py](code/pgvlr/vlm.py), [run_vlm.py](code/run_vlm.py) | VLM prompt, claims and reliability |
| [code/pgvlr/agents.py](code/pgvlr/agents.py) | The eight robots |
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
