// The map: every equation is a dot, every variable that two or more equations share is a name between them.
// Position has a meaning: an equation lies between the fields it belongs to, and near those that share its variables.
// The layout starts from the same numbers every time, so the map always looks the same.

const FIELDS = { water: [0, 0], heat: [620, -250], gas: [430, 400], solute: [-560, 330] };     // where each field has its center
const SOIL = [-470, -360];
const SVG = (tag, attributes = {}) => {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attributes)) node.setAttribute(k, v);
  return node;
};
let chart = null;

function layout() {
  let seed = 7;
  const random = () => (seed = seed * 16807 % 2147483647) / 2147483647 - 0.5;
  const nodes = UNIVERSE.equations.map(e => {
    const fields = Object.keys(FIELDS).filter(f => e.domains.includes(f));
    const places = fields.length ? fields.map(f => FIELDS[f]) : [SOIL];
    const home = [0, 1].map(i => places.reduce((s, p) => s + p[i], 0) / places.length);
    return { id: e.id, name: e.name, fields, home, size: 8, x: home[0] + 260 * random(), y: home[1] + 260 * random() };
  });
  const links = [], count = {};
  for (const e of UNIVERSE.equations) for (const v of e.variables) count[v] = (count[v] || 0) + 1;
  UNIVERSE.equations.forEach((e, i) => e.variables.forEach(v => {
    if (count[v] > 1 && !["constant", "coordinate"].includes(V[v].kind)) links.push([i, v]);       // pi and time would tie everything to everything
  }));
  for (const v of new Set(links.map(l => l[1]))) {
    const own = links.filter(l => l[1] === v).map(l => nodes[l[0]]);
    nodes.push({ id: v, name: V[v].name.replace(/ \(.*\)/, ""), variable: true, count: count[v], size: 2 + Math.sqrt(count[v]) * 0.7,
      x: own.reduce((s, n) => s + n.x, 0) / own.length + random(), y: own.reduce((s, n) => s + n.y, 0) / own.length + random() });
  }
  const place = Object.fromEntries(nodes.map((n, i) => [n.id, i]));
  const pairs = links.map(([i, v]) => [i, place[v]]);
  const members = {};
  for (const [i, v] of links) (members[v] ||= []).push(i);
  const linked = UNIVERSE.equations.map((e, i) => new Set([i, ...e.variables.flatMap(v => members[v] || [])]));
  UNIVERSE.equations.forEach((e, i) => [...e.connections.derived_from, ...e.solutions].forEach(id => {       // a line straight from one equation to another: derived, without a variable in common
    const j = place[id];
    if (j === undefined || linked[i].has(j)) return;
    linked[i].add(j); linked[j].add(i); pairs.push([i, j]);
  }));
  nodes.forEach((n, i) => {                                             // what is written under every name: a variable is in so many equations, an equation is linked to so many others
    const many = n.variable ? n.count : linked[i].size - 1, other = n.variable ? "" : "other ";
    n.links = `${n.variable ? "in" : "linked to"} ${many > 0 ? many : "no"} ${other}equation${many === 1 ? "" : "s"}`;
  });

  const steps = 260;
  for (let step = 0; step < steps; step++) {
    const cool = 1 - step / steps;
    for (const n of nodes) { n.fx = n.home ? (n.home[0] - n.x) * 0.035 : 0; n.fy = n.home ? (n.home[1] - n.y) * 0.035 : 0; }
    for (const [i, j] of pairs) {
      const a = nodes[i], b = nodes[j], count = b.count || 4, pull = 0.1 / Math.sqrt(count);
      a.fx += (b.x - a.x) * pull; a.fy += (b.y - a.y) * pull;
      b.fx += (a.x - b.x) * 0.5 / count; b.fy += (a.y - b.y) * 0.5 / count;
    }
    for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
      const a = nodes[i], b = nodes[j], dx = a.x - b.x, dy = a.y - b.y, d2 = dx * dx + dy * dy + 0.1;
      if (d2 > 25000) continue;
      const push = 130 / d2 + Math.max(0, (a.size + b.size + 5) / Math.sqrt(d2) - 1) * 0.35;
      a.fx += dx * push; a.fy += dy * push; b.fx -= dx * push; b.fy -= dy * push;
    }
    for (const n of nodes) {
      const move = Math.hypot(n.fx, n.fy), most = 40 * cool + 1, f = move > most ? most / move : 1;
      n.x += n.fx * f; n.y += n.fy * f;
    }
  }
  return { nodes, pairs, place };
}

