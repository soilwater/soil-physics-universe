// The map: every equation is a light, every variable that two or more equations share is a small grey point between them.
// Position has a meaning: an equation lies between the fields it belongs to, and near those that share its variables.
// The layout starts from the same numbers every time, so the map always looks the same. The opening page uses it flat; the map page in depth.

const FIELDS = { water: [0, 0, 0], heat: [620, -250, -320], gas: [430, 400, 300], solute: [-560, 330, 240] };     // where each field has its center
const SOIL = [-470, -360, -260];
const GLOW = { water: "#4a9df5", heat: "#f5813f", gas: "#c45fb6", solute: "#1fc7a2", soil: "#93a3a8" };            // the colors of the opening page, for a dark sky
let chart = null;

function layout(depth = false) {
  let seed = 7;
  const random = () => (seed = seed * 16807 % 2147483647) / 2147483647 - 0.5;
  const nodes = UNIVERSE.equations.map(e => {
    const fields = Object.keys(FIELDS).filter(f => e.domains.includes(f));
    const places = fields.length ? fields.map(f => FIELDS[f]) : [SOIL];
    const home = [0, 1, 2].map(i => depth || i < 2 ? places.reduce((s, p) => s + p[i], 0) / places.length : 0);
    return { id: e.id, name: e.name, fields, home, size: 8, x: home[0] + 260 * random(), y: home[1] + 260 * random(), z: depth ? home[2] + 260 * random() : 0 };
  });
  const links = [], count = {};
  for (const e of UNIVERSE.equations) for (const v of e.variables) count[v] = (count[v] || 0) + 1;
  UNIVERSE.equations.forEach((e, i) => e.variables.forEach(v => {
    if (count[v] > 1 && !["constant", "coordinate"].includes(V[v].kind)) links.push([i, v]);       // pi and time would tie everything to everything
  }));
  for (const v of new Set(links.map(l => l[1]))) {
    const own = links.filter(l => l[1] === v).map(l => nodes[l[0]]), mean = k => own.reduce((s, n) => s + n[k], 0) / own.length;
    nodes.push({ id: v, name: V[v].name.replace(/ \(.*\)/, ""), variable: true, count: count[v], size: 2 + Math.sqrt(count[v]) * 0.7,
      x: mean("x") + random(), y: mean("y") + random(), z: depth ? mean("z") + random() : 0 });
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
    n.many = many;
    n.links = `${n.variable ? "in" : "linked to"} ${many > 0 ? many : "no"} ${other}equation${many === 1 ? "" : "s"}`;
  });

  const steps = 260;
  for (let step = 0; step < steps; step++) {
    const cool = 1 - step / steps;
    for (const n of nodes) { n.fx = n.home ? (n.home[0] - n.x) * 0.035 : 0; n.fy = n.home ? (n.home[1] - n.y) * 0.035 : 0; n.fz = n.home ? (n.home[2] - n.z) * 0.035 : 0; }
    for (const [i, j] of pairs) {
      const a = nodes[i], b = nodes[j], count = b.count || 4, pull = 0.1 / Math.sqrt(count);
      a.fx += (b.x - a.x) * pull; a.fy += (b.y - a.y) * pull; a.fz += (b.z - a.z) * pull;
      b.fx += (a.x - b.x) * 0.5 / count; b.fy += (a.y - b.y) * 0.5 / count; b.fz += (a.z - b.z) * 0.5 / count;
    }
    for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
      const a = nodes[i], b = nodes[j], dx = a.x - b.x, dy = a.y - b.y, dz = a.z - b.z, d2 = dx * dx + dy * dy + dz * dz + 0.1;
      if (d2 > 25000) continue;
      const push = 130 / d2 + Math.max(0, (a.size + b.size + 5) / Math.sqrt(d2) - 1) * 0.35;
      a.fx += dx * push; a.fy += dy * push; a.fz += dz * push; b.fx -= dx * push; b.fy -= dy * push; b.fz -= dz * push;
    }
    for (const n of nodes) {
      const move = Math.hypot(n.fx, n.fy, n.fz), most = 40 * cool + 1, f = move > most ? most / move : 1;
      n.x += n.fx * f; n.y += n.fy * f; n.z += n.fz * f;
    }
  }
  return { nodes, pairs, place };
}

