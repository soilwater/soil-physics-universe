// The soil profile: processes as arrows and properties as dots, in one picture. What they are and where they stand is in stops.js.

const PICTURE = "profile.webp";
let showStop = null;                                          // made when the page is opened for the first time, so that the other pages do not load the picture

function buildProfile() {
  const stops = STOPS.map(p => ({ see: p.at, ...p, id: p.name.toLowerCase().replace(/[^a-z]+/g, "-") }));
  const walk = stops.filter(p => p.arrows && p.walk !== false);

  /** The place of an equation: the one that names it, or else its topic, or else its subject area. */
  const placeOf = e => stops.find(p => p.equations?.includes(e.id)) || stops.find(p => p.topics?.includes(e.topic)) || stops.find(p => p.areas?.includes(e.area));

  /** The color of a process, or gray for a property. */
  const toneOf = p => `--tone:var(--${p.color || "soil"})`;

  /** What a place shows when it is chosen: a sentence and the way to the next step of the walk, and then, set apart, all its equations by topic. */
  function contents(p) {
    const groups = new Map(), i = walk.indexOf(p);
    for (const e of UNIVERSE.equations) if (placeOf(e) === p || p.also?.includes(e.id)) groups.set(e.topic, [...(groups.get(e.topic) || []), e]);
    const step = (q, word) => element("a", { href: `#/profile/${q.id}` }, element("small", {}, word), q.name);
    return element("div", { class: "topics" }, element("div", { class: "about" }, element("p", {}, p.text),
      i < 0 ? null : element("nav", { class: "steps", "aria-label": "Follow a raindrop" }, i ? step(walk[i - 1], "Before") : null, i < walk.length - 1 ? step(walk[i + 1], "Next") : null)),
      element("div", { class: "equations" }, element("h3", {}, "Equations"), ...[...groups].flatMap(([topic, equations]) => [groups.size === 1 ? null : element("h4", {}, topic),
        element("ul", {}, ...equations.map(e => element("li", {}, element("a", { href: `#/eq/${e.id}` }, nameOf(e)))))])));
  }

  /** Points along a smooth curve through the given ones, which are in percent of the picture; the picture is twice as wide as high. */
  function curve(points) {
    const P = points.map(([x, y]) => [2 * x, y]), line = [], at = i => P[Math.max(0, Math.min(P.length - 1, i))], n = 24;
    for (let i = 0; i < P.length - 1; i++) for (let k = 0; k < n; k++) {
      const t = k / n, [a, b, c, d] = [at(i - 1), at(i), at(i + 1), at(i + 2)];
      line.push([0, 1].map(j => 0.5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t * t * t)));
    }
    return [...line, P.at(-1)];
  }
  const pathOf = line => `M${line.map(p => p.map(v => v.toFixed(2)).join(" ")).join("L")}`;

  /** Lines across the whole soil. They fade out at both sides and pass behind the magnified pores. */
  const field = lines => `<linearGradient id="across" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="144" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0.15"/><stop offset="0.06" stop-color="#fff"/><stop offset="0.85" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>`
    + `<mask id="around-pores" maskUnits="userSpaceOnUse" x="0" y="0" width="200" height="100"><rect width="200" height="100" fill="url(#across)"/><circle cx="93.2" cy="70.5" r="15.8" fill="#000"/></mask>`
    + `<g mask="url(#around-pores)">${lines.map((l, i) => `<path class="equal" style="animation-delay:${i * 0.45}s" d="${pathOf(curve(l))}"/>`).join("")}</g>`;

  /** A curved arrow that widens from a faint tail to its head. Points in percent of the picture, which is twice as wide as high. */
  function arrow(points, width, color, id, tail = 0.05) {
    const line = curve(points), P = [line[0]];
    const s = [0]; for (let i = 1; i < line.length; i++) s.push(s[i - 1] + Math.hypot(line[i][0] - line[i - 1][0], line[i][1] - line[i - 1][1]));
    const total = s.at(-1), head = Math.min(2.7 * width, 0.45 * total), left = [], right = [];
    line.forEach((p, i) => {
      if (s[i] > total - head) return;
      const q = line[Math.min(i + 1, line.length - 1)], o = line[Math.max(i - 1, 0)], l = Math.hypot(q[0] - o[0], q[1] - o[1]), nx = -(q[1] - o[1]) / l, ny = (q[0] - o[0]) / l, w = width * (0.22 + 0.38 * s[i] / (total - head));
      left.push([p[0] + nx * w, p[1] + ny * w]); right.unshift([p[0] - nx * w, p[1] - ny * w]);
    });
    const neck = [left.at(-1), right[0]], base = [0, 1].map(j => (neck[0][j] + neck[1][j]) / 2), tip = line.at(-1), l = Math.hypot(tip[0] - base[0], tip[1] - base[1]), ux = (tip[0] - base[0]) / l, uy = (tip[1] - base[1]) / l, w = 1.35 * width;
    const barb = k => [base[0] - 0.22 * head * ux - k * uy * w, base[1] - 0.22 * head * uy + k * ux * w], path = [...left, barb(1), tip, barb(-1), ...right].map(p => p.map(v => v.toFixed(2)).join(" "));
    return `<linearGradient id="${id}" gradientUnits="userSpaceOnUse" x1="${P[0][0]}" y1="${P[0][1]}" x2="${tip[0] + 0.01}" y2="${tip[1]}"><stop offset="0" stop-color="var(--${color})" stop-opacity="${tail}"/><stop offset="0.45" stop-color="var(--${color})" stop-opacity="0.8"/><stop offset="1" stop-color="var(--${color})" stop-opacity="0.97"/></linearGradient>`
      + `<path class="ribbon${tip[1] < P[0][1] ? " up" : ""}" fill="url(#${id})" d="M${path.join("L")}Z"/><path class="drops" d="M${line.filter((_, i) => s[i] < total - 0.6 * head).map(p => p.map(v => v.toFixed(2)).join(" ")).join("L")}"/>`;
  }

  const host = document.getElementById("profile"), wide = matchMedia("(min-width: 1100px)");
  const nav = element("nav", { class: "places-nav", "aria-label": "Processes and properties" }, ...stops.map(p =>
    element("a", { href: `#/profile/${p.id}`, style: `left:${p.at[0]}%;top:${p.at[1]}%`, class: `${p.arrows ? "process" : "property"}${p.left ? " left" : ""}` }, p.arrows ? null : element("i", { "aria-hidden": "true" }), element("span", {}, p.name))));
  const shade = element("div", { class: "shade", "aria-hidden": "true" });
  const flows = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  for (const [k, v] of Object.entries({ class: "flows", viewBox: "0 0 200 100", "aria-hidden": "true" })) flows.setAttribute(k, v);
  flows.innerHTML = [...stops.filter(p => p.lines), ...stops.filter(p => p.arrows)].map(p => `<g class="${p.lines ? "field" : p.color}" data-place="${p.id}">${p.lines ? field(p.lines) : p.arrows.map((a, i) => arrow(a, p.width, p.color, `${p.id}-${i}`, p.tail)).join("")}</g>`).join("")
    + `<path class="zone" data-place="" d="M143 31.5V93.8M141.6 31.5H144.4M141.6 93.8H144.4"/>`;
  const stage = element("div", { class: "stage" },
    element("img", { src: PICTURE, width: "3840", height: "1920", alt: "A cut through the soil below a young crop: dark crumbly topsoil with roots, brown blocky subsoil, pale silt, and wet sand at the bottom. A wheel stands between the rows, a sensor sits in the soil, and a round close-up shows water and air between the grains." }),
    element("p", { class: "scale", "aria-hidden": "true" }, "Pores, magnified"),
    element("p", { class: "scale table", "aria-hidden": "true" }, "Water table"),
    element("p", { class: "scale isolines", "aria-hidden": "true" }, "Isolines of equal potential"),
    element("p", { class: "scale vadose", "aria-hidden": "true" }, "Vadose zone"),
    shade, flows, nav, element("div", { class: "intro" }, element("h1", {}, "Soil profile"), element("p", {}, "Choose a process or a property to see its equations."),
      element("a", { class: "start", href: `#/profile/${walk[0].id}` }, "Follow a raindrop")));
  const crop = p => {                                           // a square cut from the picture around the marker
    const zoom = 7.5, side = 3.75, w = side * zoom * 2, h = side * zoom, at = (f, size) => Math.min(Math.max(f / 100 * size - side / 2, 0), size - side);
    return `background-image:url(${PICTURE});background-size:${w}rem ${h}rem;background-position:${-at(p.see[0], w)}rem ${-at(p.see[1], h)}rem`;
  };
  const rows = stops.map(p => {
    const row = element("details", { name: "area", id: `row-${p.id}`, style: toneOf(p) }, element("summary", {}, element("i", { "aria-hidden": "true", style: crop(p) }), p.name));
    row.addEventListener("toggle", () => {
      if (!row.open) return;
      if (!row.querySelector(".topics")) row.append(contents(p));
      if (wide.matches) return;
      if (location.hash !== `#/profile/${p.id}`) { history.replaceState(null, "", `#/profile/${p.id}`); show(p.id); }       // so that Back from a record finds the area again
      row.firstChild.scrollIntoView({ block: "start" });        // the area that closed above may have moved this one away
    });
    return row;
  });
  const list = element("div", { class: "areas-list" }, element("h2", {}, "Processes"), ...rows.filter((_, i) => stops[i].arrows), element("h2", {}, "Properties"), ...rows.filter((_, i) => !stops[i].arrows));
  host.append(stage, list);

  let panel = null, from = null;
  /** Lights the name and the arrows of a place. */
  function mark(name, p) {
    nav.childNodes.forEach((a, i) => a.classList.toggle(name, stops[i] === p));
    for (const g of flows.children) g.classList.toggle(name, g.dataset.place === p?.id);
  }
  function show(id) {
    const p = stops.find(q => q.id === id);
    document.title = `${p ? `${p.name} | ` : ""}Soil profile | Soil Physics Universe`;
    host.classList.toggle("chosen", Boolean(p));
    nav.childNodes.forEach((a, i) => stops[i] === p ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current"));
    mark("chosen", p);
    if (!p) { panel?.remove(); panel = null; return; }
    const mask = p.lines ? "linear-gradient(#000 20%, transparent 33%)" : `radial-gradient(ellipse ${p.reach[0]}% ${p.reach[1]}% at ${p.see[0]}% ${p.see[1]}%, transparent 55%, #000 100%)`;
    shade.style.maskImage = mask; shade.style.webkitMaskImage = mask;
    const title = element("h2", { id: "area-name", tabindex: "-1" }, p.name), body = [element("header", {}, title, element("a", { href: "#/profile", "aria-label": "Close" }, "×")), contents(p)];
    if (!panel) { panel = element("section", { class: "areas-panel", "aria-labelledby": "area-name" }); host.append(panel); }
    panel.style = toneOf(p); panel.replaceChildren(...body);
    panel.scrollTop = Number(history.state?.scroll) || 0;       // back from a record, the list is where it was left
    if (from === "key") title.focus({ preventScroll: true });
    from = null;
    const row = document.getElementById(`row-${p.id}`); row.open = true;
    if (!wide.matches) row.firstChild.scrollIntoView({ block: "start" });        // back from a record, the row is already open
  }
  host.addEventListener("click", e => { if (e.detail === 0 && e.target.closest(".places-nav a, .steps a, .start")) from = "key"; });        // a link followed with Enter moves the reader into the list
  /** The area whose part of the picture is under the pointer. */
  function placeAt(e) {
    if (e.target.closest("a, summary, .areas-panel, .areas-list")) return null;
    const box = stage.getBoundingClientRect(), x = (e.clientX - box.left) / box.width * 100, y = (e.clientY - box.top) / box.height * 100;
    const drawn = e.target.closest("[data-place]");
    if (drawn) return stops.find(p => p.id === drawn.dataset.place);
    if (!wide.matches) return null;                             // in the narrow layout only the arrows can be chosen in the picture
    const far = p => Math.hypot((x - p.see[0]) / p.reach[0], (y - p.see[1]) / p.reach[1]), near = stops.filter(p => !p.lines).reduce((a, b) => far(b) < far(a) ? b : a);
    return far(near) <= 1 ? near : null;
  }
  const point = p => { mark("near", p); stage.style.cursor = p ? "pointer" : ""; };
  stage.addEventListener("pointermove", e => { const a = e.target.closest(".places-nav a"); point(a ? stops[[...nav.childNodes].indexOf(a)] : placeAt(e)); });
  stage.addEventListener("pointerleave", () => point(null));
  host.addEventListener("click", e => {
    if (e.target.closest(".areas-panel header a")) nav.querySelector("[aria-current]")?.focus();
    if (!wide.matches && e.target.closest(".steps a, .start, [data-place]")) setTimeout(() => document.querySelector("details[open] summary")?.scrollIntoView({ block: "start" }), 60);
    if (e.target.closest(".areas-panel li a")) { history.replaceState({ scroll: panel.scrollTop }, ""); return; }
    if (e.target.closest("a, summary, .areas-panel, .areas-list")) return;
    const p = placeAt(e); if (!p && !wide.matches) return;
    location.hash = p ? `#/profile/${p.id}` : "#/profile";
  });
  document.addEventListener("keydown", e => {
    if (e.key !== "Escape" || !panel || host.hidden) return;
    const chosen = nav.querySelector("[aria-current]"); location.hash = "#/profile"; chosen.focus();
  });
  return show;
}

function renderProfile(id) {
  showStop ||= buildProfile();
  showStop(id);
}
