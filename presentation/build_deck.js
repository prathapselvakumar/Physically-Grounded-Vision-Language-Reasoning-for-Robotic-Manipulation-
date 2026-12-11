// Builds Touch_to_Trust_PhD_Proposal.pptx from the simulation results.
// Run:  NODE_PATH=~/.venvs/deckbuild/node_modules node build_deck.js
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");

const ROOT = path.resolve(__dirname, "..");
const RES = path.join(ROOT, "results");
const IMG = {
  frameGround: path.join(RES, "demo_main/grounded_frame075.png"),
  frameApproach: path.join(RES, "demo_main/grounded_frame035.png"),
  frameOpen: path.join(RES, "demo_main/open_loop_frame075.png"),
  electro: path.join(RES, "figures/fig_electro.png"),
  tracesHaptic: path.join(RES, "demo_main/haptic_traces.png"),
  tracesGround: path.join(RES, "demo_main/grounded_traces.png"),
};
const S = JSON.parse(fs.readFileSync(path.join(RES, "summary.json"), "utf8"));
const pct = (x) => Math.round(x * 100);

const THEME = {
  name: "Glovebox",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "14212B", lt1: "FFFFFF", dk2: "0E2A3B", lt2: "EEF2F5",
    accent1: "F2A600", accent2: "257DE0", accent3: "6A4CE2", accent4: "00B894",
    accent5: "EC4647", accent6: "8A949C", hlink: "257DE0", folHlink: "6A4CE2",
  },
};
const HEX = THEME.colors;

