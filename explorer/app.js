// Views and routing. Addresses are hashes (#/eq/vg_retention) so the page works from a file.

const $ = id => document.getElementById(id);
const V = UNIVERSE.variables;
const LAYERS = { definition: "Definition", balance: "Balance", flux: "Flux law", constitutive: "Constitutive relation",
  governing: "Governing equation", solution: "Solution", estimation: "Estimation" };
const BASES = { definition: "True by definition", law: "Physical law", theory: "Derived from theory",
  semi_empirical: "Semi-empirical", regression: "Regression" };
const capital = s => s[0].toUpperCase() + s.slice(1);
const plainUnit = u => u === "1" ? "" : u.replace(/(-?\d+(?:\.\d+)?)/g, n => [...n].map(c => "⁻⁰¹²³⁴⁵⁶⁷⁸⁹˙"["-0123456789.".indexOf(c)]).join(""))
  .replace("degC", "°C").replace(/\bum/g, "µm");
const math = (rows, display) => {
  const box = element("span", { class: display ? "math display" : "math" });
  box.innerHTML = [rows].flat().map(r => `<math${display ? ' display="block"' : ""}>${r}</math>`).join("");
  return box;
};
const symbol = id => math(V[id].mathml);
const nameOf = e => [e.name, ...[e.known_as, e.fitted_to].filter(Boolean).flatMap(s => [" ", element("small", {}, s)])];       // the name the field uses, and the dataset behind a regression, in small type
const link = id => element("a", { href: `#/eq/${id}` }, nameOf(EQUATIONS[id]));
const EQUATIONS = Object.fromEntries(UNIVERSE.equations.map(e => [e.id, e]));

function element(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attributes)) node.setAttribute(k, v);
  node.append(...children.flat().filter(c => c !== null && c !== undefined));
  return node;
}

// ---- equations: list -------------------------------------------------------------------------

function options(select, all, entries) {
  select.replaceChildren(element("option", { value: "" }, all), ...entries.map(([value, text]) => element("option", { value }, text)));
}

const haystack = Object.fromEntries(UNIVERSE.equations.map(e => [e.id, [e.id, e.name, e.known_as || "", e.topic, e.note, e.model || "",
  ...[...e.inputs, ...e.gives].map(v => V[v]?.name || ""), ...e.source.map(s => UNIVERSE.references[s].authors + UNIVERSE.references[s].year)]
  .join(" ").toLowerCase()]));

function renderList(current) {
  const words = $("search").value.toLowerCase().split(/\s+/).filter(Boolean);
  const [domain, layer, basis] = ["domain", "layer", "basis"].map(k => $(`filter-${k}`).value);
  const hits = UNIVERSE.equations.filter(e => (!domain || e.domains.includes(domain)) && (!layer || e.layer === layer)
    && (!basis || e.basis === basis) && words.every(w => haystack[e.id].includes(w)));
  $("count").textContent = `${hits.length} of ${UNIVERSE.equations.length} equations`;
  const topics = Map.groupBy ? Map.groupBy(hits, e => e.topic) : hits.reduce((m, e) => m.set(e.topic, [...(m.get(e.topic) || []), e]), new Map());
  $("list").replaceChildren(...[...topics].map(([topic, members]) => element("section", {}, element("h2", {}, topic),
    element("ul", {}, ...members.map(e => element("li", {}, element("a", { href: `#/eq/${e.id}`, ...(e.id === current ? { "aria-current": "page" } : {}) }, nameOf(e))))))));
  if (!hits.length) $("list").append(element("p", { class: "quiet" }, "No equation matches. Clear a filter or use fewer words."));
}

// ---- equations: one record ---------------------------------------------------------------------

