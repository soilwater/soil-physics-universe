// The wheel: every equation of the collection is a mark on a ring, grouped by subject area, and the variable at the
// center has a line to each equation that contains it. Nothing is selected or ranked: the wheel shows all of them.

const AREAS = [...new Set(UNIVERSE.equations.map(e => e.area))];             // the subject areas, in the order of the files
const USERS = {};                                                           // variable -> the equations that contain it
for (const e of UNIVERSE.equations) for (const v of e.variables) (USERS[v] ||= []).push(e);
const RING = { hub: 110, in: 340, out: 362, has: 372, label: 404,           // radii, in the units of the drawing
  gap: 2.2, line: 25 };                                                     // degrees between two areas; height of one line of a label
RING.step = (360 - RING.gap * AREAS.length) / UNIVERSE.equations.length;    // degrees for one equation
const wheel = { variable: null, pinned: null, ticks: [], svg: null, card: null, list: null };

const rad = degrees => degrees * Math.PI / 180;
const point = (r, degrees) => `${(r * Math.cos(rad(degrees))).toFixed(1)} ${(r * Math.sin(rad(degrees))).toFixed(1)}`;
const safe = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const small = () => matchMedia("(max-width: 760px)").matches;

/** A long name of a subject area in two lines, broken at the space nearest to its middle. */
function twoLines(name) {
  if (name.length <= 16 || !name.includes(" ")) return [name];
  const spaces = [...name].flatMap((c, i) => c === " " ? [i] : []);
  const at = spaces.reduce((best, i) => Math.abs(i - name.length / 2) < Math.abs(best - name.length / 2) ? i : best);
  return [name.slice(0, at), name.slice(at + 1)];
}

