// Paper <-> code flowchart. Paper steps run top to bottom on the left; each
// links to the code that implements it on the right. Click to see details.
const API = "/api/mapping";
const STEP = { x: 20, w: 240, h: 46, gap: 26 };
const CODE = { x: 440, w: 300, h: 44, gap: 12 };
const TOP = 40;

let result = null;

const $ = (id) => document.getElementById(id);
const el = (tag, attrs = {}, text) => {
  const node = Object.assign(document.createElement(tag), attrs);
  if (text !== undefined) node.textContent = text; // never innerHTML: labels come from the LLM and the repo
  return node;
};
const clip = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);

function setStatus(text, isError = false) {
  $("status").textContent = text;
  $("status").className = isError ? "error" : "";
}

$("mapForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData();
  form.append("paper", $("paper").files[0]);
  form.append("repo_url", $("repo").value.trim());
  form.append("lang", $("lang").value);

  $("mapBtn").disabled = true;
  setStatus("Cloning the repository, reading the paper and mapping… (about 20–60 s)");
  try {
    const response = await fetch(`${API}/map`, { method: "POST", body: form });
    const body = await response.json();
    if (!response.ok) throw new Error(body.detail || `Request failed (${response.status})`);
    result = body;
    render(result);
    setStatus("");
  } catch (err) {
    setStatus(err.message, true);
  } finally {
    $("mapBtn").disabled = false;
  }
});

function layout(flowchart) {
  const steps = flowchart.nodes.filter((n) => n.type === "step");
  const codes = flowchart.nodes.filter((n) => n.type === "code");
  steps.forEach((s, i) => { s.x = STEP.x; s.y = TOP + i * (STEP.h + STEP.gap); });

  // Place each code block level with the steps it implements, then push apart.
  const stepY = Object.fromEntries(steps.map((s) => [s.id, s.y]));
  for (const c of codes) {
    const ys = flowchart.edges.filter((e) => e.target === c.id && e.type === "implements").map((e) => stepY[e.source]);
    c.y = ys.reduce((a, b) => a + b, 0) / ys.length;
    c.x = CODE.x;
  }
  codes.sort((a, b) => a.y - b.y);
  codes.forEach((c, i) => { if (i) c.y = Math.max(c.y, codes[i - 1].y + CODE.h + CODE.gap); });

  const bottom = Math.max(...steps.map((s) => s.y + STEP.h), ...codes.map((c) => c.y + CODE.h), 200);
  return { steps, codes, height: bottom + 20, byId: Object.fromEntries(flowchart.nodes.map((n) => [n.id, n])) };
}

function render(data) {
  $("result").hidden = false;
  $("paperTitle").textContent = data.title || "Mapping";
  const s = data.stats;
  $("stats").textContent =
    `${s.steps_mapped} of ${data.steps.length} steps mapped · ${s.symbols_indexed} functions/classes indexed in ${s.files_indexed} files`;
  showHint();

  const { steps, codes, height, byId } = layout(data.flowchart);
  const svg = d3.select("#chart").html("").append("svg")
    .attr("width", CODE.x + CODE.w + 20).attr("height", height);

  svg.append("text").attr("class", "col-title").attr("x", STEP.x).attr("y", 22).text("Paper method");
  svg.append("text").attr("class", "col-title").attr("x", CODE.x).attr("y", 22).text("Code");

  const edgePath = (e) => {
    const a = byId[e.source], b = byId[e.target];
    if (e.type === "flow") return `M${a.x + STEP.w / 2},${a.y + STEP.h} L${b.x + STEP.w / 2},${b.y}`;
    const x1 = a.x + STEP.w, y1 = a.y + STEP.h / 2, x2 = b.x, y2 = b.y + CODE.h / 2, mx = (x1 + x2) / 2;
    return `M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`;
  };

  svg.append("g").selectAll("path").data(data.flowchart.edges).join("path")
    .attr("class", (e) => `edge ${e.type === "flow" ? "flow" : e.confidence}`)
    .attr("d", edgePath)
    .append("title").text((e) => e.reason || "");

  const drawNodes = (list, cls, size, lines) => {
    const g = svg.append("g").selectAll("g").data(list).join("g")
      .attr("class", `node ${cls}`)
      .attr("transform", (n) => `translate(${n.x},${n.y})`)
      .on("click", (event, n) => select(n, svg, data)); // D3 v7: (event, datum)
    g.append("rect").attr("width", size.w).attr("height", size.h);
    lines(g);
  };

  drawNodes(steps, "step", STEP, (g) =>
    g.append("text").attr("x", 12).attr("y", STEP.h / 2 + 4).text((n) => clip(`${n.order + 1}. ${n.label}`, 32)));
  drawNodes(codes, "code", CODE, (g) => {
    g.append("text").attr("x", 10).attr("y", 18).text((n) => clip(n.label, 38));
    g.append("text").attr("class", "sub").attr("x", 10).attr("y", 34).text((n) => clip(`${n.file}:${n.line}`, 46));
  });
}