function renderEquation(id) {
  const e = EQUATIONS[id], host = $("detail");
  document.title = `${e.name} | Soil Physics Universe`;
  host.replaceChildren(
    element("p", { class: "tags" }, `${LAYERS[e.layer]} · ${BASES[e.basis]} · ${e.domains.map(capital).join(", ")}`),
    element("h1", {}, nameOf(e)),
    element("div", { class: "formula" }, math(e.mathml, true)));
  if (Object.keys(e.fixed_units).length) {
    host.append(element("p", { class: "quiet" }, "Coefficients hold only in these units: ",
      ...Object.entries(e.fixed_units).flatMap(([v, u], i) => [i ? ", " : "", symbol(v), ` in ${plainUnit(u) || "1"}`]), "."));
  }
  if (e.note) host.append(element("p", { class: "note" }, e.note));
  if (!e.evaluable) host.append(element("section", {}, element("h2", {}, "How to solve it"), element("p", {},
    "This equation has derivatives, integrals, or unspecified functions, so it is not evaluated directly.",
    e.solver ? [" Numerical solver in the Python package: ", element("code", {}, e.solver), "."] : e.solutions.length ? "" : " No solver is included yet."),
    e.solutions.length ? [element("p", {}, "Solutions and special cases:"), element("ul", {}, ...e.solutions.map(s => element("li", {}, link(s))))] : null));

  host.append(element("section", {}, element("h2", {}, "Variables"), element("div", { class: "scroll" }, element("table", {},
    element("thead", {}, element("tr", {}, ...["Symbol", "Name", "SI unit", "ID"].map(t => element("th", {}, t)))),
    element("tbody", {}, ...e.variables.map(v => element("tr", {}, element("td", {}, symbol(v)),
      element("td", {}, V[v].name + (V[v].value !== undefined ? ` (${V[v].value})` : V[v].default !== undefined && v !== result(e) ? `; optional, default ${V[v].default}` : "")),
      element("td", {}, plainUnit(V[v].unit) || "1"),
      element("td", {}, element("a", { href: `#/variables/${v}` }, element("code", {}, v))))))))));

  if (e.example) host.append(element("section", {}, element("h2", {}, "Example"),
    element("pre", {}, element("code", {}, `${e.example.code}\n# ${e.example.result}`)), element("p", { class: "quiet" }, capital(e.example.origin))));

  const limits = [];
  if (e.conditions) limits.push(element("p", {}, e.conditions));
  if (e.assumptions.length) limits.push(element("ul", {}, ...e.assumptions.map(a => element("li", {}, UNIVERSE.assumptions[a].text))));
  if (e.requires.length) limits.push(element("p", {}, "Required: ", ...codes(e.requires)));
  if (e.valid.length) limits.push(element("p", {}, "Recommended range: ", ...codes(e.valid)));
  if (limits.length) host.append(element("section", {}, element("h2", {}, "Conditions and assumptions"), ...limits));

  const groups = { derived_from: "Derived from", leads_to: "Leads to", alternatives: "Alternatives",
    output_used_by: "Its result is used by", same_form: "Same mathematical form" };
  const rows = Object.entries(groups).filter(([k]) => e.connections[k].length).map(([k, text]) => [element("dt", {}, text),
    element("dd", {}, ...e.connections[k].flatMap((c, i) => [i ? ", " : "", link(c)]))]);
  if (rows.length) host.append(element("section", {}, element("h2", {}, "Connections"), element("dl", {}, ...rows.flat())));

  host.append(element("section", {}, element("h2", {}, "Sources"), ...e.source.map(s => element("p", { class: "reference" }, ...citation(s))), element("p", { class: "quiet" }, e.reviewed_by.length ? `Reviewed against the source by ${e.reviewed_by.join(", ")}.`
    : "Passed the automated tests. Not yet confirmed against the source by a person.")));

  host.append(element("section", {}, element("h2", {}, "Use it elsewhere"),
    element("p", { class: "buttons" }, copyButton("Copy LaTeX", e.latex), e.python ? copyButton("Copy Python", e.python) : null, copyButton("Copy ID", e.id)), element("p", {}, element("a", { href: `#/web/${e.id}` }, "Show its variables and related equations as a web"))));
}

