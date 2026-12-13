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
  hero: path.join(RES, "demo_main/full_frame075.png"),
  claim: path.join(RES, "demo_main/full_frame035.png"),
  fragment: path.join(RES, "demo_fragment/full_frame100.png"),
  sensing: path.join(RES, "figures/fig_sensing.png"),
};
const S = JSON.parse(fs.readFileSync(path.join(RES, "summary.json"), "utf8"));
const A = S.agents;
const SL = JSON.parse(fs.readFileSync(path.join(RES, "slosh_summary.json"), "utf8")); // shake test, learned senses
const PH = SL.physics;
const metal = (a) => PH[a].sorted_by_type.sealed_canister + PH[a].sorted_by_type.shielded_pot;
const p1 = (x) => String(Math.round(x * 10000) / 100) + "%"; // 1.25% stays 1.25%, as in the README
const pct = (x) => Math.round(x * 100);
const pv = (x) => (x < 0.001 ? "< 0.001" : x < 0.01 ? x.toFixed(3) : x.toFixed(2));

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

  const head = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk2 } } });
  const table = (slide, rows, o) => slide.addTable(rows, Object.assign({ fontSize: 14, fontFace: THEME.bodyFontFace, color: HEX.dk1, border: { type: "solid", pt: 0.75, color: "D5DCE2" }, valign: "middle", margin: [0.05, 0.1, 0.05, 0.1] }, o));
  const OUTS = [["Correct bin", ["success"], "257DE0"], ["Handed to operator", ["handover"], "C3C9CE"], ["Dry waste in liquid bin", ["misroute"], "F2A600"],
    ["Liquid in solid drum", ["hazard"], "EC4647"], ["Dropped or breached", ["lost", "breached"], "A594F5"], ["Wrong container", ["wrong_target"], "00B894"], ["Not lifted", ["not_lifted"], "9C8A76"]];
  const stacked = (slide, labels, blocks, o) => slide.addChart(pres.charts.BAR, OUTS.map(([name, ks]) => ({ name, labels, values: blocks.map((bl) => Math.round(1000 * ks.reduce((t, k) => t + bl[k].p, 0)) / 10) })), Object.assign({
    barDir: "bar", barGrouping: "stacked", barGapWidthPct: 40, chartColors: OUTS.map((q) => q[2]), catAxisOrientation: "maxMin", valAxisMaxVal: 100, valAxisMinVal: 0,
    showValue: true, dataLabelPosition: "ctr", dataLabelFormatCode: '[>=4]0"%";""', dataLabelColor: HEX.dk1, dataLabelFontSize: 12, dataLabelFontFace: "+mn-lt",
    catAxisLabelColor: HEX.dk1, catAxisLabelFontSize: 13, catAxisLabelFontFace: "+mn-lt", valAxisHidden: true, valGridLine: { style: "none" }, catGridLine: { style: "none" },
    showLegend: true, legendPos: "t", legendFontSize: 11, legendFontFace: "+mn-lt", legendColor: HEX.dk1, showTitle: false }, o));

  // ============================================================ 1 Title
  pres.addSection({ title: "Opening" });
  let s = pres.addSlide({ masterName: "DARK", sectionTitle: "Opening" });
  txt(s, "PhD RESEARCH PROPOSAL", { x: 0.7, y: 1.5, w: 6.5, h: 0.4, fontSize: 14, bold: true, color: C.accent1, charSpacing: 2 });
  s.addText("Touch to trust", { placeholder: "title" });
  txt(s, "Checking a vision-language model’s claims by touch, for robots in nuclear gloveboxes", { x: 0.7, y: 4.0, w: 6.2, h: 1.3, fontSize: 20, color: C.background2 });
  txt(s, "Prathap Selvakumar\nUniversity of Manchester  ·  UKAEA  ·  RAICo", { x: 0.7, y: 6.0, w: 6.2, h: 0.7, fontSize: 14, color: C.accent6 });
  s.addImage({ path: IMG.hero, x: 7.55, y: 1.45, w: 5.2, h: 3.9, objectName: "Simulation frame", altText: "Simulated glovebox: the gripper reads a closed glass jar" });
  txt(s, "Simulation: the robot reads a closed jar through its wall before deciding where it goes", { x: 7.55, y: 5.45, w: 5.2, h: 0.6, fontSize: 12, italic: true, color: C.accent6 });
  s.addNotes("This proposal is about a robot that does not take an AI model at its word. A vision-language model says what an object is. The robot checks that by touch, acts if the check is good enough, and asks a person if it is not. I built a simulation to test the idea and I will show where it works and where it does not.");

  // ============================================================ 2 Problem
  pres.addSection({ title: "Problem" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Problem" });
  s.addText("An AI model can name a container, but it cannot see inside", { placeholder: "title" });
  const probRows = [
    [fa.FaEye, "It judges by appearance", "Weight, strength and contents are guessed from pixels."],
    [fa.FaCommentDots, "It is often wrong", "In my test, a real model called 91 of 100 glass jars plastic or another material."],
    [fa.FaQuestion, "It can ask, but it cannot check", "Robots that ask for help when unsure exist (KnowNo, 2023). They do not test a claim by touch."],
  ];
  for (let i = 0; i < probRows.length; i++) {
    const y = 1.6 + i * 1.55;
    await iconCircle(s, probRows[i][0], 0.6, y, 0.8, probRows[i][1]);
    txt(s, probRows[i][1], { x: 1.65, y: y + 0.02, w: 4.9, h: 0.4, fontSize: 20, bold: true, color: C.text2 });
    txt(s, probRows[i][2], { x: 1.65, y: y + 0.45, w: 4.9, h: 0.8, fontSize: 16 });
  }
  s.addImage({ path: IMG.claim, x: 6.95, y: 1.45, w: 5.78, h: 4.34, objectName: "VLM claim frame", altText: "Gripper at a glass jar of wipes; the caption shows the model claimed a plastic bottle of liquid" });
  txt(s, "The model said “plastic, liquid”. It is a glass jar of dry wipes.", { x: 6.95, y: 5.9, w: 5.78, h: 0.5, fontSize: 14, bold: true, color: C.text2 });
  s.addNotes("Here is a real example. I showed a real open vision-language model an image of this scene. It said plastic, holding liquid. It is glass, holding dry wipes. A robot that trusts that sends dry waste to the liquid bin. The images are simple renders, so a better model on real photographs may do better, but the problem stays: something has to decide when to believe it. KnowNo, by Ren and colleagues in 2023, already lets a language-model robot ask for help when its planner is unsure. What I add is testing the claim physically, with a sensor that can itself be wrong.");

  // ============================================================ 3 Why nuclear
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Problem" });
  s.addText("In a glovebox, a wrong guess can be a safety problem", { placeholder: "title" });
  const why = [
    [fa.FaTint, "Liquid must not go in solid waste", "UK acceptance rules exclude free liquid from solid waste, so contents decide the route."],
    [fa.FaRadiation, "The setting limits sensors", "Gloves, radiation and contamination rule out fragile or exposed electronics."],
    [fa.FaUserShield, "People are the scarce resource", "Glovebox work is slow and dose-limited. The robot should ask only when it needs to."],
  ];
  for (let i = 0; i < 3; i++) {
    const x = 0.6 + i * 4.11;
    card(s, x, 1.55, 3.83, 3.9, why[i][1] + " card");
    await iconCircle(s, why[i][0], x + 0.35, 1.9, 0.85, why[i][1]);
    txt(s, why[i][1], { x: x + 0.35, y: 2.95, w: 3.2, h: 0.75, fontSize: 19, bold: true, color: C.text2 });
    txt(s, why[i][2], { x: x + 0.35, y: 3.8, w: 3.2, h: 1.5, fontSize: 16 });
  }
  txt(s, "Goal: act when the evidence is strong, and hand over when it is not.", { x: 0.6, y: 5.85, w: 12.1, h: 0.6, fontSize: 20, italic: true, color: C.text2, fontFace: THEME.headFontFace });
  s.addNotes("Liquid in the solid drum is the error that matters most, so the robot needs much stronger evidence before choosing that drum. The setting also limits what sensors we can use. Source for the waste rule: LLW Repository waste acceptance criterion L2.7.");

  // ============================================================ 4 Approach
  pres.addSection({ title: "Approach" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Approach" });
  s.addText("The model’s answer is a claim; the robot tests it by touch", { placeholder: "title" });
  const steps = [
    ["1", "Claim", "The model picks the container and says what it is made of and holds"],
    ["2", "Probe", "Grip gently, read through the wall, lift 3 cm to weigh"],
    ["3", "Check", "Combine all evidence into one probability of liquid"],
    ["4", "Act", "Choose a bin only if the evidence is strong enough"],
  ];
  const bw = 2.75, gap = 0.36;
  for (let i = 0; i < 4; i++) {
    const x = 0.6 + i * (bw + gap);
    const main = i === 2;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.6, w: bw, h: 2.3, rectRadius: 0.12, fill: { color: main ? C.text2 : C.background2 }, line: { type: "none" }, objectName: steps[i][1] + " step" });
    s.addShape(pres.shapes.OVAL, { x: x + 0.25, y: 1.85, w: 0.55, h: 0.55, fill: { color: C.accent1 }, line: { type: "none" }, objectName: steps[i][1] + " number" });
    txt(s, steps[i][0], { x: x + 0.25, y: 1.85, w: 0.55, h: 0.55, fontSize: 18, bold: true, align: "center", valign: "middle", color: C.text2 });
    txt(s, steps[i][1], { x: x + 0.95, y: 1.88, w: bw - 1.1, h: 0.5, fontSize: 20, bold: true, valign: "middle", color: main ? C.background1 : C.text2 });
    txt(s, steps[i][2], { x: x + 0.25, y: 2.6, w: bw - 0.45, h: 1.2, fontSize: 15, color: main ? C.background2 : C.text1 });
    if (i < 3) s.addShape(pres.shapes.LINE, { x: x + bw + 0.04, y: 2.75, w: gap - 0.08, h: 0, line: { color: HEX.accent6, width: 1.5, endArrowType: "triangle" }, objectName: "arrow " + i });
  }
  table(s, [[head("Chance that it holds liquid"), head("What the robot does")], ["5% or less", "Yellow solid-waste drum"], ["Between 5% and 80%", { text: "Hands over to the operator", options: { bold: true } }], ["80% or more", "Blue liquid-waste bin"]],
    { x: 0.6, y: 4.35, w: 7.0, colW: [3.2, 3.8], rowH: 0.45, fontSize: 15 });
  txt(s, "The limits differ because liquid in the solid drum is the worse mistake.", { x: 8.1, y: 4.5, w: 4.6, h: 1.4, fontSize: 20, italic: true, color: C.text2, fontFace: THEME.headFontFace });
  s.addNotes("Four steps. The model makes a claim. The robot probes. It combines the claim, the weight and the fingertip reading into one probability, trusting the model only as much as its track record deserves. If the weight does not fit what it sensed, it probes again and then hands over. A real site would set these limits from its own safety case.");

  // ============================================================ 5 Fingertip
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Approach" });
  s.addText("First probe to study: a fingertip that senses contents", { placeholder: "title" });
  const tip = [
    [fa.FaLayerGroup, "Capacitance", "Reads the level, and tells watery liquids from dry contents, through plastic or glass."],
    [fa.FaMagnet, "Coil", "Detects a metal wall, so the robot knows when it cannot read the contents."],
    [fa.FaExclamationTriangle, "Known limits", "Reads nothing through metal. Oil looks like dry powder."],
  ];
  for (let i = 0; i < 3; i++) {
    const x = 0.6 + i * 4.11;
    await iconCircle(s, tip[i][0], x, 1.45, 0.7, tip[i][1]);
    txt(s, tip[i][1], { x: x + 0.85, y: 1.45, w: 3.1, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
    txt(s, tip[i][2], { x: x + 0.85, y: 1.88, w: 3.1, h: 0.9, fontSize: 14 });
  }
  s.addImage({ path: IMG.sensing, x: 0.6, y: 3.0, w: 11.9, h: 3.79, objectName: "Sensing figure", altText: "Capacitance along the wall; estimated against true fill; which contents were read as which" });
  s.addNotes("Capacitive level sensing with a gripper already exists, for example Wang and colleagues in 2023. Here it is used to check an AI model's claim and decide whether to act. The sensor is one probe among several, so if it does not work in hardware the project continues with others. Everything on this slide is simulated.");

  // ============================================================ 6 Simulation
  pres.addSection({ title: "Evidence" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evidence" });
  s.addText("I tested the idea in simulation, with a real vision-language model", { placeholder: "title" });
  s.addImage({ path: IMG.fragment, x: 0.6, y: 1.45, w: 5.6, h: 4.2, objectName: "Simulation frame", altText: "Simulated cell after the robot put a bottle back and handed over" });
  txt(s, "This bottle weighs twice what its contents explain. The robot probes again, then hands over: a metal fragment is hidden inside.", { x: 0.6, y: 5.8, w: 5.6, h: 0.8, fontSize: 13, italic: true, color: C.text1 });
  txt(s, [
    { text: "400 scenes: plastic, glass, steel and lead containers", options: { bullet: true, breakLine: true } },
    { text: "Hard cases: powder, 1% puddles, cracked jars, hidden metal", options: { bullet: true, breakLine: true } },
    { text: "Qwen3-VL looks at a rendered image of each scene", options: { bullet: true, breakLine: true } },
    { text: "Best case: robot and simulator share one sensor equation", options: { bullet: true } },
  ], { x: 6.6, y: 1.5, w: 6.1, h: 2.1, fontSize: 16, paraSpaceAfter: 6 });
  table(s, [[head("Robots compared (same scenes)"), head("What it adds")],
    ["VLM, no feedback", "Does what the model says"], ["Checks, must act", "Senses; drum if under 50% liquid"], ["Checks, must act, strict", "Senses; drum only under 5%"],
    ["Believes, may hand over", "Believes, but may ask for help"], [{ text: "Checks, may hand over", options: { bold: true } }, { text: "Checks, and may ask for help", options: { bold: true } }]],
    { x: 6.6, y: 3.75, w: 6.13, colW: [3.0, 3.13], rowH: 0.42 });
  s.addNotes("The first version of this simulation was too easy, so I rebuilt it: a real model instead of a scripted one, sensor errors, dry powders that weigh as much as liquids, small puddles and weak containers. The last four robots share the same sensors. Each pair differs in one thing only: how sure it must be before using the solid drum, whether it may hand over, and whether it believes or checks the model. Thirteen robots ran in total; these five tell the story. The robot uses design values for its sensor, but shares the simulator's equation, so this is a best case.");

  // ============================================================ 7 Headline results
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evidence" });
  s.addText("A strict drum limit made it safe; checking beat believing", { placeholder: "title" });
  const stat = (big, label, y, color) => {
    txt(s, big, { x: 0.6, y, w: 3.6, h: 0.9, fontSize: 48, bold: true, color, fontFace: THEME.headFontFace, valign: "bottom" });
    txt(s, label, { x: 0.6, y: y + 0.95, w: 3.4, h: 0.85, fontSize: 14, color: C.text1 });
  };
  stat(p1(A.check_strict.unsafe.p), `unsafe with a strict drum limit; ${p1(A.check_act.unsafe.p)} without it`, 1.3, C.accent2);
  stat(p1(A.full.unsafe.p), `unsafe when it checks the model; ${p1(A.believe.unsafe.p)} when it believes it`, 3.05, C.text2);
  stat(p1(A.full.handover.p), "handed to the operator: the cost, mostly steel and lead", 4.8, C.text2);
  const order = [["open_loop", "VLM, no feedback"], ["check_act", "Checks, must act"], ["check_strict", "Checks, must act, strict"], ["believe", "Believes, may hand over"], ["full", "Checks, may hand over"]];
  stacked(s, order.map((o) => o[1]), order.map((o) => A[o[0]]), { x: 4.4, y: 1.3, w: 8.4, h: 5.2, objectName: "Outcomes by robot", altText: "Stacked bars of outcomes for five robots" });
  txt(s, `400 simulated scenes per robot. Unsafe = liquid in the solid drum, dropped, lost or breached. Checking vs believing: p = ${pv(S.paired["believe->full"].unsafe.p)}. Strict limit vs hand-over: p = ${pv(S.paired["check_strict->full"].unsafe.p)}.`, { x: 4.4, y: 6.55, w: 8.3, h: 0.35, fontSize: 12, color: "5B6670" });
  s.addNotes(`The lower four bars have the same sensors and the same model answers. A robot that must act becomes safe once it uses the solid drum only when it is 95 percent sure there is no liquid: ${p1(A.check_act.unsafe.p)} falls to ${p1(A.check_strict.unsafe.p)}. The price is dry waste in the liquid bin, ${p1(A.check_strict.misroute.p)} of scenes. Handing over removes that, and adds little further safety, ${p1(A.full.unsafe.p)}, which is not a clear difference. Checking the model is safer than believing it, ${p1(A.full.unsafe.p)} against ${p1(A.believe.unsafe.p)}, but the believing robot sorts more, ${p1(A.believe.success.p)} against ${p1(A.full.success.p)}, because it puts more risky containers in the drum. Of the ${A.full.acted_success.n} containers it did not hand over, ${A.full.acted_success.k} were right. Part of the no-feedback robot's poor score is that its fixed grip cannot lift lead pots.`);

  // ============================================================ 8 By container
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evidence" });
  s.addText("It works best on plastic and glass; metal needs another probe", { placeholder: "title" });
  const cats = ["sample_bottle", "glass_jar", "sealed_canister", "shielded_pot"];
  stacked(s, ["Plastic bottle", "Glass jar", "Steel canister", "Lead pot"], cats.map((c) => S.by_category.full[c]), { x: 0.6, y: 1.3, w: 7.7, h: 5.2, objectName: "Outcomes by container, checked robot", altText: "Outcomes of the checked robot by container type" });
  txt(s, "Checks the model, may hand over. 100 simulated scenes per container type.", { x: 0.6, y: 6.55, w: 7.7, h: 0.35, fontSize: 12, color: "5B6670" });
  const cardText = (y, h, t, lines) => {
    card(s, 8.6, y, 4.13, h, t + " card");
    txt(s, t, { x: 8.9, y: y + 0.18, w: 3.6, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
    txt(s, lines, { x: 8.9, y: y + 0.65, w: 3.6, h: h - 0.75, fontSize: 15 });
  };
  const FC = S.forced_choice;
  cardText(1.5, 2.45, "Why the fingertip matters", `Powder can weigh as much as liquid. By weight alone, the best guess was right ${pct(FC.touch.plastic_glass.p)}% of the time; with the fingertip, ${pct(FC.fingertip.plastic_glass.p)}%.`);
  cardText(4.2, 2.3, "Why metal is hard", `A metal wall blocks the electric field, so the robot hands over. A shake test lets it sort ${metal("full_slosh")} of 200 metal containers (slide 14).`);
  s.addNotes("On plastic and glass the checked robot sorts about four in ten by itself. On steel and lead it hands over everything it does not damage, which is the right behaviour: it knows it cannot tell. The percentages on the right are for plastic and glass, if the robot were forced to choose. Ultrasonic level measurement through metal walls has been shown by others, so it is the first alternative to test.");

  // ============================================================ 9 Failures
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evidence" });
  s.addText("What still goes wrong, and what the PhD would do about it", { placeholder: "title" });
  table(s, [[head("What went wrong"), head("How often"), head("Next step")],
    ["The model picked the wrong container", `${S.wrong_pick.n} of 400 scenes; touch noticed ${S.wrong_pick.caught}`, "Catch the rest: a second view, or ask the operator"],
    ["Adding the model lowered the share sorted correctly", `${p1(A.fingertip.success.p)} without it, ${p1(A.full.success.p)} with it`, "Better models; measure how reliable each kind of claim is"],
    ["The robot could not read through metal", `${S.handover_full.metal_unsure} of ${S.handover_full.n} hand-overs`, `A shake test: ${metal("full_slosh")} of 200 sorted in simulation; then ultrasound`],
    ["Oil looked like dry waste", "All 8 liquid-in-drum scenes of the touch-checking robots", "Calibrate the sensor; find a probe that can see oil"],
    ["Light metal fragments were missed", `${S.verify["fragment_under_0.2kg"].flagged.k} of ${S.verify["fragment_under_0.2kg"].flagged.n} found (${S.verify["fragment_0.2kg_up"].flagged.k} of ${S.verify["fragment_0.2kg_up"].flagged.n} when 0.2 kg or more)`, "Better weighing; X-ray downstream"]],
    { x: 0.6, y: 1.45, w: 12.13, colW: [4.6, 3.13, 4.4], rowH: [0.45, 0.85, 0.85, 0.85, 0.85, 0.85], fontSize: 16 });
  s.addNotes("These are the failures I found, and they shape the research questions. Touch noticed most wrong picks, because the container felt different from the kind that was asked for. It could not tell two identical bottles apart.");

  // ============================================================ 10 Example
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evidence" });
  s.addText("One example: touch overrules the model", { placeholder: "title" });
  s.addImage({ path: IMG.hero, x: 0.6, y: 1.5, w: 5.4, h: 4.05, objectName: "Example frame", altText: "The gripper reads a glass jar of wipes" });
  txt(s, "A glass jar of dry wipes. Believing the model sends it to the liquid bin; checking sends it to the right one.", { x: 0.6, y: 5.75, w: 5.4, h: 0.8, fontSize: 14 });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 6.4, y: 1.5, w: 6.33, h: 4.9, rectRadius: 0.12, fill: { color: C.text2 }, line: { type: "none" }, objectName: "Evidence panel" });
  const ev = [["The model says", "Plastic, holds liquid"], ["The fingertip reads", "Wipes, about 63% full; 1% chance of liquid"], ["The scale reads", "0.33 kg: a glass jar, not a plastic bottle"], ["The robot decides", "1% chance of liquid: solid-waste drum"]];
  ev.forEach(([k, v], i) => {
    const y = 1.8 + i * 1.12;
    txt(s, k, { x: 6.8, y, w: 5.6, h: 0.35, fontSize: 14, color: C.accent1, bold: true });
    txt(s, v, { x: 6.8, y: y + 0.38, w: 5.6, h: 0.5, fontSize: 18, color: C.background1 });
  });
  s.addNotes("This is the same scene as slide 2. The fingertip reads dry wipes and finds about a 1 percent chance of liquid. The weight fits a glass jar rather than a plastic bottle, so the model's claim is rejected. The jar really holds wipes and is 58 percent full. This is one example, chosen because the robot succeeds; most scenes end in a hand-over.");

  // ============================================================ 10b Side-by-side GIFs
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evidence" });
  s.addText("Same jar, two robots: believing the model or checking it", { placeholder: "title" });
  const gifs = [["open_loop", "Believes the model", "Dry waste goes in the liquid bin: wrong", HEX.accent5, "Animation: the robot follows the model and puts a jar of dry wipes in the blue liquid bin"],
    ["full", "Checks by touch", "Dry waste goes in the solid-waste drum: correct", HEX.accent4, "Animation: the robot reads and weighs the jar, then puts it in the yellow solid-waste drum"]];
  gifs.forEach(([file, head1, sub, col, alt], i) => {
    const x = 0.6 + i * 6.23;
    s.addImage({ path: path.join(RES, `demo_main/${file}.gif`), x, y: 1.35, w: 5.9, h: 4.425, objectName: head1 + " animation", altText: alt });
    s.addShape(pres.shapes.OVAL, { x, y: 6.0, w: 0.28, h: 0.28, fill: { color: col }, line: { type: "none" }, objectName: head1 + " marker" });
    txt(s, head1, { x: x + 0.42, y: 5.93, w: 5.4, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
    txt(s, sub, { x: x + 0.42, y: 6.36, w: 5.4, h: 0.4, fontSize: 15 });
  });
  s.addNotes("Both animations show the same scene and play in slide show mode. On the left, the robot believes the model, which said the jar is plastic and holds liquid, so it goes in the liquid bin. On the right, the robot reads and weighs the jar first and puts it in the right place. Checking takes longer: about 23 seconds in the simulation. Let the right-hand animation finish.");

  // ============================================================ 10c Learning the rule (VCBM)
  const K = JSON.parse(fs.readFileSync(path.join(RES, "scenario_known/summary.json"), "utf8"));
  const V = Object.values(K.vcbm["5000000"]), R = K.rule, nV = V.length;
  const span = (k, unit = "") => { const a = Math.min(...V.map((v) => v[k])), b = Math.max(...V.map((v) => v[k])); return (a === b ? `${a}` : `${a}–${b}`) + unit; };
  const sc = (x) => x.toFixed(3).replace("-", "−");
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evidence" });
  s.addText("The robot can also learn these decisions itself", { placeholder: "title" });
  const learn = [
    [fa.FaFlagCheckered, "Scored only at the end", "Each practice run gets one score, after the container is placed or handed over."],
    [fa.FaBookmark, "Credit goes to the steps that matter", "VCBM works out which choices changed the result and ignores the rest."],
    [fa.FaLock, "Safety stays fixed", "No drum above 5% chance of liquid; a weight that does not fit means hand over."],
  ];
  for (let i = 0; i < learn.length; i++) {
    const y = 1.5 + i * 1.5;
    await iconCircle(s, learn[i][0], 0.6, y, 0.8, learn[i][1]);
    txt(s, learn[i][1], { x: 1.65, y: y + 0.02, w: 4.4, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
    txt(s, learn[i][2], { x: 1.65, y: y + 0.45, w: 4.4, h: 0.8, fontSize: 15 });
  }
  const b = (t) => ({ text: t, options: { bold: true } });
  table(s, [[head("400 unseen scenes"), head("Rule written by hand"), head(`Learned with VCBM (${nV} seeds)`)],
    ["Sorted correctly", `${R.sorted}`, span("sorted")],
    ["Unsafe endings", `${R.unsafe}`, span("unsafe") + " (same scenes)"],
    ["Hidden fragments handed over", `${R.fragments_handed_over} of ${R.fragments}`, b(`${span("fragments_handed_over")} of ${R.fragments}`)],
    ["Dry waste in liquid bin", `${R.dry_in_liquid_bin}`, b(span("dry_in_liquid_bin"))],
    ["Wrong container moved", b(`${R.wrong_container}`), span("wrong_container")],
    ["Time per scene", `${R.time} s`, b(span("time", " s"))],
    ["Who wrote the rules", "An expert", b("Learned from the score")]],
    { x: 6.4, y: 1.5, w: 6.33, colW: [2.55, 1.6, 2.18], rowH: 0.47, fontSize: 14 });
  txt(s, "Same safety and sorting as the hand-written rule, about 8% faster, and nobody wrote its rules.", { x: 6.4, y: 5.7, w: 6.33, h: 0.7, fontSize: 18, italic: true, color: C.text2, fontFace: THEME.headFontFace });
  txt(s, "The same 400 test scenes as the earlier slides. 5 million practice runs per seed. Known substances only.", { x: 0.6, y: 6.55, w: 12.1, h: 0.35, fontSize: 12, color: "5B6670" });
  s.addNotes(`So far I wrote the robot's decisions by hand. Here the robot learns them, using Visual Causal-chain Bookmarking, a credit-assignment method from my Master's research. It practises on simulated containers and gets one score at the end of each run. VCBM works out which of its choices actually changed that score, and ignores steps that did not. The two safety checks are fixed and are not learned. On 400 unseen scenes, all ${nV} learned robots match the hand-written rule: the same 5 unsafe scenes, ${span("sorted")} sorted against ${R.sorted}, every hidden fragment handed over, and about 1.4 seconds faster per scene because they skip tests that would not change the decision. It does not sort more than the rule; the gain is speed and not needing an expert to write the rule. Every container held one of the seven substances it trained on; an unknown substance is untested.`);

  // ============================================================ 10d Learning converges
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evidence" });
  s.addText("Ten seeds settle on the same behaviour", { placeholder: "title" });
  s.addImage({ path: path.join(RES, "figures/fig_learning_long.png"), x: 0.6, y: 1.3, w: 12.13, h: 4.69, objectName: "Learning curves", altText: "Left: score while learning, VCBM reaches the written rule while uniform credit stays far below. Right: containers sorted in the physics simulation rise from 0 to 84 at the start to 83 or 84 for every seed" });
  txt(s, [
    { text: `VCBM: ${sc(K.task_score.vcbm[0])} to ${sc(K.task_score.vcbm[1])} after training (rule ${sc(K.task_score.rule)}). `, options: { bold: true, color: HEX.accent2 } },
    { text: `Spreading credit evenly over every step: ${sc(K.task_score.uniform[1])} to ${sc(K.task_score.uniform[0])}, never near the rule.`, options: {} },
  ], { x: 0.6, y: 6.08, w: 12.1, h: 0.4, fontSize: 15 });
  txt(s, `Right: the first 5 seeds. A second run of 5 new seeds also ended at ${span("sorted")} sorted, ${span("unsafe")} unsafe. Not yet tested: substances it never trained on, and real hardware.`, { x: 0.6, y: 6.5, w: 12.1, h: 0.35, fontSize: 13, italic: true, color: "5B6670" });
  s.addNotes("Left: the score during training. Blue is VCBM, one line per seed; orange is the simpler approach that gives every step equal credit. VCBM reaches the written rule within a few hundred thousand runs; the simpler approach never does. Right: each learned policy tested in the full physics simulation. Early on, some seeds hand almost everything over. By five million runs, all ten seeds, from two separate runs, sort 83 or 84 containers with the same safety. A few near-tied choices still swap, but the behaviour has settled. The claim covers the seven known substances only; how it treats an unknown substance is a first thing to test in the PhD.");

  // ============================================================ 10e Shake test and learned senses
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evidence" });
  s.addText("A shake test reads through metal, and VCBM can learn the senses", { placeholder: "title" });
  s.addImage({ path: path.join(RES, "figures/fig_slosh.png"), x: 0.6, y: 1.25, w: 12.13, h: 12.13 * 4.0 / 12.5, objectName: "Shake test by container", altText: "Outcomes by container type for the robot without the shake, the rule with the shake, VCBM with the shake, and VCBM learning the senses with 4 and 8 bands" });
  const ss = [
    [`${PH.full.sorted} → ${PH.full_slosh.sorted}`, `sorted of 400 with the shake; metal ${metal("full")} → ${metal("full_slosh")} of 200`],
    [`${PH.vcbm_slosh.sorted}`, "sorted when VCBM learns when to shake"],
    [`${PH.vcbm_raw8.sorted}`, `sorted when VCBM learns the senses from raw readings; ${PH.vcbm_raw8.liquid_in_drum} liquid in the drum`],
  ];
  ss.forEach(([big, lab], i) => {
    const x = 0.6 + i * 4.1;
    txt(s, big, { x, y: 5.2, w: 3.9, h: 0.65, fontSize: 32, bold: true, color: i === 0 ? C.accent2 : C.text2, fontFace: THEME.headFontFace });
    txt(s, lab, { x, y: 5.85, w: 3.8, h: 0.65, fontSize: 14 });
  });
  const P = SL.paired;
  txt(s, `Same 400 scenes. Unsafe: ${PH.full.unsafe} without the shake, ${PH.full_slosh.unsafe} with it (p = ${pv(P["full->full_slosh"].unsafe.p)}). The safety checks still use the physics model.`, { x: 0.6, y: 6.55, w: 12.1, h: 0.35, fontSize: 12, color: "5B6670" });
  s.addNotes(`The fingertip cannot read through metal, so I added a second probe: lift the container, shake it sideways, hold still, and read the sway at the wrist. Liquid keeps swinging; dry contents settle. With one extra shake when unsure, the rule robot sorts ${PH.full_slosh.sorted} of 400 instead of ${PH.full.sorted}, including ${metal("full_slosh")} of 200 metal containers instead of ${metal("full")}. Unsafe scenes went from ${PH.full.unsafe} to ${PH.full_slosh.unsafe}, which is not a clear difference, and each scene takes about 2.5 seconds longer. VCBM learned when to shake and sorts ${PH.vcbm_slosh.sorted}. Then I went one step further: VCBM sees only the raw readings, cut into bands, and has to learn from the end score what they mean. It sorts ${PH.vcbm_raw8.sorted}, with no liquid in the drum. That is about one container in ten behind reading the physics model, but nobody told it what the readings mean. That matters when sensors drift or meet contents the model does not know, which is a PhD question. The safety checks still use the physics model, so they are not independent yet. All of this is simulated, with a textbook sloshing model.`);

  // ============================================================ 11 RQs and plan
  pres.addSection({ title: "Plan" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Plan" });
  s.addText("Three questions, with a go or no-go decision at month 12", { placeholder: "title" });
  const rqs = [
    ["RQ1", "Trust", "When is a model’s claim safe to act on, given the evidence from touch?"],
    ["RQ2", "Probe", "Which test is worth making next, given its time and risk?"],
    ["RQ3", "Hand-over", "When should a person decide, and what should the robot show them?"],
  ];
  for (let i = 0; i < 3; i++) {
    const y = 1.5 + i * 1.35;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y, w: 1.0, h: 1.05, rectRadius: 0.1, fill: { color: C.text2 }, line: { type: "none" }, objectName: rqs[i][0] + " badge" });
    txt(s, rqs[i][0], { x: 0.6, y, w: 1.0, h: 1.05, fontSize: 18, bold: true, align: "center", valign: "middle", color: C.accent1 });
    txt(s, rqs[i][1], { x: 1.8, y: y + 0.02, w: 4.2, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
    txt(s, rqs[i][2], { x: 1.8, y: y + 0.42, w: 4.2, h: 0.7, fontSize: 15 });
  }
  const gx = 8.0, gw = 4.7, gy = 1.75, rowh = 0.62;
  const X = (m) => gx + (m / 42) * gw;
  const wps = [["Foundations", 0, 6], ["Probe bench test", 3, 12], ["Trust (RQ1)", 6, 24], ["Probe choice (RQ2)", 15, 30], ["Hand-over, trials (RQ3)", 24, 38], ["Thesis", 34, 42]];
  for (const m of [0, 12, 24, 36]) {
    s.addShape(pres.shapes.LINE, { x: X(m), y: gy - 0.05, w: 0, h: rowh * 6 + 0.1, line: { color: "D5DCE2", width: 0.75 }, objectName: "grid " + m });
    txt(s, `Y${m / 12 + 1}`, { x: X(m) + 0.05, y: gy - 0.4, w: 0.6, h: 0.3, fontSize: 12, color: "5B6670" });
  }
  wps.forEach(([name, a, b], i) => {
    const y = gy + i * rowh;
    txt(s, name, { x: 6.3, y: y + 0.05, w: 1.65, h: 0.45, fontSize: 12, color: C.text1, valign: "middle" });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: X(a), y: y + 0.13, w: X(b) - X(a), h: 0.3, rectRadius: 0.15, fill: { color: i === 1 ? C.accent2 : "9AA5AE" }, line: { type: "none" }, objectName: name + " bar" });
  });
  s.addShape(pres.shapes.DIAMOND, { x: X(12) - 0.14, y: gy + 6 * rowh + 0.08, w: 0.28, h: 0.28, fill: { color: C.accent1 }, line: { type: "none" }, objectName: "Gate milestone" });
  s.addShape(pres.shapes.DIAMOND, { x: X(30) - 0.14, y: gy + 6 * rowh + 0.08, w: 0.28, h: 0.28, fill: { color: C.accent1 }, line: { type: "none" }, objectName: "Trials milestone" });
  txt(s, "M12: go or no-go", { x: X(12) - 0.9, y: gy + 6 * rowh + 0.42, w: 1.8, h: 0.3, fontSize: 12, bold: true, color: C.text2, align: "center" });
  txt(s, "M30: RAICo trials", { x: X(30) - 0.9, y: gy + 6 * rowh + 0.42, w: 1.8, h: 0.3, fontSize: 12, bold: true, color: C.text2, align: "center" });
  card(s, 0.6, 5.75, 5.4, 1.1, "Gate card");
  txt(s, "Gate: 90% liquid or dry accuracy through plastic and glass, gloves on. If not, switch to weighing and ultrasound.", { x: 0.85, y: 5.88, w: 4.95, h: 0.9, fontSize: 14 });
  s.addNotes("The main thread is trust: deciding when to believe the model. The probe is a tool, so it gets a fixed test at month 12. If the fingertip does not reach 90 percent on the bench with glovebox gloves fitted, I use other probes and the rest of the plan still stands. Trials at RAICo start at month 30 with surrogate materials.");

  // ============================================================ 12 Nuclear constraints
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Plan" });
  s.addText("What a real glovebox adds, and how the plan deals with it", { placeholder: "title" });
  table(s, [[head("Condition"), head("Why it matters"), head("Plan")],
    ["Glove over the gripper", "Adds an air gap and a layer the sensor must read through", "Test with gloves from the first bench trial; part of the gate"],
    ["Radiation and contamination", "Damages electronics; surfaces must wipe clean", "Passive electrodes in the glove, electronics outside; agree dose limits with UKAEA"],
    ["Pressurised or fragile cans", "Squeezing or shaking could release contents", "Force limits set by the site, not by the model; no shaking of unknown cans"],
    ["Fissile material", "Moving or gathering liquids can be a criticality risk", "Out of scope: site rules decide, and the robot stops"],
    ["Other ways to look inside", "X-ray and weighing stations already exist", "Compare on cost and time; use touch where they are not at hand"]],
    { x: 0.6, y: 1.45, w: 12.13, colW: [3.0, 4.5, 4.63], rowH: [0.45, 0.85, 0.85, 0.85, 0.85, 0.85], fontSize: 15 });
  s.addNotes("The simulation has none of these conditions, so they are all on the plan. Gloves are the most immediate, because they sit between the sensor and the container, so the month 12 gate is tested with gloves on.");

  // ============================================================ 13 Fit and risks
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Plan" });
  s.addText("The team covers touch, learning and the nuclear need", { placeholder: "title" });
  const fit = [
    [fa.FaHandPaper, "Dr Xiaoxiao Cheng", "Touch and vision sensing, glovebox manipulation, waste handling, human-supervised autonomy"],
    [fa.FaBrain, "Prof. Hujun Yin", "Machine learning and vision, for judging how far to trust each claim"],
    [fa.FaIndustry, "Dr Craig West, UKAEA", "Site requirements, RAICo trials and the route to use"],
  ];
  for (let i = 0; i < 3; i++) {
    const y = 1.5 + i * 1.6;
    await iconCircle(s, fit[i][0], 0.6, y, 0.8, fit[i][1]);
    txt(s, fit[i][1], { x: 1.6, y, w: 4.6, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
    txt(s, fit[i][2], { x: 1.6, y: y + 0.42, w: 4.6, h: 0.9, fontSize: 15 });
  }
  table(s, [[head("Risk"), head("Response")],
    ["The fingertip fails in hardware", "Month 12 gate; weighing and ultrasound instead"],
    ["It hands over too often to be useful", "Measure operator time saved; add probes where hand-overs cluster"],
    ["The model gets worse on real images", "Re-measure its reliability on site before trusting it"],
    ["Glovebox access is limited", "Mock-up in Manchester; fix RAICo dates early"]],
    { x: 6.6, y: 1.5, w: 6.13, colW: [2.6, 3.53], rowH: [0.45, 0.8, 0.95, 0.8, 0.8], fontSize: 15 });
  txt(s, "All trials use non-radioactive stand-in materials, under RAICo and university risk assessments.", { x: 6.6, y: 5.75, w: 6.13, h: 0.6, fontSize: 13, italic: true, color: "5B6670" });
  s.addNotes("Dr Cheng's work covers touch sensing and glovebox manipulation. Prof. Yin's group covers the learning side. Dr West brings the site needs and the trials. If asked why me, speak here about your own background.");

  // ============================================================ 14 Close
  pres.addSection({ title: "Close" });
  s = pres.addSlide({ masterName: "DARK", sectionTitle: "Close" });
  s.addText("Touch to trust", { placeholder: "title" });
  txt(s, "The model makes a claim. Touch tests it. The robot acts, or asks.", { x: 0.7, y: 4.0, w: 6.4, h: 1.0, fontSize: 24, color: C.background1, fontFace: THEME.headFontFace, italic: true });
  txt(s, "Thank you. Questions welcome.", { x: 0.7, y: 5.4, w: 6.2, h: 0.5, fontSize: 18, bold: true, color: C.accent1 });
  [[`${p1(A.check_act.unsafe.p)} → ${p1(A.check_strict.unsafe.p)}`, "unsafe, once the drum needs 95% certainty"],
    [`${p1(A.believe.unsafe.p)} → ${p1(A.full.unsafe.p)}`, "unsafe, once it checks the model, not believes it"],
    [`${p1(A.full.handover.p)} → ${p1(PH.full_slosh.handover / PH.full_slosh.n)}`, "handed over, once it also shakes; the PhD brings it down"]].forEach(([big, lab], i) => {
    const y = 1.5 + i * 1.6;
    txt(s, big, { x: 8.0, y, w: 4.8, h: 0.8, fontSize: 40, bold: true, color: C.background1, fontFace: THEME.headFontFace });
    txt(s, lab, { x: 8.0, y: y + 0.8, w: 4.8, h: 0.5, fontSize: 16, color: C.accent6 });
  });
  s.addNotes("To close: a strict limit for the solid drum made the simulated robot safe, handing over kept dry waste out of the liquid bin, and checking the model by touch was safer than believing it. It still asks for help too often: about three containers in four, or about four in ten once it can also shake the container. The PhD is about making it ask less without making it less safe. The code, data and full proposal are available.");

  // ============================================================ Backup slides, for questions
  pres.addSection({ title: "Backup" });
  const side = (lines, x, y, w, h) => txt(s, lines.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < lines.length - 1 } })), { x, y, w, h, fontSize: 15, paraSpaceAfter: 8, valign: "top" });
  const FIG = (f) => path.join(RES, "figures", f);

  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Backup" });
  s.addText("Backup: all 17 robots on the same 400 scenes", { placeholder: "title" });
  s.addImage({ path: FIG("fig_outcomes.png"), x: 0.6, y: 1.25, w: 5.35 * 1760 / 1124, h: 5.35, objectName: "All robots", altText: "Stacked bars of outcomes for all 17 robots on the same 400 simulated scenes" });
  side([`Strict drum limit: unsafe ${p1(A.check_act.unsafe.p)} → ${p1(A.check_strict.unsafe.p)}`,
    `Checking, not believing: unsafe ${p1(A.believe.unsafe.p)} → ${p1(A.full.unsafe.p)}`,
    `Learned with VCBM: ${A.vcbm.success.k} sorted, rule ${A.full.success.k}`,
    `Shake test: ${PH.full.sorted} → ${PH.full_slosh.sorted} sorted`,
    `VCBM learns the senses: ${PH.vcbm_raw8.sorted} sorted, ${PH.vcbm_raw8.liquid_in_drum} liquid in the drum`], 9.15, 1.4, 3.6, 5.0);
  s.addNotes("Every robot, the same 400 scenes. The top three act on the model's answer without checking it. The bottom four can shake the container and run separately on the same scenes.");

  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Backup" });
  s.addText("Backup: where each robot succeeds and fails, by container", { placeholder: "title" });
  s.addImage({ path: FIG("fig_by_category.png"), x: 0.6, y: 1.35, w: 12.13, h: 12.13 * 540 / 2200, objectName: "Outcomes by container", altText: "Outcomes by container type for five robots" });
  side(["Without touch, the model's guesses put dry waste in the liquid bin and drop or crack containers.",
    "The fingertip sorts plastic and glass; through metal it reads nothing, so the robot hands over.",
    "Adding the model's answer makes the robot more careful, not more accurate: it sorts fewer plastic bottles."], 0.6, 4.6, 12.1, 1.9);
  s.addNotes("100 scenes per container type. This is why the shake test was added: metal is where the fingertip robot hands over everything.");

  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Backup" });
  s.addText("Backup: a worse fingertip than assumed", { placeholder: "title" });
  s.addImage({ path: FIG("fig_sweep.png"), x: 0.6, y: 1.3, w: 8.6, h: 8.6 * 600 / 1040, objectName: "Worse fingertip", altText: "As fingertip imperfection grows from 0 to 4 times the assumed level, correct sorting falls from 40% to 30% and unsafe endings rise from 0% to 8%" });
  const SW = S.sweep, sw = (k, a) => pct(SW[k][a].k / SW[k][a].n) + "%";
  side([`Sorted: ${sw("0.0", "success")} with a perfect fingertip, ${sw("4.0", "success")} at 4 times the assumed error`,
    `Unsafe: ${sw("1.0", "unsafe")} at the assumed error, ${sw("4.0", "unsafe")} at 4 times`,
    "So the month-12 bench test must show the real fingertip is close to the assumed one"], 9.5, 1.5, 3.25, 4.5);
  txt(s, `Checks the model, may hand over. Plastic and glass only, ${SW["0.0"].success.n} scenes per level.`, { x: 0.6, y: 6.55, w: 12.1, h: 0.35, fontSize: 12, color: "5B6670" });
  s.addNotes("I made the simulated fingertip worse than the estimator assumes: more gap, gain loss, offset and noise. The robot degrades gently: it hands over a little more and sorts less, but unsafe endings start to rise beyond twice the assumed error. This is why the PhD starts with a bench test of the real sensor.");

  const out = path.join(__dirname, "Touch_to_Trust_PhD_Proposal.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote", out);
})();