/** A soft light of one color, drawn once and then stamped behind every equation. */
function glowSprite(color) {
  const s = document.createElement("canvas"); s.width = s.height = 64;
  const p = s.getContext("2d"), g = p.createRadialGradient(32, 32, 0, 32, 32, 32);
  g.addColorStop(0, color); g.addColorStop(1, "transparent"); p.fillStyle = g; p.fillRect(0, 0, 64, 64);
  return s;
}

function buildMap() {
  const { nodes, pairs, place } = layout(true), near = nodes.map(() => []);
  pairs.forEach(([i, j], k) => { near[i].push([j, k]); near[j].push([i, k]); });
  const middle = ["x", "y", "z"].map(k => { const v = nodes.map(n => n[k]); return (Math.min(...v) + Math.max(...v)) / 2; });
  const spread = nodes.map(n => Math.hypot(n.x - middle[0], n.y - middle[1], n.z - middle[2])).sort((a, b) => a - b), radius = spread[Math.floor(spread.length * 0.99)];     // a few points far out do not shrink the rest
  const canvas = element("canvas", { tabindex: "0", role: "img", "aria-label": "Map of the equations in three dimensions. Drag to turn it, scroll to zoom, select a point to read it. The Equations and Web pages hold the same information as text." });
  const pen = canvas.getContext("2d"), tip = element("div", { class: "map-tip", "aria-hidden": "true" }), panel = element("aside", { class: "map-panel", "aria-label": "The selected point", hidden: "" });
  const lights = Object.fromEntries(Object.entries(GLOW).map(([f, c]) => [f, glowSprite(c)]));
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const specks = Array.from({ length: 320 }, (_, i) => ({ x: Math.abs(Math.sin(i * 91.7) * 43758.5 % 1), y: Math.abs(Math.sin(i * 12.9) * 24634.6 % 1), far: Math.abs(Math.sin(i * 3.3) * 9631.1 % 1), phase: i % 7 }));
  const font = getComputedStyle(document.body).fontFamily;
  const members = Object.fromEntries(Object.keys(FIELDS).map(f => [f, nodes.filter(n => n.fields?.length === 1 && n.fields[0] === f)])), clouds = { water: 0, heat: 0, gas: 0, solute: 0 };
  nodes.forEach((n, i) => {                                             // nothing chosen by hand: a point is as large as it is connected, so the hubs emerge by themselves
    n.glow = 0; n.show = 1;
    n.weight = n.variable ? 0.32 * n.count ** 0.4 : 0.75 + 0.1 * Math.sqrt(near[i].length);
  });

  const home = { yaw: 0, pitch: 0, zoom: 1, pivot: [...middle] };      // from the front, as on the opening page
  const cam = structuredClone(home), aim = structuredClone(home);
  const STEP = 4200, REST = 1500;                                       // ms: one step of the walk; the pause after a touch before the map moves by itself
  let web = 1;                                                          // the strength of the links, from the slider
  let W = 1, H = 1, CX = 0.5, free = 1, scale = 1, hovered = null, selected = null, marked = null, off = new Set(), touched = -1e9, spin = 0, running = false, last = 0, clock = 0;
  let kin = null;                                                       // with an equation selected: the other equations that share one of its variables
  let paused = false, moved = 0;                                        // the pause button; moved is the clock of the motions of its own, stopped by the pause
  const still = () => calm.matches || paused;
  let walker = place.profile_water_balance ?? 0, via = null, trail = null, walked = -STEP + 900, sway = null, phase = 0;

  // ---- looking at it -----------------------------------------------------------------------------
  const axes = () => {                                                  // the directions of the screen, in the coordinates of the map
    const cy = Math.cos(cam.yaw), sy = Math.sin(cam.yaw), cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch);
    return { right: [cy, 0, sy], down: [sy * sp, cp, -cy * sp], back: [-sy * cp, sp, cy * cp] };
  };
  function project() {
    const { right, down, back } = axes(), eye = radius * 3.2, bob = calm.matches ? 0 : 1;      // the bob follows moved, so a pause holds it where it is
    scale = Math.min(free * 0.48, H * 0.52) / radius * cam.zoom;
    const unit = 1.25 * Math.max(1.7, Math.min(3.6, Math.min(free * 0.48, H * 0.52) / radius * 4.2)) * Math.min(2.6, Math.sqrt(Math.max(1, cam.zoom)));
    nodes.forEach((n, i) => {
      const x = n.x - cam.pivot[0], y = n.y - cam.pivot[1], z = n.z - cam.pivot[2];
      n.depth = x * back[0] + y * back[1] + z * back[2];
      n.f = eye / (eye + n.depth);
      n.sx = CX + (x * right[0] + y * right[1] + z * right[2]) * n.f * scale;
      n.sy = H / 2 + (x * down[0] + y * down[1] + z * down[2]) * n.f * scale + bob * 2.5 * Math.sin(moved / 1900 + i);
      n.unit = unit * n.f; n.r = n.unit * n.weight;
    });
  }
  const visible = (i, f = off) => {                                     // not switched off with the buttons of the fields
    const n = nodes[i];
    if (marked) return n.variable ? false : marked.has(i);
    if (!f.size) return true;
    return n.variable ? near[i].some(([k]) => nodes[k].fields.some(x => !f.has(x))) : n.fields.some(x => !f.has(x));
  };
  const resting = () => selected === null && hovered === null && !drag && !marked && clock - touched > REST;
  const focus = () => selected ?? hovered ?? (resting() ? walker : null);

  function walk() {                                                     // as on the opening page: equation -> a variable it contains -> another equation with that variable
    const from = walker, steps = near[from].map(p => p[0]).filter(v => !nodes[v].variable || near[v].length > 1);
    const anywhere = () => { const all = UNIVERSE.equations.map((e, i) => i).filter(i => visible(i)); return all[Math.floor(Math.random() * all.length)]; };
    trail = null; via = null;
    if (!steps.length || !visible(from)) { walker = anywhere(); return; }
    const next = steps[Math.floor(Math.random() * steps.length)];
    if (!nodes[next].variable) { walker = next; return; }
    const ends = near[next].map(p => p[0]).filter(i => i !== from && !nodes[i].variable && visible(i));
    if (!ends.length) { walker = anywhere(); return; }
    via = next; walker = ends[Math.floor(Math.random() * ends.length)];
    trail = { path: [from, via, walker], start: clock };
  }

  function draw() {
    pen.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
    pen.clearRect(0, 0, W, H);
    const time = calm.matches ? 0 : moved, drift = [Math.sin(time / 7000), Math.sin(time / 11000 + 1)];
    pen.fillStyle = "#cfe0e4";
    for (const s of specks) {                                           // the faint specks far behind are only sky
      pen.globalAlpha = (0.2 + 0.45 * s.far) * (0.75 + 0.25 * Math.sin(time / 1400 + s.phase));
      const x = ((s.x - cam.yaw * 0.02 * s.far) % 1 + 1) % 1, y = ((s.y + cam.pitch * 0.02 * s.far) % 1 + 1) % 1, r = 0.8 + 0.8 * s.far;
      pen.fillRect(x * W + drift[0] * 4 * s.far, y * H + drift[1] * 4 * s.far, r, r);
    }
    project();
    const at = focus(), lit = at === null ? null : new Set([at, ...near[at].map(p => p[0])]), strong = at === null ? null : new Set(near[at].map(p => p[1]));
    if (at === walker && via !== null) lit.add(via);
    const ease = calm.matches ? 1 : 0.12;
    nodes.forEach((n, i) => {
      n.glow += ((lit?.has(i) ? 1 : 0) - n.glow) * ease;
      n.show += ((!visible(i) ? 0.12 : selected === null || lit.has(i) ? 1 : kin?.has(i) ? 0.7 : 0.03) - n.show) * ease;      // a selection keeps only its own links
    });
    const fog = n => Math.max(0.6, Math.min(1, 0.85 - n.depth / radius * 0.3));      // nearer is a little brighter

    pen.globalAlpha = 1; pen.lineWidth = 0.7; pen.globalCompositeOperation = "lighter";      // where many lines cross, they add up to a brighter web
    const dim = off.size || marked || selected !== null ? 0.35 : 1, bundles = {};
    pairs.forEach(([i, j], k) => {
      const a = nodes[i], b = nodes[j], d = (a.depth + b.depth) / 2, band = d > radius * 0.25 ? 0 : d > -radius * 0.25 ? 1 : 2;
      if (strong?.has(k) || Math.min(a.show, b.show) < 0.2) return;
      (bundles[band] ||= []).push(k);
    });
    for (const [key, ks] of Object.entries(bundles)) {                  // in three depths, a little fainter far away
      pen.strokeStyle = `rgba(185,212,220,${[0.075, 0.1, 0.13][key] * dim * web})`; pen.beginPath();
      for (const k of ks) { const [i, j] = pairs[k]; pen.moveTo(nodes[i].sx, nodes[i].sy); pen.lineTo(nodes[j].sx, nodes[j].sy); }
      pen.stroke();
    }
    pen.globalCompositeOperation = "source-over";
    if (at !== null) {                                                  // the links of the chosen point, and on to the equations that share its variables
      pen.strokeStyle = `rgba(150,185,195,${(selected !== null ? 0.3 : 0.16) * nodes[at].glow})`; pen.lineWidth = 0.7; pen.beginPath();
      for (const [v] of near[at]) if (nodes[v].variable) for (const [k] of near[v].slice(0, selected !== null ? Infinity : 40)) { pen.moveTo(nodes[v].sx, nodes[v].sy); pen.lineTo(nodes[k].sx, nodes[k].sy); }
      pen.stroke();
      for (const [v] of near[at]) {
        const main = v === via && at === walker;
        pen.strokeStyle = `rgba(225,240,243,${(main || selected !== null ? 0.85 : 0.42) * nodes[at].glow})`; pen.lineWidth = main || selected !== null ? 1.5 : 1;
        pen.beginPath(); pen.moveTo(nodes[at].sx, nodes[at].sy); pen.lineTo(nodes[v].sx, nodes[v].sy); pen.stroke();
      }
    }

    const order = nodes.map((n, i) => i).sort((a, b) => nodes[b].depth - nodes[a].depth);      // far first
    pen.globalCompositeOperation = "lighter";
    for (const [f, own] of Object.entries(members)) {                   // a faint cloud behind each field
      const mean = k => own.reduce((s, n) => s + n[k], 0) / own.length, r = scale * 620;
      clouds[f] += ((off.has(f) || selected !== null ? 0.02 : 0.13) - clouds[f]) * ease;
      pen.globalAlpha = clouds[f]; pen.drawImage(lights[f], mean("sx") - r, mean("sy") - r * 0.8, 2 * r, 1.6 * r);
    }
    for (const i of order) {
      const n = nodes[i];
      if (n.variable) continue;
      const r = n.r * (6 + 5 * n.glow);
      pen.globalAlpha = (0.3 + 0.35 * n.glow) * n.show * fog(n); pen.drawImage(lights[n.fields[0] || "soil"], n.sx - r, n.sy - r, 2 * r, 2 * r);
    }
    if (trail) {                                                        // a light that runs along the step of the walk
      const s = (clock - trail.start) / 600, k = Math.floor(s);
      if (k > 1 || at !== walker) trail = null;
      else {
        const a = nodes[trail.path[k]], b = nodes[trail.path[k + 1]], f = s - k, r = a.unit * 5, x = a.sx + (b.sx - a.sx) * f, y = a.sy + (b.sy - a.sy) * f;
        pen.globalAlpha = 1; pen.drawImage(lights.soil, x - r, y - r, 2 * r, 2 * r);
        pen.fillStyle = "#fff"; pen.beginPath(); pen.arc(x, y, a.unit * 0.7, 0, 7); pen.fill();
      }
    }
    pen.globalCompositeOperation = "source-over";
    for (const i of order) {
      const n = nodes[i], r = n.r * (1 + 0.7 * n.glow) * (i === at ? 1.35 : 1);
      pen.globalAlpha = Math.min(1, n.variable ? 0.45 + 0.4 * Math.min(1, n.count / 60) + 0.45 * n.glow : 0.82 + 0.18 * n.glow) * n.show * (n.glow > 0.5 ? 1 : fog(n));
      if (n.variable || n.fields.length < 2 || r < 1.5) { pen.fillStyle = n.variable ? "#a9bcc2" : GLOW[n.fields[0] || "soil"]; pen.beginPath(); pen.arc(n.sx, n.sy, r, 0, 7); pen.fill(); }
      else n.fields.forEach((f, k) => {
        pen.fillStyle = GLOW[f]; pen.beginPath(); pen.moveTo(n.sx, n.sy);
        pen.arc(n.sx, n.sy, r, 2 * Math.PI * k / n.fields.length - Math.PI / 2, 2 * Math.PI * (k + 1) / n.fields.length - Math.PI / 2); pen.fill();
      });
      if (i === selected) { pen.globalAlpha = 1; pen.strokeStyle = "#fff"; pen.lineWidth = 1.5; pen.beginPath(); pen.arc(n.sx, n.sy, r + 3, 0, 7); pen.stroke(); }
    }
    pen.globalAlpha = 1;
    if (selected !== null) names(at, lit); else if (at === null && cam.zoom > 1.25) names(null, null);
    label(hovered ?? at);
    readout(hovered ?? selected);
  }

  function names(at, lit) {                                             // the most used names first; a name that would cover another waits for a closer view
    const taken = [], cut = 42 / cam.zoom ** 1.5;
    const order = nodes.map((n, i) => i).filter(i => lit ? lit.has(i) && i !== at : nodes[i].show > 0.5 && (nodes[i].variable ? nodes[i].count >= cut : cam.zoom > 3.2) && nodes[i].depth < radius * 0.2)
      .sort((a, b) => (nodes[b].count || 0) - (nodes[a].count || 0) || nodes[a].depth - nodes[b].depth);
    pen.textAlign = "center"; pen.lineJoin = "round";
    if (at !== null) { const n = nodes[at]; taken.push([n.sx - 20, n.sy - 60, n.sx + 280, n.sy]); }      // where the label of the chosen point goes
    for (const i of order.slice(0, 80)) {
      const n = nodes[i], size = n.variable ? 12 : 11.5;
      pen.font = `${n.variable ? 600 : 400} ${size}px ${font}`;
      const w = pen.measureText(n.name).width, x = Math.max(w / 2 + 4, Math.min(W - w / 2 - 4, n.sx)), y = n.sy - n.r - 5;
      const box = [x - w / 2 - 2, y - size, x + w / 2 + 2, y + 3];
      if (y < size || y > H || taken.some(t => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])) continue;
      taken.push(box);
      pen.strokeStyle = "rgba(11,19,22,0.92)"; pen.lineWidth = 4; pen.strokeText(n.name, x, y);
      pen.fillStyle = n.variable ? "#eaf1f2" : "#c6d5d9"; pen.fillText(n.name, x, y);
    }
  }

  function label(at) {                                                  // the name of the point in the light, as on the opening page
    tip.classList.toggle("on", at !== null);
    if (at === null) return;
    const n = nodes[at], key = `${at} ${at === walker ? via : ""}`;
    if (tip.dataset.key !== key) {
      tip.dataset.key = key;
      tip.replaceChildren(n.variable ? V[n.id].name : n.name, element("small", {}, n.links + (at === walker && via !== null ? `, here through ${nodes[via].name.toLowerCase()}` : "")));
    }
    const w = tip.offsetWidth, h = tip.offsetHeight;
    tip.style.transform = `translate(${Math.max(8, Math.min(W - w - 8, n.sx + 14))}px, ${Math.max(8, Math.min(H - h - 8, n.sy - h - 10))}px)`;
  }

  function tick(now) {
    const dt = Math.min(50, now - (last || now)); last = now; clock += dt; if (!paused) moved += dt;
    if ($("map").hidden || document.hidden) { running = false; return; }
    if (spin && !drag) { aim.yaw += spin * dt; spin *= 0.94; if (Math.abs(spin) < 1e-5) spin = 0; }
    if (resting() && !spin && !paused) {
      if (clock - walked > STEP) { walked = clock; walk(); }
      if (!still()) {                                              // a slow sway of its own, around where it was left
        if (sway === null) sway = aim.yaw - 0.2 * Math.sin(phase);
        phase += dt / 9000; aim.yaw = sway + 0.2 * Math.sin(phase);
      }
    } else sway = null;
    const ease = calm.matches ? 1 : 0.14;
    for (const k of ["yaw", "pitch", "zoom"]) cam[k] += (aim[k] - cam[k]) * ease;
    for (let k = 0; k < 3; k++) cam.pivot[k] += (aim.pivot[k] - cam.pivot[k]) * ease;
    draw();
    requestAnimationFrame(tick);
  }
  function wake() { if (!running) { running = true; last = 0; requestAnimationFrame(tick); } }

  // ---- reading it --------------------------------------------------------------------------------
  function describe(id) {
    panel.hidden = !id; frame();
    if (!id) return;
    const e = EQUATIONS[id], close = element("a", { class: "map-close", href: "#/map", "aria-label": "Close" }, "×");
    panel.replaceChildren(close, element("h2", {}, e ? nameOf(e) : [symbol(id), " ", V[id].name]), ...(e
      ? [element("p", { class: "quiet" }, `${e.domains.map(capital).join(", ")} · ${nodes[place[id]].links}`), element("div", { class: "formula" }, math(e.mathml, true)),
        element("p", {}, element("a", { href: `#/eq/${id}` }, "Full record"), " · ", element("a", { href: `#/web/${id}` }, "Web")),
        element("h3", {}, "Variables"), element("ul", {}, ...e.variables.map(v => element("li", {}, element("a", { href: `#/map/${v}` }, V[v].name))))]
      : [element("p", { class: "quiet" }, place[id] === undefined ? `in ${UNIVERSE.equations.filter(q => q.variables.includes(id)).length} equations` : nodes[place[id]].links), element("p", {}, element("a", { href: `#/web/${id}` }, "Web")), element("h3", {}, "Equations that contain it"),
        element("ul", {}, ...UNIVERSE.equations.filter(q => q.variables.includes(id)).map(q => element("li", {}, element("a", { href: `#/map/${q.id}` }, nameOf(q)))))]));
    panel.scrollTop = 0;
  }
  function select(id) {
    selected = place[id] ?? null; hovered = null; touched = clock;
    kin = selected === null || nodes[selected].variable ? null : new Set(near[selected].flatMap(([v]) => nodes[v].variable ? near[v].map(p => p[0]) : []));
    marked = selected === null && V[id] ? new Set(UNIVERSE.equations.map((e, i) => e.variables.includes(id) ? i : -1).filter(i => i >= 0)) : null;     // a coordinate or a constant
    describe(id);
    if (selected !== null) {                                            // fly to it, and turn around it from now on
      const n = nodes[selected];
      aim.pivot = [n.x, n.y, n.z]; aim.zoom = Math.max(cam.zoom, n.variable && n.count > 30 ? 1.6 : 2.4);
    }
    wake();
  }
  function reset() { Object.assign(aim, structuredClone(home)); spin = 0; phase = 0; sway = null; touched = -1e9; if (selected !== null || marked) location.hash = "#/map"; }
  function zoom(factor, px = CX, py = H / 2) {                       // keeps the point under the pointer in place
    const before = scale, next = Math.min(12, Math.max(0.35, aim.zoom * factor)), after = before * next / cam.zoom, { right, down } = axes();
    for (let k = 0; k < 3; k++) aim.pivot[k] += (right[k] * (px - CX) + down[k] * (py - H / 2)) * (1 / before - 1 / after);
    aim.zoom = next; touched = clock;
  }
  function pan(dx, dy) {
    const { right, down } = axes();
    for (let k = 0; k < 3; k++) { aim.pivot[k] -= (right[k] * dx + down[k] * dy) / scale; cam.pivot[k] = aim.pivot[k]; }
  }
  function hit(x, y) {                                                  // the nearest point in front under the pointer
    let best = null;
    nodes.forEach((n, i) => {
      if (!visible(i)) return;
      const d = Math.hypot(n.sx - x, n.sy - y);
      if (d < Math.max(7, n.r + 4) && (best === null || n.depth < nodes[best].depth - 20 || (Math.abs(n.depth - nodes[best].depth) <= 20 && !n.variable && nodes[best].variable))) best = i;
    });
    return best;
  }

  // ---- taking it in hand -------------------------------------------------------------------------
  const pointers = new Map();
  let drag = null;
  canvas.addEventListener("contextmenu", e => e.preventDefault());       // the right button moves the map
  canvas.addEventListener("pointerdown", e => {
    pointers.set(e.pointerId, [e.clientX, e.clientY]); canvas.setPointerCapture(e.pointerId);
    drag = { x: e.clientX, y: e.clientY, moved: false, move: e.button === 2 || e.shiftKey, spread: null, t: clock };
    spin = 0; touched = clock; canvas.classList.add("held");
  });
  canvas.addEventListener("pointermove", e => {
    const box = canvas.getBoundingClientRect();
    if (!drag) {
      const i = hit(e.clientX - box.left, e.clientY - box.top);
      canvas.classList.toggle("near", i !== null);
      if (i !== hovered && e.pointerType !== "touch") { hovered = i; touched = clock; }
      return;
    }
    pointers.set(e.pointerId, [e.clientX, e.clientY]);
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y, now = clock;
    if (!drag.moved && Math.hypot(dx, dy) < 4) return;
    drag.moved = true; drag.x = e.clientX; drag.y = e.clientY;
    if (pointers.size > 1) {                                            // two fingers: pinch to zoom, move both to slide
      const [a, b] = [...pointers.values()], spread = Math.hypot(a[0] - b[0], a[1] - b[1]);
      if (drag.spread) zoom(spread / drag.spread, (a[0] + b[0]) / 2 - box.left, (a[1] + b[1]) / 2 - box.top);
      drag.spread = spread; pan(dx / 2, dy / 2);
    } else if (drag.move) pan(dx, dy);
    else {
      aim.yaw -= dx * 0.006; aim.pitch = Math.max(-1.45, Math.min(1.45, aim.pitch + dy * 0.006));
      cam.yaw = aim.yaw; cam.pitch = aim.pitch;
      spin = -dx * 0.006 / Math.max(8, now - drag.t);
    }
    drag.t = now; touched = now;
  });
  const release = e => {
    pointers.delete(e.pointerId); canvas.classList.remove("held");
    if (!drag) return;
    if (e.type === "pointerup" && !drag.moved && e.button === 0 && pointers.size === 0) {
      const box = canvas.getBoundingClientRect(), i = hit(e.clientX - box.left, e.clientY - box.top);
      location.hash = i === null ? "#/map" : `#/map/${nodes[i].id}`;
    }
    if (calm.matches || clock - drag.t > 80) spin = 0;
    if (pointers.size === 0) drag = null; else drag.spread = null;
  };
  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);
  canvas.addEventListener("pointerleave", () => { if (!drag) { hovered = null; canvas.classList.remove("near"); } });
  canvas.addEventListener("wheel", e => { e.preventDefault(); const box = canvas.getBoundingClientRect(); zoom(Math.exp(-e.deltaY * 0.0015), e.clientX - box.left, e.clientY - box.top); }, { passive: false });
  canvas.addEventListener("keydown", e => {
    const turn = { ArrowLeft: [0.12, 0], ArrowRight: [-0.12, 0], ArrowUp: [0, -0.12], ArrowDown: [0, 0.12] }[e.key];
    if (turn) { aim.yaw += turn[0]; aim.pitch = Math.max(-1.45, Math.min(1.45, aim.pitch + turn[1])); }
    else if (e.key === "+" || e.key === "=") zoom(1.3);
    else if (e.key === "-") zoom(1 / 1.3);
    else if (e.key === "Escape") location.hash = "#/map";
    else return;
    e.preventDefault(); touched = clock;
  });

  // ---- the sidebar: the legend, the controls, what is under the pointer, and how to read it ---------------
  const keys = Object.keys(FIELDS).map(f => {
    const b = element("button", { type: "button", class: "map-key", "aria-pressed": "true" }, element("span", { class: `key ${f}` }), capital(f === "solute" ? "solutes" : f),
      element("span", { class: "map-count" }, String(UNIVERSE.equations.filter(e => e.domains.includes(f)).length)));
    b.addEventListener("click", () => {
      if (off.has(f)) off.delete(f); else off.add(f);
      if (off.size === Object.keys(FIELDS).length) off.clear();
      keys.forEach((k, i) => k.setAttribute("aria-pressed", String(!off.has(Object.keys(FIELDS)[i]))));
      if (selected !== null || marked) location.hash = "#/map";
    });
    return b;
  });
  const slider = element("input", { type: "range", min: "0", max: "3", step: "0.05", value: "1", "aria-label": "Strength of the links" });
  slider.addEventListener("input", () => { web = Number(slider.value); });
  const tool = (text, label, action) => { const b = element("button", { type: "button", "aria-label": label, title: label }, text); b.addEventListener("click", action); return b; };
  const hold = tool("Pause", "Pause the motion", () => {                // stops the walk, the sway, and the twinkle; dragging and zooming still work
    paused = !paused; hold.textContent = paused ? "Play" : "Pause"; hold.setAttribute("aria-label", paused ? "Play the motion" : "Pause the motion");
  });
  const meter = element("div", { class: "map-meter" });
  const side = element("aside", { class: "map-side", "aria-label": "Legend and controls of the map" },
    element("section", {}, element("h2", {}, "Fields"), element("div", { class: "map-keys" }, ...keys),
      element("ul", { class: "map-legend" },
        element("li", {}, element("span", { class: "key soil" }), "Soil only"),
        element("li", {}, element("span", { class: "key split" }), "Two colors: couples two fields"),
        element("li", {}, element("span", { class: "key variable" }), "Variable shared by equations"))),
    element("section", {}, element("h2", {}, "Controls"), goTo("map"),
      element("label", { class: "map-web" }, "Links", slider),
      element("div", { class: "map-tools" }, tool("+", "Zoom in", () => zoom(1.4)), tool("−", "Zoom out", () => zoom(1 / 1.4)), hold, tool("Reset", "Reset view", reset))),
    element("section", {}, meter),
    element("details", { class: "map-help" }, element("summary", {}, "How to read it"),
      element("p", {}, "Each light is an equation. Its colors are the fields it belongs to, so a point with two colors couples two fields."),
      element("p", {}, "Grey points are variables, with lines to the equations that contain them. A line straight between two equations means that one is derived from the other. Constants, time, and coordinates are left out, because they touch almost everything."),
      element("p", {}, "Each field is gathered around a place of its own to make the map easier to read. The shared variables alone pull the fields apart too, about three times less, with water in the middle touching all of them."),
      element("p", {}, "Drag to turn the map, scroll or pinch to zoom, and drag with the right button or with Shift to move it. Select a point to read it: its links light up and the rest fades. The arrow keys turn the map too, and Pause stops its motion. Left alone, the map walks from equation to equation through the variables they share.")));
  const fold = element("button", { type: "button", class: "map-fold", "aria-expanded": "true", "aria-label": "Hide the panel", title: "Hide the panel" }, "‹");
  fold.addEventListener("click", () => {
    const open = side.hidden; side.hidden = !open;
    fold.setAttribute("aria-expanded", String(open)); fold.textContent = open ? "‹" : "›";
    fold.setAttribute("aria-label", open ? "Hide the panel" : "Show the panel"); fold.title = fold.getAttribute("aria-label");
    frame();
  });

  const total = { variables: nodes.filter(n => n.variable).length, links: pairs.length };
  const dot = f => element("span", { class: `key ${f}` });
  function readout(i) {                                                 // what is in the light: under the pointer, selected, or where the walk has gone
    const kind = i === null ? "all" : i === hovered ? "hover" : "selected", key = `${kind} ${i}`;
    if (meter.dataset.key === key) return;
    meter.dataset.key = key;
    const rows = (...pairs) => element("dl", {}, ...pairs.filter(Boolean).flatMap(([k, v]) => [element("dt", {}, k), element("dd", {}, v)]));
    const head = { all: "The collection", hover: "Under the pointer", selected: "Selected" }[kind];
    if (i === null) {
      meter.replaceChildren(element("h2", {}, head), rows(["Equations", String(UNIVERSE.equations.length)], ["Shared variables", String(total.variables)], ["Links", String(total.links)]),
        element("p", { class: "map-hint" }, "Hover over a point to read it here."));
      return;
    }
    const n = nodes[i];
    if (n.variable) {
      const v = V[n.id], reach = new Set(near[i].flatMap(([k]) => nodes[k].fields || []));
      meter.replaceChildren(element("h2", {}, head), element("p", { class: "map-name" }, v.name),
        rows(["Symbol", symbol(n.id)], ["Unit", plainUnit(v.unit) || "none"], ["In", `${n.count} equations`], reach.size && ["Fields", element("span", {}, ...[...reach].map(dot))]));
      return;
    }
    const e = EQUATIONS[n.id];
    meter.replaceChildren(element("h2", {}, head), element("p", { class: "map-name" }, n.name),
      rows(["Fields", element("span", {}, ...(n.fields.length ? n.fields : ["soil"]).map(dot), " ", e.domains.map(capital).join(", "))], ["Topic", e.topic],
        ["Kind", LAYERS[e.layer]], ["Variables", String(e.variables.length)], ["Linked to", `${n.many} equations`]));
  }

  const field = element("div", { class: "map-field" }, canvas, tip);
  $("map").replaceChildren(field, side, fold, panel);
  function frame() {                                                    // the map is centered in the part of the screen that nothing covers
    const box = field.getBoundingClientRect(), left = side.hidden ? 0 : Math.max(0, side.getBoundingClientRect().right - box.left),
      right = panel.hidden ? 0 : Math.max(0, box.right - panel.getBoundingClientRect().left), narrow = W < 760;
    const l = narrow ? 0 : left, r = narrow ? 0 : right;
    free = Math.max(W * 0.4, W - l - r); CX = l + (W - l - r) / 2;
    wake();
  }
  const fit = () => {
    W = field.clientWidth || 1; H = field.clientHeight || 1;
    canvas.width = Math.round(W * devicePixelRatio); canvas.height = Math.round(H * devicePixelRatio);
    canvas.style.width = `${W}px`; canvas.style.height = `${H}px`;
    frame();
  };
  new ResizeObserver(fit).observe(field);
  fit();
  return { select, wake };
}

function renderMap(id) {
  document.title = "Map | Soil Physics Universe";
  chart ||= buildMap();
  chart.select(V[id] || EQUATIONS[id] ? id : undefined);
  chart.wake();
}