function citation(id) {
  const r = UNIVERSE.references[id];
  return [`${r.authors} ${r.year}. ${r.title}. ${r.where}. `,
    r.doi ? element("a", { href: `https://doi.org/${encodeURI(r.doi)}`, rel: "noopener" }, `doi:${r.doi}`) : ""];
}

const codes = list => list.flatMap((c, i) => [i ? ", " : "", element("code", {}, c)]);

function copyButton(text, content) {
  const button = element("button", { type: "button" }, text);
  button.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(content); }
    catch {                                                   // pages opened from a file may lack the clipboard API
      const area = element("textarea", {}); area.value = content; document.body.append(area); area.select();
      document.execCommand("copy"); area.remove();
    }
    button.textContent = "Copied"; setTimeout(() => { button.textContent = text; }, 1200);
  });
  return button;
}

// ---- soil parameters ---------------------------------------------------------------------------------

const counts = set => set.samples ? ["samples"] : [];

function spread(set, soil, i) {                               // standard deviation, or the factor it stands for if it belongs to the log10 value
  const sd = set.sd[soil][i];
  if (sd === null) return "";
  return set.log10_sd?.includes(Object.keys(set.columns)[i]) ? ` ×/÷ ${(10 ** sd).toPrecision(3)}` : ` ± ${sd}`;
}

function renderSoils() {
  document.title = "Soil data | Soil Physics Universe";
  $("soils").replaceChildren(element("h1", {}, "Soil parameters"),
    element("p", { class: "lead" }, "Published parameter sets in their original units. Each set belongs to one model."),
    ...Object.entries(UNIVERSE.soils).map(([id, set]) => element("section", {}, element("h2", {}, ...nameOf(set)), element("p", {}, element("code", {}, id)),
      element("div", { class: "scroll" }, element("table", {},
        element("thead", {}, element("tr", {}, element("th", {}, "Soil"), ...Object.entries(set.columns).map(([v, u]) => element("th", {}, symbol(v), " ", plainUnit(u))), ...counts(set).map(c => element("th", {}, capital(c))))),
        element("tbody", {}, ...Object.entries(set.soils).map(([soil, row]) => element("tr", {}, element("td", {}, capital(soil)),
          ...row.map((x, i) => element("td", {}, String(x), set.sd ? element("small", { class: "fitted" }, spread(set, soil, i)) : "")),
          ...counts(set).map(c => element("td", {}, String(set[c][soil])))))))),
      element("p", { class: "quiet" }, set.note), ...set.source.map(s => element("p", { class: "reference" }, ...citation(s))))),
    element("section", {}, element("h2", {}, "USDA texture classes"), element("p", {}, "Limits in percent by mass, to find the row of a soil in the tables above."),
      element("div", { class: "scroll" }, element("table", {}, element("tbody", {}, ...Object.entries(UNIVERSE.texture_classes).map(([name, ways]) => element("tr", {}, element("td", {}, capital(name)),
        element("td", {}, ways.map(way => way.join(" and ").replace(/(\d)\*/g, "$1 × ").replaceAll(">=", "≥").replaceAll("<=", "≤")).join("; or "))))))),
      element("p", { class: "reference" }, ...citation("benham2009"))),
    element("h1", {}, "Measured soils"),
    element("p", { class: "lead" }, "Tables with one row per sample or measurement, in universe/data. Load them in Python with universe.dataset(name)."),
    ...Object.entries(UNIVERSE.datasets).map(([id, set]) => element("section", {}, element("h2", {}, ...nameOf(set)), element("p", {}, element("code", {}, id)),
      element("p", {}, `Variables: ${Object.keys(set.columns).join(", ")}. Other columns: ${Object.keys(set.info).join(", ")}.`),
      element("p", { class: "quiet" }, set.note), element("p", { class: "quiet" }, set.license), element("p", { class: "reference" }, ...citation(set.source)))));
}

// ---- variables -------------------------------------------------------------------------------------

