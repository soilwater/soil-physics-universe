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
  const pen = canvas.getContext("2d"), tip = element("div", { class: "map-tip", hidden: "" }), panel = element("aside", { class: "map-panel" });
  const lights = Object.fromEntries(Object.entries(GLOW).map(([f, c]) => [f, glowSprite(c)]));
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const specks = Array.from({ length: 260 }, (_, i) => ({ x: (Math.sin(i * 91.7) * 43758.5) % 1, y: (Math.sin(i * 12.9) * 24634.6) % 1, far: (Math.sin(i * 3.3) * 9631.1) % 1 })).map(s => ({ x: Math.abs(s.x), y: Math.abs(s.y), far: Math.abs(s.far) }));
  const font = getComputedStyle(document.body).fontFamily;
  nodes.forEach(n => { n.glow = 0; n.show = 1; });

  const home = { yaw: -0.35, pitch: 0.18, zoom: 1, pivot: [...middle] };
  const cam = structuredClone(home), aim = structuredClone(home);
  let W = 1, H = 1, scale = 1, hovered = null, selected = null, marked = null, off = new Set(), touched = -1e9, spin = 0, dirty = true, running = false, last = 0;

  // ---- looking at it -----------------------------------------------------------------------------
  const axes = () => {                                                  // the directions of the screen, in the coordinates of the map
    const cy = Math.cos(cam.yaw), sy = Math.sin(cam.yaw), cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch);
    return { right: [cy, 0, sy], down: [sy * sp, cp, -cy * sp], back: [-sy * cp, sp, cy * cp] };
  };
  function project() {
    const { right, down, back } = axes(), eye = radius * 3.2;
    scale = Math.min(W * 0.48, H * 0.52) / radius * cam.zoom;
    for (const n of nodes) {
      const x = n.x - cam.pivot[0], y = n.y - cam.pivot[1], z = n.z - cam.pivot[2];
      n.depth = x * back[0] + y * back[1] + z * back[2];
      n.f = eye / (eye + n.depth);
      n.sx = W / 2 + (x * right[0] + y * right[1] + z * right[2]) * n.f * scale;
      n.sy = H / 2 + (x * down[0] + y * down[1] + z * down[2]) * n.f * scale;
      n.r = Math.max(n.variable ? 1 : 2.2, Math.min(n.variable ? 6 : 9, n.size * n.f * scale * (n.variable ? 0.55 : 0.5)));
    }
  }
  const visible = (i, f = off) => {                                     // not switched off with the buttons of the fields
    const n = nodes[i];
    if (marked) return n.variable ? false : marked.has(i);
    if (!f.size) return true;
    return n.variable ? near[i].some(([k]) => nodes[k].fields.some(x => !f.has(x))) : n.fields.some(x => !f.has(x));
  };
  const focus = () => selected ?? hovered;

  function draw() {
    pen.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
    pen.clearRect(0, 0, W, H);
    pen.fillStyle = "#cfe0e4";
    for (const s of specks) {                                           // far behind, they move a little as the map turns
      pen.globalAlpha = 0.15 + 0.35 * s.far;
      const x = ((s.x - cam.yaw * 0.02 * s.far) % 1 + 1) % 1, y = ((s.y + cam.pitch * 0.02 * s.far) % 1 + 1) % 1, r = 0.7 + 0.8 * s.far;
      pen.fillRect(x * W, y * H, r, r);
    }
    project();
    const at = focus(), lit = at === null ? null : new Set([at, ...near[at].map(p => p[0])]), strong = at === null ? null : new Set(near[at].map(p => p[1]));
    let settling = false;
    nodes.forEach((n, i) => {
      const glow = lit?.has(i) ? 1 : 0, show = !visible(i) ? 0.1 : !lit || lit.has(i) ? 1 : selected === null ? 0.45 : 0.25, ease = calm.matches ? 1 : 0.18;
      n.glow += (glow - n.glow) * ease; n.show += (show - n.show) * ease;
      if (Math.abs(glow - n.glow) + Math.abs(show - n.show) > 0.01) settling = true;
    });
    const fog = n => Math.max(0.35, Math.min(1, 0.8 - n.depth / radius * 0.4));    // nearer is brighter

    pen.lineWidth = 0.6;
    for (const [band, alpha] of [[0, 0.06], [1, 0.1], [2, 0.16]]) {    // the lines, faint, in three depths
      pen.strokeStyle = `rgba(150,185,195,${alpha * (lit || off.size || marked ? 0.45 : 1)})`; pen.beginPath();
      pairs.forEach(([i, j], k) => {
        const a = nodes[i], b = nodes[j], d = (a.depth + b.depth) / 2, which = d > radius * 0.25 ? 0 : d > -radius * 0.25 ? 1 : 2;
        if (which !== band || (strong?.has(k)) || Math.min(a.show, b.show) < 0.2) return;
        pen.moveTo(a.sx, a.sy); pen.lineTo(b.sx, b.sy);
      });
      pen.stroke();
    }
    if (at !== null) {                                                  // the links of the chosen point, and on to the equations that share its variables
      pen.strokeStyle = "rgba(150,185,195,0.18)"; pen.lineWidth = 0.7; pen.beginPath();
      for (const [v] of near[at]) if (nodes[v].variable) for (const [k] of near[v].slice(0, 60)) { pen.moveTo(nodes[v].sx, nodes[v].sy); pen.lineTo(nodes[k].sx, nodes[k].sy); }
      pen.stroke();
      pen.strokeStyle = `rgba(225,240,243,${0.85 * nodes[at].glow})`; pen.lineWidth = 1.4; pen.beginPath();
      for (const [v] of near[at]) { pen.moveTo(nodes[at].sx, nodes[at].sy); pen.lineTo(nodes[v].sx, nodes[v].sy); }
      pen.stroke();
    }

    const order = nodes.map((n, i) => i).sort((a, b) => nodes[b].depth - nodes[a].depth);      // far first
    pen.globalCompositeOperation = "lighter";
    for (const i of order) {
      const n = nodes[i];
      if (n.variable) continue;
      const r = n.r * (3.6 + 2.5 * n.glow);
      pen.globalAlpha = (0.3 + 0.4 * n.glow) * n.show * fog(n); pen.drawImage(lights[n.fields[0] || "soil"], n.sx - r, n.sy - r, 2 * r, 2 * r);
    }
    pen.globalCompositeOperation = "source-over";
    for (const i of order) {
      const n = nodes[i], r = n.r * (1 + 0.5 * n.glow) * (i === at ? 1.3 : 1);
      pen.globalAlpha = (n.variable ? 0.45 + 0.5 * n.glow : 0.75 + 0.25 * n.glow) * n.show * (n.glow > 0.5 ? 1 : fog(n));
      if (n.variable || n.fields.length < 2) { pen.fillStyle = n.variable ? "#a9bcc2" : GLOW[n.fields[0] || "soil"]; pen.beginPath(); pen.arc(n.sx, n.sy, r, 0, 7); pen.fill(); }
      else n.fields.forEach((f, k) => {
        pen.fillStyle = GLOW[f]; pen.beginPath(); pen.moveTo(n.sx, n.sy);
        pen.arc(n.sx, n.sy, r, 2 * Math.PI * k / n.fields.length - Math.PI / 2, 2 * Math.PI * (k + 1) / n.fields.length - Math.PI / 2); pen.fill();
      });
      if (i === selected) { pen.globalAlpha = 1; pen.strokeStyle = "#fff"; pen.lineWidth = 1.5; pen.beginPath(); pen.arc(n.sx, n.sy, r + 3, 0, 7); pen.stroke(); }
    }
    pen.globalAlpha = 1;
    names(at, lit);
    if (hovered !== null && !tip.hidden) place_tip();
    return settling;
  }

  function names(at, lit) {                                             // the most used names first; a name that would cover another waits for a closer view
    const taken = [], cut = 42 / cam.zoom ** 1.5;
    const order = nodes.map((n, i) => i).filter(i => lit ? lit.has(i) && i !== hovered : nodes[i].show > 0.5 && (nodes[i].variable ? nodes[i].count >= cut : cam.zoom > 3.2) && nodes[i].depth < radius * 0.2)
      .sort((a, b) => (b === at) - (a === at) || (nodes[b].count || 0) - (nodes[a].count || 0) || nodes[a].depth - nodes[b].depth);
    pen.textAlign = "center"; pen.lineJoin = "round";
    for (const i of order.slice(0, 80)) {
      const n = nodes[i], big = i === at, size = big ? 14 : n.variable ? 12 : 11.5;
      pen.font = `${n.variable || big ? 600 : 400} ${size}px ${font}`;
      const w = pen.measureText(n.name).width, x = Math.max(w / 2 + 4, Math.min(W - w / 2 - 4, n.sx)), y = n.sy - n.r - 5;
      const box = [x - w / 2 - 2, y - size, x + w / 2 + 2, y + 3];
      if (y < size || y > H || taken.some(t => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])) continue;
      taken.push(box);
      pen.strokeStyle = "rgba(11,19,22,0.92)"; pen.lineWidth = 4; pen.strokeText(n.name, x, y);
      pen.fillStyle = n.variable || big ? "#eaf1f2" : "#c6d5d9"; pen.fillText(n.name, x, y);
    }
  }

  function place_tip() {
    const n = nodes[hovered];
    tip.style.left = `${Math.min(Math.max(n.sx, 100), W - 100)}px`; tip.style.top = `${n.sy + n.r + 10}px`;
  }

  function tick(now) {
    const dt = Math.min(50, now - (last || now)); last = now;
    if ($("map").hidden || document.hidden) { running = false; return; }
    const idle = now - touched > 5000 && selected === null && hovered === null && !drag;
    if (spin && !drag) { aim.yaw += spin * dt; spin *= 0.94; if (Math.abs(spin) < 1e-5) spin = 0; }
    if (idle && !calm.matches) aim.yaw += dt * 0.00005;                // turns slowly by itself until someone takes it in hand
    let moving = Boolean(spin) || (idle && !calm.matches);
    const ease = calm.matches ? 1 : 0.14;
    for (const k of ["yaw", "pitch", "zoom"]) { cam[k] += (aim[k] - cam[k]) * ease; if (Math.abs(aim[k] - cam[k]) > 1e-4) moving = true; }
    for (let k = 0; k < 3; k++) { cam.pivot[k] += (aim.pivot[k] - cam.pivot[k]) * ease; if (Math.abs(aim.pivot[k] - cam.pivot[k]) > 0.05) moving = true; }
    if (moving || dirty) { dirty = draw(); }
    requestAnimationFrame(tick);
  }
  function wake() { dirty = true; if (!running) { running = true; last = 0; requestAnimationFrame(tick); } }

  // ---- reading it --------------------------------------------------------------------------------
  function describe(id) {
    if (!id) {
      panel.replaceChildren(element("h2", {}, "How to read it"), element("p", {}, "Each light is an equation. Its colors are the fields it belongs to, so a point with two colors couples two fields."),
        element("p", {}, "Grey points are variables, with lines to the equations that contain them. A line straight between two equations means that one is derived from the other. Constants, time, and coordinates are left out, because they touch almost everything."),
        element("p", {}, "Drag to turn the map, scroll or pinch to zoom, and drag with the right button or with Shift to move it. Select a point to read it and to turn around it. The arrow keys turn it too."));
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
    selected = place[id] ?? null; hovered = null; tip.hidden = true;
    marked = selected === null && V[id] ? new Set(UNIVERSE.equations.map((e, i) => e.variables.includes(id) ? i : -1).filter(i => i >= 0)) : null;     // a coordinate or a constant
    describe(id);
    if (selected !== null) {                                            // fly to it, and turn around it from now on
      const n = nodes[selected];
      aim.pivot = [n.x, n.y, n.z]; aim.zoom = Math.max(cam.zoom, n.variable && n.count > 30 ? 1.6 : 2.4);
    }
    wake();
  }
  function reset() { Object.assign(aim, structuredClone(home)); spin = 0; touched = -1e9; if (selected !== null || marked) location.hash = "#/map"; wake(); }
  function zoom(factor, px = W / 2, py = H / 2) {                       // keeps the point under the pointer in place
    const before = scale, next = Math.min(12, Math.max(0.35, aim.zoom * factor)), after = before * next / cam.zoom, { right, down } = axes();
    for (let k = 0; k < 3; k++) aim.pivot[k] += (right[k] * (px - W / 2) + down[k] * (py - H / 2)) * (1 / before - 1 / after);
    aim.zoom = next; touched = performance.now(); wake();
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
  canvas.addEventListener("contextmenu", e => { if (drag?.moved || drag?.was) e.preventDefault(); });
  canvas.addEventListener("pointerdown", e => {
    pointers.set(e.pointerId, [e.clientX, e.clientY]); canvas.setPointerCapture(e.pointerId);
    drag = { x: e.clientX, y: e.clientY, moved: false, move: e.button === 2 || e.shiftKey, spread: null, t: performance.now() };
    spin = 0; touched = performance.now(); tip.hidden = true; canvas.classList.add("held");
  });
  canvas.addEventListener("pointermove", e => {
    const box = canvas.getBoundingClientRect();
    if (!drag) {
      const i = hit(e.clientX - box.left, e.clientY - box.top);
      canvas.classList.toggle("near", i !== null);
      if (i !== hovered) {
        hovered = i; touched = performance.now();
        if (i === null || e.pointerType === "touch") tip.hidden = true;
        else { tip.replaceChildren(nodes[i].variable ? V[nodes[i].id].name : nodes[i].name, element("small", {}, nodes[i].links)); tip.hidden = false; place_tip(); }
        wake();
      }
      return;
    }
    pointers.set(e.pointerId, [e.clientX, e.clientY]);
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y, now = performance.now();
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
    drag.t = now; touched = now; wake();
  });
  const release = e => {
    pointers.delete(e.pointerId); canvas.classList.remove("held");
    if (!drag) return;
    if (e.type === "pointerup" && !drag.moved && e.button === 0 && pointers.size === 0) {
      const box = canvas.getBoundingClientRect(), i = hit(e.clientX - box.left, e.clientY - box.top);
      location.hash = i === null ? "#/map" : `#/map/${nodes[i].id}`;
    }
    if (calm.matches || performance.now() - drag.t > 80) spin = 0;
    drag.was = drag.moved;
    if (pointers.size === 0) drag = null; else drag.spread = null;
  };
  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);
  canvas.addEventListener("pointerleave", e => { if (!drag && hovered !== null) { hovered = null; tip.hidden = true; canvas.classList.remove("near"); wake(); } });
  canvas.addEventListener("wheel", e => { e.preventDefault(); const box = canvas.getBoundingClientRect(); zoom(Math.exp(-e.deltaY * 0.0015), e.clientX - box.left, e.clientY - box.top); }, { passive: false });
  canvas.addEventListener("keydown", e => {
    const turn = { ArrowLeft: [0.12, 0], ArrowRight: [-0.12, 0], ArrowUp: [0, -0.12], ArrowDown: [0, 0.12] }[e.key];
    if (turn) { aim.yaw += turn[0]; aim.pitch = Math.max(-1.45, Math.min(1.45, aim.pitch + turn[1])); }
    else if (e.key === "+" || e.key === "=") zoom(1.3);
    else if (e.key === "-") zoom(1 / 1.3);
    else if (e.key === "Escape") location.hash = "#/map";
    else return;
    e.preventDefault(); touched = performance.now(); wake();
  });

  const keys = Object.keys(FIELDS).map(f => {
    const b = element("button", { type: "button", "aria-pressed": "true" }, element("span", { class: `key ${f}` }), `${capital(f === "solute" ? "solutes" : f)} (${UNIVERSE.equations.filter(e => e.domains.includes(f)).length})`);
    b.addEventListener("click", () => {
      if (off.has(f)) off.delete(f); else off.add(f);
      if (off.size === Object.keys(FIELDS).length) off.clear();
      keys.forEach((k, i) => k.setAttribute("aria-pressed", String(!off.has(Object.keys(FIELDS)[i]))));
      if (selected !== null || marked) location.hash = "#/map"; else wake();
    });
    return b;
  });
  const tool = (text, label, action) => { const b = element("button", { type: "button", "aria-label": label }, text); b.addEventListener("click", action); return b; };
  const bar = element("div", { class: "map-bar" }, ...keys, element("span", { class: "quiet" }, element("span", { class: "key soil" }), "soil only"),
    goTo("map"), tool("+", "Zoom in", () => zoom(1.4)), tool("−", "Zoom out", () => zoom(1 / 1.4)), tool("Reset view", "Reset view", reset));
  const field = element("div", { class: "map-field" }, canvas, tip);
  $("map").replaceChildren(bar, field, panel);
  const fit = () => {
    W = field.clientWidth || 1; H = field.clientHeight || 1;
    canvas.width = Math.round(W * devicePixelRatio); canvas.height = Math.round(H * devicePixelRatio);
    canvas.style.width = `${W}px`; canvas.style.height = `${H}px`;
    wake();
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