/** A dot with one color per field: an equation that couples water and heat is half blue, half orange. */
function dot(n) {
  const g = SVG("g", { class: n.variable ? "node variable" : "node equation", transform: `translate(${n.x.toFixed(1)} ${n.y.toFixed(1)})` });
  g.append(SVG("circle", { r: n.size + 5, class: "target" }));
  if (n.variable || n.fields.length < 2) g.append(SVG("circle", { r: n.size, class: n.variable ? "" : n.fields[0] || "soil" }));
  else n.fields.forEach((field, i) => {
    const [a, b] = [i, i + 1].map(k => 2 * Math.PI * k / n.fields.length - Math.PI / 2), r = n.size + 1;
    g.append(SVG("path", { class: field, d: `M0 0L${r * Math.cos(a)} ${r * Math.sin(a)}A${r} ${r} 0 0 1 ${r * Math.cos(b)} ${r * Math.sin(b)}Z` }));
  });
  return g;
}

function buildMap() {
  const { nodes, pairs, place } = layout(), near = nodes.map(() => []);
  pairs.forEach(([i, j], k) => { near[i].push([j, k]); near[j].push([i, k]); });
  const svg = SVG("svg", { role: "img", "aria-label": "Map of the equations. The Equations and Web pages hold the same information as text." });
  const lines = pairs.map(([i, j]) => SVG("line", { x1: nodes[i].x, y1: nodes[i].y, x2: nodes[j].x, y2: nodes[j].y }));
  const dots = nodes.map(dot), names = SVG("g", { class: "names" }), tip = element("div", { class: "map-tip", hidden: "" }), panel = element("aside", { class: "map-panel" });
  const [gl, gd] = [SVG("g", { class: "lines" }), SVG("g", {})];
  gl.append(...lines); gd.append(...dots); svg.append(gl, gd, names);

  const extent = [0, 1].map(i => nodes.map(n => i ? n.y : n.x)).map(v => [Math.min(...v) - 40, Math.max(...v) + 40]);
  let view, selected = null, off = new Set();
  const scale = () => view.w / (svg.clientWidth || 1);                  // map units per pixel

  function show() {
    svg.setAttribute("viewBox", `${view.x} ${view.y} ${view.w} ${view.h}`);
    const s = scale(), taken = [], center = selected === null ? null : new Set([selected, ...near[selected].map(p => p[0])]);
    const order = nodes.map((n, i) => i).filter(i => center ? center.has(i) : nodes[i].variable || s < 0.3)
      .sort((a, b) => (b === selected) - (a === selected) || (nodes[b].count || 0) - (nodes[a].count || 0));
    names.replaceChildren();
    for (const i of order) {                                           // the most used names first; a name that would cover another waits for a closer view
      const n = nodes[i], size = (n.variable ? 12 : 11) * s, w = n.name.length * size * 0.54;
      const x = Math.max(view.x + w / 2, Math.min(view.x + view.w - w / 2, n.x)), box = [x - w / 2, n.y - n.size - size * 1.3, x + w / 2, n.y - n.size];
      if (n.x < view.x || n.x > view.x + view.w || n.y < view.y || n.y > view.y + view.h) continue;
      if (dots[i].classList.contains("dim")) continue;
      if (taken.some(t => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])) continue;
      if (!center && n.variable && n.count < 10 * (s - 0.4)) continue;
      taken.push(box);
      const text = SVG("text", { x, y: n.y - n.size - size * 0.3, "font-size": size, "stroke-width": 3 * s, class: n.variable ? "" : "equation" });
      text.textContent = n.name; names.append(text);
    }
  }
  function fit() {
    const w = extent[0][1] - extent[0][0], h = extent[1][1] - extent[1][0], k = Math.max(w / (svg.clientWidth || 1), h / (svg.clientHeight || 1));
    view = { w: k * svg.clientWidth, h: k * svg.clientHeight };
    view.x = (extent[0][0] + extent[0][1] - view.w) / 2; view.y = (extent[1][0] + extent[1][1] - view.h) / 2;
    show();
  }
  function zoom(factor, px = svg.clientWidth / 2, py = svg.clientHeight / 2) {
    const s = scale(), next = Math.min(3, Math.max(0.12, s * factor)) / s;
    view.x += px * s * (1 - next); view.y += py * s * (1 - next); view.w *= next; view.h *= next;
    show();
  }
  function light(i) {                                                  // what stands out: the neighbours of i, and the fields that are switched on
    const on = i === null ? null : new Set([i, ...near[i].map(p => p[0])]);
    const kept = i === null ? null : new Set(near[i].map(p => p[1]));
    nodes.forEach((n, k) => {
      const hiddenField = !n.variable && off.size && !n.fields.some(f => !off.has(f));
      dots[k].classList.toggle("dim", on ? !on.has(k) : Boolean(hiddenField) || Boolean(n.variable && off.size && near[k].every(p => !nodes[p[0]].fields.some(f => !off.has(f)))));
      dots[k].classList.toggle("chosen", k === i);
    });
    lines.forEach((l, k) => { l.classList.toggle("on", Boolean(kept?.has(k))); l.classList.toggle("dim", Boolean(kept && !kept.has(k))); });
  }
  function describe(id) {
    if (!id) {
      panel.replaceChildren(element("h2", {}, "How to read it"), element("p", {}, "Each dot is an equation. Its colors are the fields it belongs to, so a dot with two colors couples two fields."),
        element("p", {}, "Grey points are variables, with lines to the equations that contain them. A line straight between two equations means that one is derived from the other. Constants, time, and coordinates are left out, because they touch almost everything."),
        element("p", {}, "Select a dot or a name. Drag to move, scroll to zoom."));
      return;
    }
    const e = EQUATIONS[id];
    panel.replaceChildren(element("h2", {}, e ? nameOf(e) : [symbol(id), " ", V[id].name]), ...(e
      ? [element("p", { class: "quiet" }, `${e.domains.map(capital).join(", ")} · ${nodes[place[id]].links}`), element("div", { class: "formula" }, math(e.mathml, true)),
        element("p", {}, element("a", { href: `#/eq/${id}` }, "Full record"), " · ", element("a", { href: `#/web/${id}` }, "Web")),
        element("h3", {}, "Variables"), element("ul", {}, ...e.variables.map(v => element("li", {}, element("a", { href: `#/map/${v}` }, V[v].name))))]
      : [element("p", { class: "quiet" }, place[id] === undefined ? `in ${UNIVERSE.equations.filter(q => q.variables.includes(id)).length} equations` : nodes[place[id]].links), element("p", {}, element("a", { href: `#/web/${id}` }, "Web")), element("h3", {}, "Equations that contain it"),
        element("ul", {}, ...UNIVERSE.equations.filter(q => q.variables.includes(id)).map(q => element("li", {}, element("a", { href: `#/map/${q.id}` }, nameOf(q)))))]));
    panel.scrollTop = 0;
  }
  function select(id) {
    selected = place[id] ?? null;
    describe(id);
    light(selected);
    if (selected === null && V[id]) nodes.forEach((n, k) => dots[k].classList.toggle("dim", n.variable || !EQUATIONS[n.id].variables.includes(id)));   // a coordinate or a constant
    if (selected !== null) {
      const n = nodes[selected], group = [n, ...near[selected].map(p => nodes[p[0]])];
      if (scale() > 1.5) {                                              // a small screen: come closer to the item and its neighbours
        const [x, y] = [group.map(g => g.x), group.map(g => g.y)], k = Math.max((Math.max(...x) - Math.min(...x) + 80) / svg.clientWidth, (Math.max(...y) - Math.min(...y) + 80) / svg.clientHeight, 0.4);
        view = { w: k * svg.clientWidth, h: k * svg.clientHeight };
        view.x = (Math.min(...x) + Math.max(...x) - view.w) / 2; view.y = (Math.min(...y) + Math.max(...y) - view.h) / 2;
      }
      if (n.x < view.x || n.x > view.x + view.w || n.y < view.y || n.y > view.y + view.h) { view.x = n.x - view.w / 2; view.y = n.y - view.h / 2; }
    }
    show();
  }

  dots.forEach((d, i) => {
    d.addEventListener("pointerenter", () => {
      tip.replaceChildren(nodes[i].variable ? V[nodes[i].id].name : nodes[i].name, element("small", {}, nodes[i].links));
      const s = scale(), x = (nodes[i].x - view.x) / s;
      tip.style.left = `${Math.min(Math.max(x, 90), svg.clientWidth - 90)}px`; tip.style.top = `${(nodes[i].y - view.y) / s + 14}px`; tip.hidden = false;
      if (selected === null) light(i);
    });
    d.addEventListener("pointerleave", () => { tip.hidden = true; if (selected === null && !location.hash.split("/")[2]) light(null); });
  });
  let drag = null, dragged = false;
  svg.addEventListener("mousedown", e => { e.preventDefault(); document.activeElement?.blur(); });         // no text selection while dragging
  svg.addEventListener("contextmenu", e => { if (dragged || drag?.moved) e.preventDefault(); });             // a right click without dragging still opens the menu
  svg.addEventListener("pointerdown", e => { dragged = false; drag = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y, moved: false, node: dots.indexOf(e.target.closest(".node")) }; svg.setPointerCapture(e.pointerId); });
  svg.addEventListener("pointermove", e => {
    if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y, s = scale();
    if (Math.hypot(dx, dy) > 4) drag.moved = true;
    if (drag.moved) { view.x = drag.vx - dx * s; view.y = drag.vy - dy * s; tip.hidden = true; show(); }
  });
  svg.addEventListener("pointerup", e => { dragged = Boolean(drag?.moved); if (drag && !drag.moved && e.button === 0) location.hash = drag.node < 0 ? "#/map" : `#/map/${nodes[drag.node].id}`; drag = null; });
  svg.addEventListener("pointercancel", () => { drag = null; });
  svg.addEventListener("wheel", e => { e.preventDefault(); const r = svg.getBoundingClientRect(); zoom(Math.exp(e.deltaY * 0.0015), e.clientX - r.left, e.clientY - r.top); }, { passive: false });

  const keys = Object.keys(FIELDS).map(f => {
    const b = element("button", { type: "button", "aria-pressed": "true" }, element("span", { class: `key ${f}` }), `${capital(f === "solute" ? "solutes" : f)} (${UNIVERSE.equations.filter(e => e.domains.includes(f)).length})`);
    b.addEventListener("click", () => {
      if (off.has(f)) off.delete(f); else off.add(f);
      if (off.size === Object.keys(FIELDS).length) off.clear();
      keys.forEach((k, i) => k.setAttribute("aria-pressed", String(!off.has(Object.keys(FIELDS)[i]))));
      if (selected !== null || location.hash.split("/")[2]) location.hash = "#/map"; else { light(null); show(); }
    });
    return b;
  });
  const tool = (text, label, action) => { const b = element("button", { type: "button", "aria-label": label }, text); b.addEventListener("click", action); return b; };
  const bar = element("div", { class: "map-bar" }, ...keys, element("span", { class: "quiet" }, element("span", { class: "key soil" }), "soil only"),
    goTo("map"), tool("+", "Zoom in", () => zoom(0.7)), tool("−", "Zoom out", () => zoom(1.4)), tool("Whole map", "Show the whole map", fit));
  $("map").replaceChildren(bar, element("div", { class: "map-field" }, svg, tip), panel);
  fit();
  let size = svg.clientWidth;
  new ResizeObserver(() => { if (svg.clientWidth && svg.clientWidth !== size) { size = svg.clientWidth; fit(); } }).observe(svg);
  return { select };
}

function renderMap(id) {
  document.title = "Map | Soil Physics Universe";
  chart ||= buildMap();
  chart.select(V[id] || EQUATIONS[id] ? id : undefined);
}