function renderVariables(current) {
  document.title = "Variables | Soil Physics Universe";
  const host = $("variables"), users = {};
  for (const e of UNIVERSE.equations) for (const v of e.variables) (users[v] ||= []).push(e.id);
  const search = element("input", { type: "search", id: "variable-search", placeholder: "Search name or ID", "aria-label": "Search variables" });
  const body = element("tbody", {});
  const fill = () => {
    const word = search.value.toLowerCase();
    body.replaceChildren(...Object.entries(V).filter(([id, v]) => `${id} ${v.name}`.toLowerCase().includes(word)).map(([id, v]) =>
      element("tr", { id: `var-${id}`, ...(id === current ? { class: "current" } : {}) }, element("td", {}, symbol(id)), element("td", {}, v.name, v.note ? element("div", { class: "quiet" }, v.note) : null),
        element("td", {}, plainUnit(v.unit) || "1"), element("td", {}, v.kind), element("td", {}, element("code", {}, id)),
        element("td", {}, element("details", {}, element("summary", {}, `${users[id]?.length || 0}`), element("a", { href: `#/web/${id}` }, "Show as a web"), element("ul", {}, ...(users[id] || []).map(e => element("li", {}, link(e)))))))));
  };
  search.addEventListener("input", fill);
  host.replaceChildren(element("h1", {}, "Variables"), element("p", { class: "lead" }, "Every symbol has one ID and one meaning. Printed symbols may repeat; IDs do not."),
    search, element("div", { class: "scroll" }, element("table", { class: "wide" }, element("thead", {}, element("tr", {},
      ...["Symbol", "Name", "SI unit", "Kind", "ID", "Equations"].map(t => element("th", {}, t)))), body)));
  fill();
  if (current && $(`var-${current}`)) {
    $(`var-${current}`).querySelector("details").open = true;
    $(`var-${current}`).scrollIntoView({ block: "start" });
  }
}

// ---- web: one variable or equation in the middle, everything that touches it around it ----------------------

const result = e => e.expression.split(" = ")[0];            // the left side; a variable unless it is a derivative or a sum
const groupBy = (items, key) => items.reduce((m, x) => m.set(key(x), [...(m.get(key(x)) || []), x]), new Map());

function webOfVariable(id) {
  const equations = UNIVERSE.equations.filter(e => e.variables.includes(id));
  const together = {};
  for (const e of equations) for (const v of e.variables) if (v !== id && V[v].kind !== "constant") together[v] = (together[v] || 0) + 1;
  const partners = Object.entries(together).sort((a, b) => b[1] - a[1]).slice(0, 12);
  return {
    title: V[id].name, center: symbol(id),
    lead: `${equations.length} ${equations.length === 1 ? "equation contains" : "equations contain"} this variable. In bold: equations written to give it. Select an equation to move there.`,
    groups: [...groupBy(equations, e => e.topic)].map(([name, members]) => ({ name, items: members.map(e => ({ id: e.id, strong: result(e) === id, content: nameOf(e) })) })),
    after: partners.length ? [element("h2", {}, "Most often in the same equation"), element("p", {}, ...partners.flatMap(([v, n], i) =>
      [i ? ", " : "", element("a", { href: `#/web/${v}` }, V[v].name), ` (${n})`]))] : [],
  };
}

function webOfEquation(id) {
  const e = EQUATIONS[id], names = { derived_from: "Derived from", leads_to: "Leads to", alternatives: "Alternatives", same_form: "Same mathematical form" };
  return {
    title: e.name, center: e.name, formula: math(e.mathml, true),
    lead: "Its variables and the equations related to it. Select one to move there.",
    groups: [
      { name: "Variables", side: 0, items: e.variables.map(v => ({ id: v, strong: result(e) === v, content: [symbol(v), " ", V[v].name] })) },
      ...Object.entries(names).map(([k, name]) => ({ name, side: 1, items: e.connections[k].filter(c => !e.solutions.includes(c)).map(c => ({ id: c, content: nameOf(EQUATIONS[c]) })) })),
      { name: "Solutions", side: 1, items: e.solutions.map(c => ({ id: c, content: nameOf(EQUATIONS[c]) })) },
    ].filter(g => g.items.length),
    after: [element("p", {}, element("a", { href: `#/eq/${id}` }, "Open the full record"))],
  };
}