function renderWheel(id) {
  if (!USERS[id]) id = "theta";
  const mine = USERS[id], name = V[id].name.replace(/ \(.*\)$/, ""), has = e => e.variables.includes(id);
  if (!mine.some(e => e.id === wheel.pinned)) wheel.pinned = mine.length === 1 ? mine[0].id : null;        // a single equation is shown at once
  wheel.variable = id;
  document.title = `${name} | Wheel | Soil Physics Universe`;
  const areas = AREAS.map(area => {                                         // in each area, the equations that contain the variable come first
    const members = UNIVERSE.equations.filter(e => e.area === area);
    return { name: area, with: members.filter(has), members: [...members.filter(has), ...members.filter(e => !has(e))] };
  });
  const where = areas.filter(area => area.with.length);

  const labels = [];
  let angle = -90, out = "";                                                // the first area starts at the top and they run clockwise
  wheel.ticks = [];
  for (const area of areas) {
    const start = angle;
    for (const e of area.members) {
      const mid = angle + RING.step / 2, linked = has(e), i = wheel.ticks.length;
      wheel.ticks.push({ e, from: angle, to: angle + RING.step, mid, linked });
      if (linked) out += `<path class="spoke" data-i="${i}" d="M${point(RING.hub, mid)}L${point(RING.in - 4, mid)}"/>`;
      out += `<path class="tick${linked ? " has" : ""}" data-i="${i}" d="M${point(RING.in, mid)}L${point(linked ? RING.has : RING.out, mid)}"/>`;
      angle += RING.step;
    }
    labels.push({ area, mid: (start + angle) / 2 });
    angle += RING.gap;
  }
  out += placeLabels(labels) + `<circle class="hub" r="${RING.hub}"/><foreignObject x="${-RING.hub + 14}" y="${-RING.hub + 14}" width="${2 * RING.hub - 28}" height="${2 * RING.hub - 28}">`
    + `<div xmlns="http://www.w3.org/1999/xhtml" class="center${name.length > 44 ? " long" : ""}"><span>${safe(name)}</span><math>${V[id].mathml}</math></div></foreignObject>`;
  const svg = wheel.svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  for (const [k, v] of Object.entries({ class: `wheel-ring${mine.length <= 10 ? " few" : ""}`, role: "img", "aria-labelledby": "wheel-lead",
    viewBox: small() ? "-390 -390 780 780" : "-640 -480 1280 960" })) svg.setAttribute(k, v);
  svg.innerHTML = out;

  const tip = element("p", { class: "wheel-tip", hidden: "" });
  const lead = element("p", { class: "lead", id: "wheel-lead" }, element("strong", {}, V[id].name), ` is in ${mine.length} of the ${UNIVERSE.equations.length} equations, `,
    where.length > 1 ? `across ${where.length} of the ${areas.length} subject areas.` : mine.length > 1 ? `all in ${where[0].name}.` : `in ${where[0].name}.`,
    " Each mark on the ring is one equation, and a line joins the center to every equation that contains this variable.");
  wheel.card = element("div", { class: "wheel-card" });
  wheel.list = element("div", { class: "wheel-list" }, ...where.flatMap(area => [element("h3", {}, area.name),
    element("ul", {}, ...area.with.map(e => element("li", {}, element("a", { href: `#/eq/${e.id}`, "data-equation": e.id }, nameOf(e)))))]));
  $("wheel").replaceChildren(element("div", { class: "wheel" },
    element("div", { class: "wheel-main" }, goTo("wheel", Object.keys(USERS).map(v => [V[v].name, v, "variable"]), "Find a variable"), lead, element("div", { class: "wheel-stage" }, svg, tip)),
    element("div", { class: "wheel-side" }, wheel.card, element("div", { class: "wheel-listing" }, element("h2", {}, "Equations that contain it"), wheel.list))));

  svg.addEventListener("pointermove", event => {
    const i = tickAt(event);
    markWheel(i);
    svg.style.cursor = i >= 0 ? "pointer" : "";
    tip.hidden = i < 0;
    if (i < 0) return;
    const t = wheel.ticks[i], stage = svg.parentNode.getBoundingClientRect();
    tip.replaceChildren(t.e.name + (t.e.known_as ? ` (${t.e.known_as})` : ""), element("small", {}, t.e.area + (t.linked ? "" : " · does not contain this variable")));
    tip.style.left = `${Math.max(Math.min(event.clientX - stage.left + 14, stage.width - tip.offsetWidth - 4), 4)}px`;
    tip.style.top = `${event.clientY - stage.top + 16}px`;
  });
  svg.addEventListener("pointerleave", () => { markWheel(); tip.hidden = true; });
  svg.addEventListener("click", event => {
    const i = tickAt(event);
    pinEquation(i >= 0 && wheel.ticks[i].e.id !== wheel.pinned ? wheel.ticks[i].e.id : null);            // a click on the same mark, or beside the marks, lets go
    if (i >= 0 && matchMedia("(max-width: 1150px)").matches) wheel.card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  });
  wheel.list.addEventListener("click", event => {
    const row = event.target.closest("[data-equation]");
    if (!row || event.ctrlKey || event.metaKey || event.shiftKey) return;   // with a key held, the link opens the record as usual
    event.preventDefault();
    pinEquation(row.dataset.equation === wheel.pinned ? null : row.dataset.equation);
  });
  const light = event => {                                                  // pointing at a name in the list shows its line
    const row = event.target.closest?.("[data-equation]"), on = event.type === "mouseover" || event.type === "focusin";
    markWheel(row && on ? wheel.ticks.findIndex(t => t.e.id === row.dataset.equation) : -1);
  };
  for (const type of ["mouseover", "mouseout", "focusin", "focusout"]) wheel.list.addEventListener(type, light);
  pinEquation(wheel.pinned);
}