function select(node, svg, data) {
  svg.selectAll(".node").classed("selected", (n) => n.id === node.id);
  svg.selectAll(".edge").classed("dim", (e) => e.type !== "flow" && e.source !== node.id && e.target !== node.id);
  node.type === "step" ? showStep(node, data) : showCode(node, data);
}

function showHint() {
  $("details").replaceChildren(el("p", { className: "muted" }, "Click a paper step or a code block to see details."));
}

function showStep(node, data) {
  const step = data.steps.find((s) => s.id === node.id);
  const panel = $("details");
  panel.replaceChildren(el("h3", {}, `${node.order + 1}. ${step.name}`));
  if (step.section) panel.append(el("span", { className: "tag" }, `Section: ${step.section}`));
  panel.append(el("p", {}, step.description));

  const matches = data.mappings[step.id] || [];
  if (!matches.length) {
    panel.append(el("p", { className: "muted" }, "No code found for this step."));
    return;
  }
  const list = el("ul");
  for (const m of matches) {
    const sym = data.symbols[m.symbol_id];
    const item = el("li");
    const link = el("a", { href: "#" }, sym.qualname);
    link.addEventListener("click", (e) => { e.preventDefault(); showCode({ id: m.symbol_id, ...sym, label: sym.qualname }, data); });
    item.append(link, el("span", { className: "tag" }, m.confidence), el("div", { className: "muted" }, m.reason));
    list.append(item);
  }
  panel.append(el("h4", {}, "Implemented in"), list);
}

async function showCode(node, data) {
  const panel = $("details");
  const steps = data.flowchart.edges
    .filter((e) => e.type === "implements" && e.target === node.id)
    .map((e) => data.steps.find((s) => s.id === e.source).name);
  const pre = el("pre", {}, "Loading code…");
  panel.replaceChildren(
    el("h3", {}, node.label),
    el("span", { className: "tag" }, `${node.file}:${node.line}`),
    el("p", { className: "muted" }, `Implements: ${steps.join(", ")}`),
    pre,
  );
  try {
    const q = new URLSearchParams({ repo_id: data.repo_id, file: node.file, start: node.line, end: node.end_line });
    const response = await fetch(`${API}/snippet?${q}`);
    const body = await response.json();
    if (!response.ok) throw new Error(body.detail);
    pre.textContent = body.code;
  } catch (err) {
    pre.textContent = `Could not load the code: ${err.message}`;
  }
}

$("copyMermaid").addEventListener("click", async () => {
  await navigator.clipboard.writeText(result.mermaid);
  setStatus("Mermaid diagram copied: paste it into a GitHub README inside a ```mermaid block.");
});

$("downloadJson").addEventListener("click", () => {
  const blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json" });
  const a = el("a", { href: URL.createObjectURL(blob), download: "paper_code_mapping.json" });
  a.click();
  URL.revokeObjectURL(a.href);
});