/** A search box that moves the Web or the Map to a variable or an equation, with the matches listed as you type. */
const PLACES = [...Object.entries(V).map(([k, v]) => [v.name, k, "variable"]), ...UNIVERSE.equations.map(e => [e.name, e.id, "equation"])];
function goTo(view) {
  const search = element("input", { type: "search", placeholder: "Find a variable or an equation", "aria-label": "Find a variable or an equation", autocomplete: "off",
    role: "combobox", "aria-expanded": "false", "aria-controls": `places-${view}` });
  const list = element("ul", { class: "places", id: `places-${view}`, role: "listbox", hidden: "" });
  let found = [], at = 0;
  const go = i => { if (!found[i]) return; location.hash = `#/${view}/${found[i][1]}`; search.value = ""; show(); search.blur(); };
  function show() {
    const words = search.value.toLowerCase().split(/\s+/).filter(Boolean), start = words.join(" ");
    found = !words.length ? [] : PLACES.filter(([name, id]) => words.every(w => `${name} ${id}`.toLowerCase().includes(w)))     // every word, in any order
      .sort((x, y) => y[0].toLowerCase().startsWith(start) - x[0].toLowerCase().startsWith(start) || x[0].length - y[0].length).slice(0, 8);     // names that begin with it first, then the shortest
    at = 0;
    list.replaceChildren(...(found.length ? found.map(([name, id, kind], i) => {
      const item = element("li", { role: "option", "aria-selected": String(i === at) }, name, element("small", {}, `${kind} · ${id}`));
      item.addEventListener("mousedown", e => { e.preventDefault(); go(i); });
      return item;
    }) : words.length ? [element("li", { class: "none" }, "Nothing matches")] : []));
    list.hidden = !words.length; search.setAttribute("aria-expanded", String(!list.hidden));
  }
  const mark = () => [...list.children].forEach((li, i) => li.setAttribute("aria-selected", String(i === at)));
  search.addEventListener("input", show);
  search.addEventListener("blur", () => { list.hidden = true; search.setAttribute("aria-expanded", "false"); });
  search.addEventListener("focus", show);
  search.addEventListener("keydown", e => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { at = (at + (e.key === "ArrowDown" ? 1 : -1) + found.length) % Math.max(1, found.length); mark(); }
    else if (e.key === "Enter") go(at);
    else if (e.key === "Escape") { search.value = ""; show(); }
    else return;
    e.preventDefault();
  });
  return element("div", { class: "find" }, search, list);
}

function renderWeb(id) {
  if (!V[id] && !EQUATIONS[id]) id = "rho_b";
  const web = V[id] ? webOfVariable(id) : webOfEquation(id);
  document.title = `${web.title} | Web | Soil Physics Universe`;

  const size = g => g.items.length + 1.5, load = [0, 0], sides = [[], []];
  for (const g of [...web.groups].sort((a, b) => size(b) - size(a))) {                // the two sides get about the same length
    const side = g.side ?? (load[0] <= load[1] ? 0 : 1);
    sides[side].push(g); load[side] += size(g);
  }
  const column = side => element("div", { class: `web-side ${side ? "right" : "left"}` }, ...sides[side].map(g => element("section", {}, element("h2", {}, g.name),
    element("ul", {}, ...g.items.map(x => element("li", {}, element("a", { href: `#/web/${x.id}`, ...(x.strong ? { class: "strong" } : {}) }, ...x.content)))))));
  const lines = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  lines.setAttribute("aria-hidden", "true");
  const center = element("div", { class: "web-center" }, web.center);
  const field = element("div", { class: "web" }, lines, column(0), center, column(1));
  $("web").replaceChildren(element("h1", {}, web.title), element("p", { class: "lead" }, web.lead), ...(web.formula ? [element("div", { class: "formula" }, web.formula)] : []),
    goTo("web"), field, element("p", {}, element("a", { href: `#/map/${id}` }, "Find it on the map")), ...web.after);
  drawWeb();
}