/** The names of the areas sit outside the ring, each on the side of its area. Those of one side are moved apart until none overlap. */
function placeLabels(labels) {
  let out = "";
  for (const side of [1, -1]) {
    const mine = labels.filter(l => (Math.cos(rad(l.mid)) >= 0) === (side > 0)).map(l => {
      const n = l.area.with.length;
      const lines = twoLines(l.area.name).map(text => ({ text })).concat(n ? [{ text: `${n} ${n === 1 ? "equation" : "equations"}`, count: true }] : []);
      return { ...l, lines, y: RING.label * Math.sin(rad(l.mid)), h: lines.length * RING.line + 12 };
    }).sort((a, b) => a.y - b.y);
    for (let i = 1; i < mine.length; i++) mine[i].y = Math.max(mine[i].y, mine[i - 1].y + (mine[i - 1].h + mine[i].h) / 2);
    const last = mine.at(-1);
    if (last && last.y + last.h / 2 > 474) last.y = 474 - last.h / 2;
    for (let i = mine.length - 2; i >= 0; i--) mine[i].y = Math.min(mine[i].y, mine[i + 1].y - (mine[i].h + mine[i + 1].h) / 2);
    for (const l of mine) {
      const x = side * Math.max(Math.abs(RING.label * Math.cos(rad(l.mid))), Math.sqrt(Math.max(RING.label ** 2 - l.y ** 2, 0)), 30);
      const top = l.y - (l.lines.length - 1) * RING.line / 2 + 7;
      out += `<path class="leader" d="M${point(RING.has + 5, l.mid)}L${(x - side * 8).toFixed(1)} ${l.y.toFixed(1)}"/>`
        + `<text class="label${l.area.with.length ? "" : " empty"}" text-anchor="${side > 0 ? "start" : "end"}">`
        + l.lines.map((line, k) => `<tspan${line.count ? ' class="count"' : ""} x="${x.toFixed(1)}" y="${(top + k * RING.line).toFixed(1)}">${safe(line.text)}</tspan>`).join("") + "</text>";
    }
  }
  return out;
}

/** The mark under the pointer. Inside the ring, the nearest line if one is close. */
function tickAt(event) {
  const box = wheel.svg.getBoundingClientRect(), view = wheel.svg.viewBox.baseVal;
  const scale = Math.max(view.width / box.width, view.height / box.height);
  const x = (event.clientX - box.left - box.width / 2) * scale, y = (event.clientY - box.top - box.height / 2) * scale, r = Math.hypot(x, y);
  if (r < RING.hub || r > RING.has + 12) return -1;
  let a = Math.atan2(y, x) * 180 / Math.PI;
  if (a < -90) a += 360;
  if (r >= RING.in - 14) return wheel.ticks.findIndex(t => a >= t.from && a < t.to);
  let best = -1, far = 2.5;
  wheel.ticks.forEach((t, i) => { if (t.linked && Math.abs(t.mid - a) < far) { far = Math.abs(t.mid - a); best = i; } });
  return best;
}

/** Shows the equation in the panel, and the one under the pointer, on the ring and in the list. */
function markWheel(hot = -1) {
  const svg = wheel.svg;
  svg.querySelectorAll(".hot, .pinned").forEach(n => n.classList.remove("hot", "pinned"));
  for (const [i, name] of [[wheel.ticks.findIndex(t => t.e.id === wheel.pinned), "pinned"], [hot, "hot"]]) {
    if (i >= 0) svg.querySelectorAll(`[data-i="${i}"]`).forEach(n => { n.classList.add(name); svg.append(n); });
  }
  svg.append(svg.querySelector(".hub"), svg.querySelector("foreignObject"));          // the center stays on top of the lines
  for (const a of wheel.list.querySelectorAll("a")) a.toggleAttribute("aria-current", a.dataset.equation === wheel.pinned);
}

function pinEquation(id) {
  const e = EQUATIONS[id];
  wheel.pinned = e ? id : null;
  markWheel();
  wheel.card.replaceChildren(...(!e ? [element("p", { class: "quiet" }, "Select a mark on the ring, or a name below, to see the equation.")] : [
    element("h2", {}, e.name),
    element("p", { class: "quiet" }, [e.known_as, e.area, e.topic === e.area ? "" : e.topic].filter(Boolean).join(" · ")),
    element("div", { class: "formula" }, math(e.mathml, true)),
    element("h3", {}, "Variables"),
    element("ul", {}, ...e.variables.map(v => element("li", {}, symbol(v),
      v === wheel.variable ? element("strong", {}, V[v].name) : element("a", { href: `#/wheel/${v}` }, V[v].name)))),
    element("p", {}, element("a", { href: `#/eq/${e.id}` }, "Open the full record"))]));
  const row = wheel.list.querySelector("[aria-current]");
  if (row && !small()) row.scrollIntoView({ block: "nearest" });
}

document.addEventListener("keydown", event => {
  if (event.key === "Escape" && wheel.pinned && !$("wheel").hidden && !document.querySelector("#wheel .places:not([hidden])")) pinEquation(null);
});
matchMedia("(max-width: 760px)").addEventListener("change", () => { if (!$("wheel").hidden) renderWheel(wheel.variable); });     // a small screen draws the ring without the names