async function icon(Comp, color, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color: "#" + color, size: String(size) }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
  pres.title = "Touch to trust: PhD research proposal";
  pres.subject = "Physically grounded vision-language reasoning for robotic manipulation";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;

  // ------------------------------------------------------------ layouts
  pres.defineSlideMaster({
    title: "DARK",
    background: { color: C.text2 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.7, y: 2.2, w: 6.8, h: 1.6, fontSize: 54, bold: true, color: C.background1, fontFace: THEME.headFontFace, valign: "bottom", align: "left", margin: 0 }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "CONTENT",
    background: { color: C.background1 },
    margin: [0.5, 0.6, 0.7, 0.6],
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.13, h: 0.85, fontSize: 28, bold: true, color: C.text2, fontFace: THEME.headFontFace, valign: "middle", align: "left", margin: 0 }, text: "" } },
      { text: { text: "Touch to trust  ·  PhD research proposal", options: { x: 0.6, y: 7.05, w: 6, h: 0.3, fontSize: 10, color: C.accent6, margin: 0 } } },
    ],
    slideNumber: { x: 12.33, y: 7.05, w: 0.4, h: 0.3, fontSize: 10, color: C.accent6, align: "right" },
  });

  const txt = (slide, text, o) => slide.addText(text, Object.assign({ isTextBox: true, margin: 0, fontFace: THEME.bodyFontFace, color: C.text1, fontSize: 16, valign: "top" }, o));
  const card = (slide, x, y, w, h, name, fill) => slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.12, fill: { color: fill || C.background2 }, line: { type: "none" }, objectName: name });
  const iconCircle = async (slide, Comp, x, y, d, name, bg, fg) => {
    slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: bg || C.text2 }, line: { type: "none" }, objectName: name + " circle" });
    slide.addImage({ data: await icon(Comp, fg || HEX.accent1), x: x + d * 0.24, y: y + d * 0.24, w: d * 0.52, h: d * 0.52, objectName: name + " icon", altText: name });
  };

  // ============================================================ 1 Title
  pres.addSection({ title: "Opening" });
  let s = pres.addSlide({ masterName: "DARK", sectionTitle: "Opening" });
  txt(s, "PhD RESEARCH PROPOSAL", { x: 0.7, y: 1.5, w: 6.5, h: 0.4, fontSize: 14, bold: true, color: C.accent1, charSpacing: 2 });
  s.addText("Touch to trust", { placeholder: "title" });
  txt(s, "Physically grounded vision-language reasoning with electro-tactile fingertips for robotic manipulation in nuclear gloveboxes",
    { x: 0.7, y: 4.0, w: 6.2, h: 1.3, fontSize: 20, color: C.background2 });
  txt(s, "University of Manchester  ·  UKAEA  ·  RAICo", { x: 0.7, y: 6.3, w: 6.2, h: 0.4, fontSize: 14, color: C.accent6 });
  s.addImage({ path: IMG.frameGround, x: 7.55, y: 1.45, w: 5.2, h: 3.9, objectName: "Simulation frame", altText: "Simulated glovebox: gripper lifts a sludge-filled bottle and routes it to the liquid-waste bin" });
  txt(s, "Working MuJoCo prototype: the robot identified sludge through the bottle wall before lifting it",
    { x: 7.55, y: 5.45, w: 5.2, h: 0.6, fontSize: 12, italic: true, color: C.accent6 });
  s.addNotes("This proposal is about a robot that does not take a vision-language model at its word. The VLM proposes what an object is and how heavy or fragile it is; the robot checks that by touch before acting. The novel part is an electro-tactile fingertip that senses what liquid is inside a closed container, and how much. I built a working simulation to test the idea, and I will show its results.");

  // ============================================================ 2 Problem
  pres.addSection({ title: "Problem" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Problem" });
  s.addText("A VLM can name the canister, but not what is inside it", { placeholder: "title" });
  const probRows = [
    [fa.FaEye, "Decides from appearance", "Mass, fragility and contents are guessed from pixels."],
    [fa.FaLock, "Acts open-loop", "Grip force is fixed before the object is even touched."],
    [fa.FaRedo, "Cannot explain failure", "A retry replays the same plan without asking why it failed."],
  ];
  for (let i = 0; i < probRows.length; i++) {
    const y = 1.6 + i * 1.55;
    await iconCircle(s, probRows[i][0], 0.6, y, 0.8, probRows[i][1]);
    txt(s, probRows[i][1], { x: 1.65, y: y + 0.02, w: 4.9, h: 0.4, fontSize: 20, bold: true, color: C.text2 });
    txt(s, probRows[i][2], { x: 1.65, y: y + 0.45, w: 4.9, h: 0.7, fontSize: 16 });
  }
  s.addImage({ path: IMG.frameOpen, x: 6.95, y: 1.45, w: 5.78, h: 4.34, objectName: "Open-loop failure frame", altText: "Open-loop agent arrives at the drum with an empty gripper; the bottle is left behind" });
  txt(s, "Simulation: the open-loop agent under-grips a 1.5 kg sludge bottle. It slips out, and the gripper reaches the drum empty.",
    { x: 6.95, y: 5.9, w: 5.78, h: 0.7, fontSize: 12, italic: true, color: C.accent6 });
  s.addNotes("Current VLM-driven systems such as SayCan, RT-2 or OpenVLA get the semantics right. But this bottle looks light, and it is full of sludge. The open-loop agent sets its grip from appearance, the bottle slips out, and it never finds out why.");

  // ============================================================ 3 Why nuclear
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Problem" });
  s.addText("In a glovebox, a wrong guess means a spill or a breach", { placeholder: "title" });
  const why = [
    [fa.FaRadiation, "Identical containers", "Sealed canisters look the same whether they hold air, solvent or sludge. Vision cannot see inside."],
    [fa.FaTint, "Liquids must be segregated", "Waste routes typically restrict free liquids in solid-waste drums, so the contents decide the destination."],
    [fa.FaUserShield, "Operator time is scarce", "Glovebox work is slow, tiring and dose-limited. Autonomy has to rise without losing safety."],
  ];
  for (let i = 0; i < 3; i++) {
    const x = 0.6 + i * 4.11;
    card(s, x, 1.55, 3.83, 3.9, why[i][1] + " card");
    await iconCircle(s, why[i][0], x + 0.35, 1.9, 0.85, why[i][1]);
    txt(s, why[i][1], { x: x + 0.35, y: 3.0, w: 3.2, h: 0.5, fontSize: 20, bold: true, color: C.text2 });
    txt(s, why[i][2], { x: x + 0.35, y: 3.55, w: 3.2, h: 1.7, fontSize: 16 });
  }
  txt(s, "Goal: a robot that verifies its physical understanding before it commits, and hands over when it cannot.",
    { x: 0.6, y: 5.85, w: 12.1, h: 0.6, fontSize: 20, italic: true, color: C.text2, fontFace: THEME.headFontFace });
  s.addNotes("The nuclear setting raises the stakes. Containers look identical, contents decide which waste route they go down, and every minute an operator spends in a glovebox costs dose and attention. The robot needs to know what it is holding, and to know when it does not know.");

  // ============================================================ 4 Approach
  pres.addSection({ title: "Approach" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Approach" });
  s.addText("VLM output is a hypothesis; the robot tests it by touch", { placeholder: "title" });
  const steps = [
    ["1", "Hypothesise", "VLM picks the target and predicts mass, fragility and contents, with uncertainty"],
    ["2", "Probe", "Electro-tactile read through the wall, then a small exploratory lift (heft)"],
    ["3", "Verify", "Compare prediction with measurement; a disagreement is explained, not ignored"],
    ["4", "Act", "Grip from verified mass, slip reflex in transit, camera confirms the bin"],
  ];
  const bw = 2.75, gap = 0.36;
  for (let i = 0; i < 4; i++) {
    const x = 0.6 + i * (bw + gap);
    const main = i === 2;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.6, w: bw, h: 2.55, rectRadius: 0.12, fill: { color: main ? C.text2 : C.background2 }, line: { type: "none" }, objectName: steps[i][1] + " step" });
    s.addShape(pres.shapes.OVAL, { x: x + 0.25, y: 1.85, w: 0.55, h: 0.55, fill: { color: C.accent1 }, line: { type: "none" }, objectName: steps[i][1] + " number" });
    txt(s, steps[i][0], { x: x + 0.25, y: 1.85, w: 0.55, h: 0.55, fontSize: 18, bold: true, align: "center", valign: "middle", color: C.text2 });
    txt(s, steps[i][1], { x: x + 0.95, y: 1.88, w: bw - 1.1, h: 0.5, fontSize: 20, bold: true, valign: "middle", color: main ? C.background1 : C.text2 });
    txt(s, steps[i][2], { x: x + 0.25, y: 2.6, w: bw - 0.45, h: 1.45, fontSize: 15, color: main ? C.background2 : C.text1 });
    if (i < 3) s.addShape(pres.shapes.LINE, { x: x + bw + 0.04, y: 2.87, w: gap - 0.08, h: 0, line: { color: HEX.accent6, width: 1.5, endArrowType: "triangle" }, objectName: "arrow " + i });
  }
  // recover + hand over
  const rx = 0.6 + 2 * (bw + gap);
  s.addShape(pres.shapes.LINE, { x: rx + bw / 2, y: 4.15, w: 0, h: 0.5, line: { color: HEX.accent6, width: 1.5, endArrowType: "triangle" }, objectName: "to recover" });
  txt(s, "conflict, slip or drop", { x: rx + bw / 2 + 0.12, y: 4.22, w: 2.2, h: 0.35, fontSize: 12, color: C.accent6 });
  card(s, rx, 4.7, bw, 1.35, "Recover");
  txt(s, "Recover", { x: rx + 0.25, y: 4.85, w: bw - 0.4, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
  txt(s, "Re-perceive, regrip harder, update friction, retry", { x: rx + 0.25, y: 5.28, w: bw - 0.4, h: 0.7, fontSize: 14 });
  const hx = 0.6 + 3 * (bw + gap);
  s.addShape(pres.shapes.LINE, { x: rx + bw, y: 5.37, w: gap, h: 0, line: { color: HEX.accent6, width: 1.5, endArrowType: "triangle" }, objectName: "to hand over" });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: hx, y: 4.7, w: bw, h: 1.35, rectRadius: 0.12, fill: { color: C.background1 }, line: { color: HEX.accent1, width: 1.5, dashType: "dash" }, objectName: "Hand over" });
  txt(s, "Hand over", { x: hx + 0.25, y: 4.85, w: bw - 0.4, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
  txt(s, "Safe limit or retry budget reached: operator decides, with the evidence", { x: hx + 0.25, y: 5.28, w: bw - 0.4, h: 0.7, fontSize: 14 });
  txt(s, "Only verified quantities set grip force, route and destination.", { x: 0.6, y: 4.85, w: 5.4, h: 1.0, fontSize: 20, italic: true, color: C.text2, fontFace: THEME.headFontFace });
  s.addNotes("The loop has four steps. The VLM states hypotheses with uncertainty. The fingertip and a small exploratory lift test them. The verify step is where the novelty sits: a disagreement is flagged and explained. Only then does the robot act. If a check fails it recovers, and if it reaches a safe limit it stops and hands over to the operator with its evidence, which is human-supervised autonomy.");

  // ============================================================ 5 Fingertip
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Approach" });
  s.addText("An electro-tactile fingertip reads inside closed containers", { placeholder: "title" });
  const tip = [
    [fa.FaLayerGroup, "Capacitive taxel column", "Wetted taxels give the fill level; permittivity separates oil, solvent and water."],
    [fa.FaBolt, "Loss channel", "AC impedance adds conductivity, which separates water from sludge."],
    [fa.FaMagnet, "Inductive coil", "Eddy currents reveal steel or lead walls and hidden metal fragments."],
  ];
  for (let i = 0; i < 3; i++) {
    const x = 0.6 + i * 4.11;
    await iconCircle(s, tip[i][0], x, 1.45, 0.7, tip[i][1]);
    txt(s, tip[i][1], { x: x + 0.85, y: 1.45, w: 3.1, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
    txt(s, tip[i][2], { x: x + 0.85, y: 1.88, w: 3.1, h: 0.9, fontSize: 14 });
  }
  s.addImage({ path: IMG.electro, x: 0.6, y: 2.95, w: 12.13, h: 3.81, objectName: "Electro-tactile figure", altText: "Taxel profiles act as a level gauge, liquids separate by permittivity and loss, fill estimates match ground truth" });
  s.addNotes("Each pad carries a column of capacitive electrodes. Taxels level with liquid show a capacitance shift that grows with permittivity, so the column is a level gauge and the size of the shift identifies the liquid. Measuring the loss as well separates water from conductive sludge. A coil detects metal. One piece of physics matters a lot: a grounded steel wall is a Faraday shield, so the capacitive signal disappears, as the grey dashed line shows. The robot has to know that and switch to weighing. These panels come from a first-order sensor model, so treat them as an upper bound.");

  // ============================================================ 6 Simulation
  pres.addSection({ title: "Evidence" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evidence" });
  s.addText("I built the loop in MuJoCo to test it before applying", { placeholder: "title" });
  s.addImage({ path: IMG.frameApproach, x: 0.6, y: 1.45, w: 5.6, h: 4.2, objectName: "Simulation frame", altText: "Gripper approaching containers in the simulated glovebox cell" });
  txt(s, "Task: “Pick up the white plastic sample bottle and sort it: liquids to the blue bin, dry waste to the yellow drum.”",
    { x: 0.6, y: 5.8, w: 5.6, h: 0.8, fontSize: 12, italic: true, color: C.accent6 });
  txt(s, [
    { text: "4 container types × 5 contents; mass, friction and crush limit hidden", options: { bullet: true, breakLine: true } },
    { text: "10% hide a dense fragment no sensor sees directly", options: { bullet: true, breakLine: true } },
    { text: "Noisy camera poses with glare outliers", options: { bullet: true, breakLine: true } },
    { text: "Four agents on identical scenes, 1,600 episodes", options: { bullet: true } },
  ], { x: 6.6, y: 1.5, w: 6.1, h: 2.2, fontSize: 16, paraSpaceAfter: 6 });
  const rows = [
    [{ text: "Agent", options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk2 } } }, { text: "Adds", options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk2 } } }],
    ["Open-loop VLM", "Plan from appearance only"],
    ["VLM + retry", "Camera check, replay the plan"],
    ["VLM + haptics", "Guarded approach, heft, slip reflex, recovery"],
    [{ text: "+ electro-tactile", options: { bold: true } }, { text: "Contents sensed before lifting; cross-check", options: { bold: true } }],
  ];
  s.addTable(rows, { x: 6.6, y: 3.9, w: 6.13, colW: [2.1, 4.03], fontSize: 14, fontFace: THEME.bodyFontFace, color: HEX.dk1, border: { type: "solid", pt: 0.75, color: "D5DCE2" }, rowH: 0.42, valign: "middle", margin: [0.04, 0.1, 0.04, 0.1] });
  s.addNotes("To check the idea holds up, I built it. MuJoCo, a gripper with force-controlled fingers and tactile pads, and containers whose contents are random and hidden. The VLM is a deterministic mock so runs are reproducible; a real VLM plugs into the same interface. Every agent sees exactly the same scenes, so differences come from the agent alone.");

  // ============================================================ 7 Headline results
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evidence" });
  s.addText("Touch verification doubles success and ends drops and breaches", { placeholder: "title" });
  const stat = (big, label, y, color) => {
    txt(s, big, { x: 0.6, y, w: 3.4, h: 1.0, fontSize: 60, bold: true, color, fontFace: THEME.headFontFace, valign: "bottom" });
    txt(s, label, { x: 0.6, y: y + 1.05, w: 3.4, h: 0.6, fontSize: 14, color: C.text1 });
  };
  stat(`${pct(S.grounded.success)}%`, `success with the grounded loop (open-loop VLM: ${pct(S.open_loop.success)}%)`, 1.5, C.accent2);
  stat("0%", `containers dropped or breached (open-loop VLM: ${pct(S.open_loop.dropped_lost + S.open_loop.damaged)}%)`, 3.4, C.text2);
  txt(s, "400 episodes per agent", { x: 0.6, y: 5.5, w: 3.4, h: 0.4, fontSize: 12, color: C.accent6 });
  const agentsLab = ["Open-loop VLM", "VLM + retry", "VLM + haptics", "+ electro-tactile"];
  const keys = ["open_loop", "retry", "haptic", "grounded"];
  const outs = [["Success", "success", "257DE0"], ["Wrong bin", "wrong_bin", "F2A600"], ["Dropped / lost", "dropped_lost", "EC4647"], ["Breached", "damaged", "6A4CE2"], ["Safe stop", "escalated", "9A9A9A"]];
  s.addChart(pres.charts.BAR, outs.map(([name, k]) => ({ name, labels: agentsLab, values: keys.map((a) => Math.round(S[a][k] * 1000) / 10) })), {
    x: 4.3, y: 1.4, w: 8.43, h: 5.3, barDir: "bar", barGrouping: "stacked", barGapWidthPct: 45,
    chartColors: outs.map((o) => o[2]), catAxisOrientation: "maxMin", valAxisMaxVal: 100, valAxisMinVal: 0,
    showValue: true, dataLabelPosition: "ctr", dataLabelFormatCode: '[>=3]0"%";""', dataLabelColor: "FFFFFF", dataLabelFontSize: 12, dataLabelFontFace: "+mn-lt",
    catAxisLabelColor: HEX.dk1, catAxisLabelFontSize: 14, catAxisLabelFontFace: "+mn-lt", valAxisHidden: true,
    valGridLine: { style: "none" }, catGridLine: { style: "none" },
    showLegend: true, legendPos: "t", legendFontSize: 12, legendFontFace: "+mn-lt", legendColor: HEX.dk1,
    showTitle: false, objectName: "Outcomes by agent",
  });
  s.addNotes("Headline: success goes from 45 to 92 percent. The haptic loop removes all drops and breaches; notice the camera retry makes breaches worse, because it replays the same physics. The electro-tactile fingertip then removes most of the wrong-bin errors. All numbers are from simulation with a first-order sensor model.");

  // ============================================================ 8 By container
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evidence" });
  s.addText("The fingertip wins through plastic and glass; metal stays open", { placeholder: "title" });
  const cats = ["sample_bottle", "glass_jar", "sealed_canister", "shielded_pot"];
  const catLab = ["Plastic bottle", "Glass jar", "Steel canister", "Lead pot"];
  s.addChart(pres.charts.BAR, keys.map((a, i) => ({ name: agentsLab[i], labels: catLab, values: cats.map((c) => Math.round(S[a].by_category[c] * 100)) })), {
    x: 0.6, y: 1.4, w: 7.6, h: 5.3, barDir: "col", barGrouping: "clustered", barGapWidthPct: 60,
    chartColors: ["C9D1D8", "9AA5AE", "8DBBEF", "257DE0"], valAxisMaxVal: 100, valAxisMinVal: 0, valAxisLabelFormatCode: '0"%"',
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0", dataLabelColor: HEX.dk1, dataLabelFontSize: 10, dataLabelFontFace: "+mn-lt",
    catAxisLabelColor: HEX.dk1, catAxisLabelFontSize: 13, catAxisLabelFontFace: "+mn-lt", valAxisLabelColor: "6B7680", valAxisLabelFontSize: 11, valAxisLabelFontFace: "+mn-lt",
    valGridLine: { color: "E3E8EC", size: 0.75 }, catGridLine: { style: "none" },
    showLegend: true, legendPos: "t", legendFontSize: 12, legendFontFace: "+mn-lt", legendColor: HEX.dk1,
    showTitle: false, objectName: "Success by container",
  });
  const et = S.electro_tactile;
  card(s, 8.6, 1.5, 4.13, 2.45, "Plastic and glass card");
  txt(s, "Plastic and glass", { x: 8.9, y: 1.7, w: 3.6, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
  txt(s, [
    { text: "No container in the wrong bin", options: { bullet: true, breakLine: true } },
    { text: `${pct(et.liquid_id_accuracy)}% liquid identification`, options: { bullet: true, breakLine: true } },
    { text: "Fill-level error under 1% of height", options: { bullet: true } },
  ], { x: 8.9, y: 2.2, w: 3.6, h: 1.6, fontSize: 15, paraSpaceAfter: 4 });
  card(s, 8.6, 4.2, 4.13, 2.45, "Metal card");
  txt(s, "Steel and lead", { x: 8.9, y: 4.4, w: 3.6, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
  txt(s, "The wall shields the capacitive field, so the robot falls back on weight, which cannot separate a little liquid from a heavy shell. All remaining wrong-bin errors are here: RQ3.",
    { x: 8.9, y: 4.9, w: 3.6, h: 1.65, fontSize: 15 });
  s.addNotes("Broken down by container, the fingertip helps exactly where physics says it should: through plastic and glass. On steel and lead it adds nothing, because the wall blocks the field. That is not a flaw to hide; it defines the next research question: which exploratory action, for example shaking and reading the slosh at the wrist, reveals contents through metal.");

  // ============================================================ 9 Mechanism
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evidence" });
  s.addText("Predicting mass first replaces slip-and-regrip with one grasp", { placeholder: "title" });
  s.addImage({ path: IMG.tracesHaptic, x: 0.6, y: 1.35, w: 5.78, h: 4.9, objectName: "Haptic traces", altText: "Haptic-only agent: three slips while grip force ratchets up" });
  s.addImage({ path: IMG.tracesGround, x: 6.95, y: 1.35, w: 5.78, h: 4.9, objectName: "Grounded traces", altText: "Grounded agent: grip set correctly at first, no slip" });
  txt(s, "Haptics only: three slips as grip ratchets 5 → 8 → 12 → 18 N", { x: 0.6, y: 6.35, w: 5.78, h: 0.5, fontSize: 14, bold: true, color: C.text2 });
  txt(s, "With electro-tactile: grip set to 20 N first time, no slip", { x: 6.95, y: 6.35, w: 5.78, h: 0.5, fontSize: 14, bold: true, color: C.accent2 });
  s.addNotes(`Same bottle, two agents. On the left the haptic agent discovers the weight by slipping three times. On the right the fingertip predicts the mass from the liquid level and type, so the first grip holds. Across all plastic bottles, slips drop from ${S.slips_per_episode.haptic.sample_bottle.toFixed(2)} to ${S.slips_per_episode.grounded.sample_bottle.toFixed(2)} per episode. With real liquids, fewer slips means fewer spills.`);

  // ============================================================ 10 Verification
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evidence" });
  s.addText("When sensors disagree, the robot reports it as a finding", { placeholder: "title" });
  txt(s, `${et.debris_flagged} / ${et.debris_cases}`, { x: 0.6, y: 1.7, w: 4.2, h: 1.3, fontSize: 72, bold: true, color: C.accent2, fontFace: THEME.headFontFace, valign: "bottom" });
  txt(s, "hidden dense fragments flagged because the measured weight contradicted the electro-tactile prediction by more than 3σ",
    { x: 0.6, y: 3.1, w: 4.2, h: 1.3, fontSize: 16 });
  txt(s, "No sensor sees the fragment directly. The inconsistency reveals it.", { x: 0.6, y: 4.6, w: 4.2, h: 1.0, fontSize: 18, italic: true, color: C.text2, fontFace: THEME.headFontFace });
  card(s, 5.3, 1.6, 7.43, 4.6, "Agent log", HEX.dk2);
  txt(s, "Agent log, same sludge bottle", { x: 5.6, y: 1.8, w: 6.8, h: 0.4, fontSize: 14, bold: true, color: C.accent1 });
  txt(s, [
    { text: "electro-tactile: sludge, fill 0.83, predicted 1.01 kg", options: { breakLine: true } },
    { text: "electro-tactile: inductive 0.13 on a plastic wall → metal inside", options: { breakLine: true } },
    { text: "heft: holds at 19.7 N, measured 1.51 kg", options: { breakLine: true } },
    { text: "VERIFY: weight contradicts prediction (z = 4.7)", options: { breakLine: true, color: HEX.accent1, bold: true } },
    { text: "       → hidden content; acting on measured weight", options: { breakLine: true, color: HEX.accent1 } },
    { text: "sort → liquid bin (capacitive column: sludge)", options: { breakLine: true } },
    { text: "verify: object observed inside the target bin" },
  ], { x: 5.6, y: 2.35, w: 6.9, h: 3.6, fontSize: 14, fontFace: "Courier New", color: C.background1, paraSpaceAfter: 6 });
  s.addNotes("This is the verification idea at work. The fingertip says sludge at 83 percent full, about one kilogram. The heft says one and a half. Rather than averaging them, the robot treats the gap as evidence of something it cannot see, here a metal fragment, acts on the measured weight, and says so in plain language. In 22 of 24 such containers it caught the discrepancy.");

  // ============================================================ 11 RQs and plan
  pres.addSection({ title: "Plan" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Plan" });
  s.addText("Four questions, 42 months, glovebox trials at month 30", { placeholder: "title" });
  const rqs = [
    ["RQ1", "Sensing", "Can a capacitive-inductive fingertip infer contents reliably enough to plan a grasp?"],
    ["RQ2", "Verification", "How should VLM hypotheses carry uncertainty and be fused with touch?"],
    ["RQ3", "Exploration", "Which action (squeeze, heft, tilt, shake) gives most information per unit risk?"],
    ["RQ4", "Recovery", "How to recover from failures and decide when to hand over to an operator?"],
  ];
  for (let i = 0; i < 4; i++) {
    const y = 1.45 + i * 1.3;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y, w: 1.0, h: 1.05, rectRadius: 0.1, fill: { color: C.text2 }, line: { type: "none" }, objectName: rqs[i][0] + " badge" });
    txt(s, rqs[i][0], { x: 0.6, y, w: 1.0, h: 1.05, fontSize: 18, bold: true, align: "center", valign: "middle", color: C.accent1 });
    txt(s, rqs[i][1], { x: 1.8, y: y + 0.02, w: 4.2, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
    txt(s, rqs[i][2], { x: 1.8, y: y + 0.42, w: 4.3, h: 0.7, fontSize: 14 });
  }
  // mini Gantt
  const gx = 7.9, gw = 4.8, gy = 1.75, rowh = 0.58;
  const X = (m) => gx + (m / 42) * gw;
  const wps = [["WP1 Foundations", 0, 6], ["WP2 Fingertip", 3, 18], ["WP3 Verification", 9, 24], ["WP4 Exploration", 18, 32], ["WP5 Recovery, trials", 24, 38], ["WP6 Thesis", 36, 42]];
  for (const m of [0, 12, 24, 36]) {
    s.addShape(pres.shapes.LINE, { x: X(m), y: gy - 0.05, w: 0, h: rowh * 6 + 0.1, line: { color: "D5DCE2", width: 0.75 }, objectName: "grid " + m });
    txt(s, `Y${m / 12 + 1}`, { x: X(m) + 0.05, y: gy - 0.4, w: 0.6, h: 0.3, fontSize: 12, color: C.accent6 });
  }
  wps.forEach(([name, a, b], i) => {
    const y = gy + i * rowh;
    txt(s, name, { x: 6.3, y: y + 0.05, w: 1.55, h: 0.4, fontSize: 12, color: C.text1, valign: "middle", fit: "shrink" });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: X(a), y: y + 0.12, w: X(b) - X(a), h: 0.3, rectRadius: 0.15, fill: { color: i === 4 ? C.accent2 : "9AA5AE" }, line: { type: "none" }, objectName: name + " bar" });
  });
  s.addShape(pres.shapes.DIAMOND, { x: X(30) - 0.14, y: gy + 6 * rowh + 0.1, w: 0.28, h: 0.28, fill: { color: C.accent1 }, line: { type: "none" }, objectName: "Trials milestone" });
  txt(s, "M30: glovebox trials at RAICo with UKAEA", { x: X(30) - 2.8, y: gy + 6 * rowh + 0.45, w: 3.4, h: 0.35, fontSize: 12, bold: true, color: C.text2, align: "right" });
  txt(s, "Papers: sensor + dataset (RA-L/ICRA), verification (CoRL/RSS), glovebox system (T-RO/IJRR)", { x: 6.3, y: 6.05, w: 6.43, h: 0.6, fontSize: 12, color: C.accent6 });
  s.addNotes("Four questions map onto five work packages. Hardware comes first because everything depends on real sensor data. Glovebox trials at RAICo are at month 30, which leaves eight months to act on what they show before the thesis.");

  // ============================================================ 12 Fit and risks
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Plan" });
  s.addText("Where this team's work meets a real UKAEA need", { placeholder: "title" });
  const fit = [
    [fa.FaHandPaper, "Dr Xiaoxiao Cheng", "Visuo-tactile perception, e-skin, glovebox manipulation, waste handling, human-supervised autonomy"],
    [fa.FaBrain, "Prof. Hujun Yin", "Machine learning and vision systems for the learned sensor models and the VLM side"],
    [fa.FaIndustry, "Dr Craig West, UKAEA", "Requirements, RAICo glovebox trials and the route to deployment"],
  ];
  for (let i = 0; i < 3; i++) {
    const y = 1.5 + i * 1.6;
    await iconCircle(s, fit[i][0], 0.6, y, 0.8, fit[i][1]);
    txt(s, fit[i][1], { x: 1.6, y, w: 4.6, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
    txt(s, fit[i][2], { x: 1.6, y: y + 0.42, w: 4.6, h: 0.9, fontSize: 14 });
  }
  const risk = [
    [{ text: "Risk", options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk2 } } }, { text: "Mitigation", options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk2 } } }],
    ["Weak signal through thick or wet walls", "Multi-frequency impedance; per-wall calibration; heft fallback"],
    ["Metal containers stay unobservable", "Treat as a result: shake and tilt tests (RQ3)"],
    ["VLM priors wrong or overconfident", "Priors only choose the test; actions use verified values"],
    ["Sim-to-real gap in contact", "Bench calibration in WP2; model-free slip reflex"],
  ];
  s.addTable(risk, { x: 6.6, y: 1.5, w: 6.13, colW: [2.6, 3.53], fontSize: 13, fontFace: THEME.bodyFontFace, color: HEX.dk1, border: { type: "solid", pt: 0.75, color: "D5DCE2" }, rowH: 0.75, valign: "middle", margin: [0.05, 0.1, 0.05, 0.1] });
  txt(s, "All trials use surrogate, non-radioactive materials under RAICo and university risk assessments.", { x: 6.6, y: 5.6, w: 6.13, h: 0.6, fontSize: 12, italic: true, color: C.accent6 });
  s.addNotes("Dr Cheng's group works on visuo-tactile perception and e-skin, with stated applications in glovebox manipulation and waste handling, so the fingertip and the recovery loop sit in that programme. Prof. Yin's group brings the learning side. UKAEA anchors the requirements and the trials. The biggest risk is metal containers, and I have framed that as a research question rather than hoping it goes away.");

  // ============================================================ 13 Close
  pres.addSection({ title: "Close" });
  s = pres.addSlide({ masterName: "DARK", sectionTitle: "Close" });
  s.addText("Touch to trust", { placeholder: "title" });
  txt(s, "The VLM proposes. Touch verifies. The robot acts, or hands over.", { x: 0.7, y: 4.0, w: 6.4, h: 1.0, fontSize: 24, color: C.background1, fontFace: THEME.headFontFace, italic: true });
  txt(s, "Thank you. Questions welcome.", { x: 0.7, y: 5.4, w: 6.2, h: 0.5, fontSize: 18, bold: true, color: C.accent1 });
  const closing = [
    [`${pct(S.open_loop.success)}% → ${pct(S.grounded.success)}%`, "task success in simulation"],
    [`${pct(et.liquid_id_accuracy)}%`, "liquid identification through plastic and glass"],
    [`${et.debris_flagged} / ${et.debris_cases}`, "hidden fragments caught by cross-checking"],
  ];
  closing.forEach(([big, lab], i) => {
    const y = 1.5 + i * 1.6;
    txt(s, big, { x: 8.0, y, w: 4.8, h: 0.8, fontSize: 40, bold: true, color: C.background1, fontFace: THEME.headFontFace });
    txt(s, lab, { x: 8.0, y: y + 0.8, w: 4.8, h: 0.5, fontSize: 16, color: C.accent6 });
  });
  s.addNotes("To close: the VLM proposes, touch verifies, and the robot acts or hands over. The simulation shows the loop works and shows exactly where it stops working, which is where the PhD starts. The code, the annotated video and the full proposal are available.");

  const out = path.join(__dirname, "Touch_to_Trust_PhD_Proposal.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote", out);
})();