function drawWeb() {
  const field = document.querySelector(".web");
  if (!field) return;
  const middle = field.querySelector(".web-center");               // in a long web the middle stays near the top, in view
  middle.style.marginTop = `${Math.max(0, Math.min(field.clientHeight / 2, 260) - middle.offsetHeight / 2)}px`;
  const box = field.getBoundingClientRect(), lines = field.querySelector("svg"), c = middle.getBoundingClientRect();
  lines.setAttribute("viewBox", `0 0 ${box.width} ${box.height}`);
  lines.replaceChildren(...[...field.querySelectorAll(".web-side a")].map(a => {
    const r = a.getBoundingClientRect(), left = r.left < c.left, path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    const [x1, y1, x2, y2] = [(left ? c.left : c.right) - box.left, c.top + c.height / 2 - box.top, (left ? r.right + 5 : r.left - 5) - box.left, r.top + r.height / 2 - box.top];
    path.setAttribute("d", `M${x1} ${y1} C${(x1 + x2) / 2} ${y1} ${(x1 + x2) / 2} ${y2} ${x2} ${y2}`);
    if (a.classList.contains("strong")) path.classList.add("strong");
    const light = on => () => path.classList.toggle("on", on);
    a.onmouseenter = a.onfocus = light(true); a.onmouseleave = a.onblur = light(false);
    return path;
  }));
}
window.addEventListener("resize", drawWeb);

const FIRST = UNIVERSE.equations[0].id;                       // shown when the address names no equation

// ---- routing ------------------------------------------------------------------------------------------

function route() {
  const [, view, id] = location.hash.split("/");
  const name = ["soils", "variables", "web", "map", "use", "about"].includes(view) ? view : "equations";
  for (const v of ["equations", "soils", "variables", "web", "map", "use", "about"]) $(v).hidden = v !== name;
  document.body.classList.toggle("space", name === "map");               // the map is dark, like the opening page
  window.scrollTo(0, 0);
  $("detail").scrollTop = 0;
  document.querySelectorAll("nav a").forEach(a => a.dataset.view === name ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  if (name === "soils") renderSoils();
  else if (name === "variables") renderVariables(id);
  else if (name === "web") { $("web").scrollTop = 0; renderWeb(id); }
  else if (name === "map") renderMap(id);
  else if (name === "use") document.title = "Use with AI | Soil Physics Universe";
  else if (name === "about") document.title = "About | Soil Physics Universe";
  else {
    const chosen = EQUATIONS[id] ? id : FIRST;
    document.body.classList.toggle("reading", Boolean(EQUATIONS[id]));
    renderList(chosen); renderEquation(chosen);
    document.querySelector("#list [aria-current]")?.scrollIntoView({ block: "nearest" });
  }
}

$("cite-version").textContent = UNIVERSE.version;
options($("filter-domain"), "All domains", [...new Set(UNIVERSE.equations.flatMap(e => e.domains))].map(d => [d, capital(d)]));
options($("filter-layer"), "All layers", Object.entries(LAYERS));
options($("filter-basis"), "All kinds of claim", Object.entries(BASES));
for (const id of ["search", "filter-domain", "filter-layer", "filter-basis"]) {
  $(id).addEventListener("input", () => renderList(location.hash.split("/")[2] || FIRST));
}
for (const pre of document.querySelectorAll("#use pre")) {           // the prompts, ready to paste
  const copy = element("button", { type: "button" }, "Copy");
  copy.addEventListener("click", () => navigator.clipboard.writeText(pre.textContent).then(() => { copy.textContent = "Copied"; setTimeout(() => { copy.textContent = "Copy"; }, 2000); }));
  pre.after(copy);
}
window.addEventListener("hashchange", route);
route();
