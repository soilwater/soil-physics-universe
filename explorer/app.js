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
  const topics = groupBy(hits, e => e.topic);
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
    e.solutions.length ? "" : " Solve it numerically."),
    e.solutions.length ? [element("p", {}, "Solutions and special cases:"), element("ul", {}, ...e.solutions.map(s => element("li", {}, link(s))))] : null));

  host.append(element("section", {}, element("h2", {}, "Variables"), element("div", { class: "scroll" }, element("table", {},
    element("thead", {}, element("tr", {}, ...["Symbol", "Name", "SI unit", "ID"].map(t => element("th", {}, t)))),
    element("tbody", {}, ...e.variables.map(v => element("tr", {}, element("td", {}, symbol(v)),
      element("td", {}, V[v].name + (V[v].value !== undefined ? ` (${V[v].value})` : V[v].default !== undefined && v !== result(e) ? `; optional, default ${V[v].default}` : "")),
      element("td", {}, plainUnit(V[v].unit) || "1"),
      element("td", {}, element("a", { href: `#/variables/${v}` }, element("code", {}, v))))))))));

  if (e.example) host.append(element("section", {}, element("h2", {}, "Example"),
    element("p", {}, "With ", ...Object.entries(e.example.given).flatMap(([v, x], i) => [i ? ", " : "", ...amount(v, x)]), ":"),
    element("p", {}, ...amount(e.example.gives, `${e.example.value} ${e.example.unit}`.trim())), element("p", { class: "quiet" }, capital(e.example.origin))));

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

  host.append(element("section", {}, element("h2", {}, "Sources"), ...e.source.map(s => element("p", { class: "reference" }, ...citation(s))),
    e.reviewed_by.length ? element("p", { class: "quiet" }, `Reviewed against the source by ${e.reviewed_by.join(", ")}.`) : null,
    element("p", { class: "quiet" }, "Found an error? ", element("a", { href: `https://github.com/soilwater/soil-physics-universe/issues/new?title=${e.id}`, rel: "noopener" }, "Open an issue"), ".")));

  host.append(element("section", {}, element("h2", {}, "Use it elsewhere"),
    element("p", { class: "buttons" }, copyButton("Copy LaTeX", e.latex), e.python ? copyButton("Copy Python", e.python) : null, copyButton("Copy ID", e.id))));
}

function citation(id) {
  const r = UNIVERSE.references[id];
  return [`${r.authors} ${r.year}. ${r.title}. ${r.where}. `,
    r.doi ? element("a", { href: `https://doi.org/${encodeURI(r.doi)}`, rel: "noopener" }, `doi:${r.doi}`) : ""];
}

/** A variable with its value: "K = 0.36 cm d⁻¹". A bare number is in the SI unit of the variable. */
function amount(v, x) {
  const one = y => {
    const [, number, unit] = String(y).match(/^(\S+)\s*(.*)$/);
    return `${number.replace(/^-/, "−").replace(/e([-+]?)0*(\d+)$/i, (_, sign, n) => ` × 10${plainUnit(sign + n).replace("+", "")}`)} ${plainUnit(unit || V[v].unit)}`.trim();
  };
  const values = Array.isArray(x) && Array.isArray(x[0]) ? x[0].map(y => `${y} ${x[1]}`) : [x].flat();        // a list and its unit, or one value or more
  return [symbol(v), " = ", values.map(one).join("; ")];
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
      element("p", { class: "reference" }, ...citation("benham2009"))));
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
        element("td", {}, element("details", {}, element("summary", {}, `${users[id]?.length || 0}`), users[id] ? element("a", { href: `#/wheel/${id}` }, "Show on the wheel") : null, element("ul", {}, ...(users[id] || []).map(e => element("li", {}, link(e)))))))));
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

const result = e => e.expression.split(" = ")[0];            // the left side; a variable unless it is a derivative or a sum
const groupBy = (items, key) => items.reduce((m, x) => m.set(key(x), [...(m.get(key(x)) || []), x]), new Map());

/** A search box that moves the Wheel or the Map to what is chosen, with the matches listed as you type. The Wheel lists variables only. */
const PLACES = [...Object.entries(V).map(([k, v]) => [v.name, k, "variable"]), ...UNIVERSE.equations.map(e => [e.name, e.id, "equation"])];
function goTo(view, places = PLACES, hint = "Find a variable or an equation") {
  const search = element("input", { type: "search", placeholder: hint, "aria-label": hint, autocomplete: "off",
    role: "combobox", "aria-expanded": "false", "aria-controls": `places-${view}` });
  const list = element("ul", { class: "places", id: `places-${view}`, role: "listbox", hidden: "" });
  let found = [], at = 0;
  const go = i => { if (!found[i]) return; location.hash = `#/${view}/${found[i][1]}`; search.value = ""; show(); search.blur(); };
  function show() {
    const words = search.value.toLowerCase().split(/\s+/).filter(Boolean), start = words.join(" ");
    found = !words.length ? [] : places.filter(([name, id]) => words.every(w => `${name} ${id}`.toLowerCase().includes(w)))     // every word, in any order
      .sort((x, y) => y[0].toLowerCase().startsWith(start) - x[0].toLowerCase().startsWith(start) || x[0].length - y[0].length).slice(0, 8);     // names that begin with it first, then the shortest
    at = 0;
    list.replaceChildren(...(found.length ? found.map(([name, id, kind], i) => {
      const item = element("li", { role: "option", "aria-selected": String(i === at) }, ...(places === PLACES ? [name, element("small", {}, `${kind} · ${id}`)] : [symbol(id), " ", name]));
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

const FIRST = UNIVERSE.equations[0].id;                       // shown when the address names no equation

// ---- routing ------------------------------------------------------------------------------------------

function route() {
  const [, view, id] = location.hash.split("/");
  if (view === "web") { location.replace(EQUATIONS[id] ? `#/eq/${id}` : `#/wheel/${id || ""}`); return; }      // the Wheel took the place of the Web page, and its old addresses still lead somewhere
  const name = ["profile", "soils", "variables", "wheel", "map", "about"].includes(view) ? view : "equations";
  for (const v of ["equations", "profile", "soils", "variables", "wheel", "map", "about"]) $(v).hidden = v !== name;
  document.body.classList.toggle("space", ["map", "profile"].includes(name));               // these are dark, like the opening page
  window.scrollTo(0, 0);
  $("detail").scrollTop = 0;
  document.querySelectorAll(".top nav a").forEach(a => a.dataset.view === name ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  if (name === "soils") renderSoils();
  else if (name === "variables") renderVariables(id);
  else if (name === "wheel") { $("wheel").scrollTop = 0; renderWheel(id); }
  else if (name === "map") renderMap(id);
  else if (name === "profile") renderProfile(id);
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
window.addEventListener("hashchange", route);
route();
