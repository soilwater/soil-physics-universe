"""Printable compendium of every equation in the Soil Physics Universe, generated from the records.

    python compendium.py <repo> <out.html> [zoom] [note_chars]

zoom 0.79 fits the 640 records of v0.1.0 in 20 letter pages; zoom 1 prints at full size.
If Chrome is installed, it also prints <out.pdf> next to the HTML.
"""
import html
import re
import sys
from pathlib import Path

repo = Path(sys.argv[1])
out = Path(sys.argv[2])
ZOOM = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0
NOTE = int(sys.argv[4]) if len(sys.argv) > 4 else 230
sys.path.insert(0, str(repo))
from soiluniverse import load                      # noqa: E402
from soiluniverse.expression import symbol_mathml  # noqa: E402

u = load()

CHAPTERS = {
    "01": "Basic properties", "02": "Energy of soil water", "03": "Water retention",
    "04": "Hydraulic conductivity", "05": "Flow of water", "06": "Infiltration",
    "07": "Evaporation, drainage, root uptake", "08": "Temperature, vapor, and ice",
    "09": "Sensing water content", "10": "Pedotransfer functions", "11": "Heat",
    "12": "Gases", "13": "Solutes", "14": "Mechanics", "15": "Rain, canopies, interception",
    "16": "Soil evaporation efficiency",
}
BASIS = {"definition": "def", "law": "law", "theory": "theory", "semi_empirical": "semi-emp.",
         "empirical": "empirical", "approximation": "approx.", "numerical": "numerical"}

# record id -> chapter, and the note at the top of each file
chapter_of, chapter_note = {}, {}
for f in sorted((repo / "universe/equations").glob("*.yaml")):
    key = f.name[:2]
    text = f.read_text(encoding="utf-8")
    head = []
    for line in text.splitlines():
        if not line.startswith("#"):
            break
        head.append(line.lstrip("# ").strip())
    chapter_note[key] = " ".join(h for h in head[1:] if h and not h.startswith("----"))
    for m in re.finditer(r"^- id: (\S+)", text, re.M):
        chapter_of[m.group(1)] = key

SUP = str.maketrans("-0123456789.", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹·")


def unit(u_):
    if u_ in ("1", "", None):
        return "–"
    parts = []
    for p in u_.split():
        m = re.match(r"^([A-Za-z%°]+)(-?[\d.]+)?$", p)
        if not m:
            parts.append(html.escape(p))
            continue
        base, exp = m.groups()
        base = {"um": "µm", "degC": "°C", "ohm": "Ω"}.get(base, base)
        parts.append(base + (exp.translate(SUP) if exp else ""))
    return "\u2009".join(parts)


def num(x):
    s = f"{x:.6g}"
    if "e" in s:
        mant, e = s.split("e")
        s = f"{mant}×10{str(int(e)).translate(SUP)}"
    return s


def m_inline(mml):
    return f"<math>{mml}</math>"


def first_sentences(text, limit=230):
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("; "))
    if end > 80:
        return cut[:end + 1]
    return cut[:cut.rfind(" ")] + " …"


import xml.etree.ElementTree as ET

LEAVES = {"mi", "mn", "mo", "mtext"}
BREAK = {"+", "−", "-"}


def tokens(el):
    return sum(1 for x in el.iter() if x.tag in LEAVES)


def is_sign(el):
    return el.tag == "mo" and (el.text or "").strip() in BREAK


def flatten(el):
    """Sums are nested pairs, ((a + b) + c) + d: spread them into one row, a + b + c + d."""
    for c in el:
        flatten(c)
    if el.tag != "mrow":
        return
    kids = list(el)
    if len(kids) >= 3 and kids[0].tag == "mrow" and is_sign(kids[1]) and any(i and is_sign(x) for i, x in enumerate(kids[0])):
        el.remove(kids[0])
        for i, x in enumerate(list(kids[0])):
            el.insert(i, x)


def split_row(mml, longest=36, per_line=30):
    """Breaks a long equation before + or − in its widest flat sum, so it prints on several lines."""
    root = ET.fromstring(mml)
    if tokens(root) <= longest:
        return [mml]
    flatten(root)
    best, path = None, None
    def walk(el, trail):
        nonlocal best, path
        if el.tag != "mrow":
            return
        n = sum(1 for i, c in enumerate(el) if i and is_sign(c))
        if n >= 2 and (best is None or n > best[0]):
            best, path = (n, el), trail + [el]
        for c in el:
            walk(c, trail + [el])
    walk(root, [])
    if best is None:
        return [mml]
    target = best[1]
    before, after = [], []
    for parent, child in zip(path, path[1:] + [None]):
        kids = list(parent)
        if child is None:
            break
        i = kids.index(child)
        before += kids[:i]
        after = kids[i + 1:] + after
    lines, line, count = [], list(before), sum(tokens(x) for x in before)
    for c in target:
        if is_sign(c) and count > per_line and line:
            lines.append(line)
            line, count = [], 0
        line.append(c)
        count += tokens(c)
    line += after
    lines.append(line)
    return ["<mrow>" + "".join(ET.tostring(x, encoding="unicode") for x in ln) + "</mrow>" for ln in lines]


used = {}
entries_by_chapter = {}
for eq in u.equations.values():
    key = chapter_of[eq.id]
    s, _ = eq._typeset("mathml")
    rows = ""
    for r in eq.mathml():
        parts = split_row(r)
        one = f'<math display="block">{r}</math>'
        if len(parts) == 1:
            rows += one
        else:
            many = "".join(f'<math display="block"{" class=cont" if i else ""}>{x}</math>' for i, x in enumerate(parts))
            rows += f'<div class="one">{one}</div><div class="many" style="display:none">{many}</div>'

    fixed = eq.units
    syms = []
    for v in eq.variables:
        var = u.variables[v]
        if v == "pi":
            continue
        used.setdefault(v, set()).add(key)
        sym = m_inline(symbol_mathml(var.latex))
        un_ = unit(fixed.get(v, var.unit))
        if var.kind == "constant":
            syms.append(f'<span class="s c">{sym} = {num(var.value)} {un_}</span>')
        elif var.kind == "coordinate" and v in ("z", "t", "x", "y", "r"):
            syms.append(f'<span class="s">{sym} {un_}</span>')
        elif var.default is not None and v not in fixed:
            syms.append(f'<span class="s">{sym} {un_} <i>({num(var.default)})</i></span>')
        else:
            syms.append(f'<span class="s">{sym} {un_}</span>')
    SIGN = {"<=": "≤", ">=": "≥", "<": "<", ">": ">"}

    def limit(c):
        if c.unit is None:
            return m_inline(c.mathml(s))
        left, sign, number, un_ = re.match(r"^(.+?) (<=|>=|<|>) (\S+) (.*)$", c.text).groups()
        return f"{m_inline(c.limited.mathml(s))} {SIGN[sign]} {number} {unit(un_)}"
    limits = [limit(c) for c in eq.requires + eq.valid]
    bits = []
    if fixed:
        bits.append('<b class="fx">Units as written.</b>')
    if limits:
        bits.append("<b>Needs</b> " + ", ".join(limits) + ".")
    if eq.conditions:
        bits.append("<b>Only for:</b> " + html.escape(first_sentences(eq.conditions, 160)))
    if eq.note:
        bits.append(html.escape(first_sentences(eq.note, NOTE)))
    if eq.is_field and eq.record.get("solutions"):
        sol = eq.record["solutions"]
        bits.append("<b>Solved by</b> " + ", ".join(f'<span class="id">{x}</span>' for x in sol[:4]) + (" …" if len(sol) > 4 else ""))
    src = "; ".join(x.replace("_", " ") for x in eq.source)
    bits.append(f'<span class="src">[{html.escape(src)}]</span> <span class="id">{eq.id} · {BASIS.get(eq.basis, eq.basis)}</span>')
    name = html.escape(eq.name) + (f' <span class="ka">({html.escape(eq.known_as)})</span>' if eq.known_as else "")
    entry = (f'<div class="eq"><div class="top"><div class="hd"><span class="nm">{name}</span>'
             f'</div>'
             f'<div class="mx">{rows}</div></div>'
             f'<div class="nt"><span class="sy">{" ".join(syms)}</span> {" ".join(bits)}</div></div>')
    entries_by_chapter.setdefault(key, []).append((eq.topic, entry))

body = []
for key in sorted(entries_by_chapter):
    n = len(entries_by_chapter[key])
    body.append(f'<h1 id="c{key}"><span class="no">{int(key)}</span> {CHAPTERS[key]} <span class="cnt">{n}</span></h1>')
    if chapter_note[key]:
        body.append(f'<p class="cn">{html.escape(chapter_note[key])}</p>')
    groups = {}
    for t, entry in entries_by_chapter[key]:
        groups.setdefault(t, []).append(entry)
    for t, entries in groups.items():
        body.append(f'<h2>{html.escape(t)}</h2>')
        body.extend(entries)


# ---- symbols ----
GREEK_ORDER = ("alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi "
               "rho sigma tau upsilon phi varphi chi psi omega").split()


def sort_key(v):
    """Latin symbols A to Z, then Greek in the order of the Greek alphabet; lower case before upper case."""
    lat = re.sub(r"\\(mathrm|bar)\{?", "", u.variables[v].latex)
    m = re.match(r"\\([a-zA-Z]+)", lat)
    if m and m.group(1).lower() in GREEK_ORDER:
        name = m.group(1)
        return (1, GREEK_ORDER.index(name.lower()), name[0].isupper(), lat)
    lat = lat.replace("\\ell", "l").lstrip("\\")
    return (0, lat[:1].lower(), lat[:1].isupper(), lat.lower())


gl = []
for v in sorted(used, key=sort_key):
    var = u.variables[v]
    kind = {"constant": "const", "coordinate": "coord", "parameter": "par", "state": ""}[var.kind]
    extra = f" = {num(var.value)}" if var.value is not None else (f", default {num(var.default)}" if var.default is not None else "")
    gl.append(f'<div class="g"><span class="gs">{m_inline(symbol_mathml(var.latex))}</span> '
              f'{html.escape(var.name)} <span class="gu">{unit(var.unit)}{extra}</span></div>')

conv = u.universe_json if hasattr(u, "universe_json") else None
from soiluniverse.export import universe_json  # noqa: E402
meta = universe_json(u)
conventions = "".join(f"<li><b>{html.escape(k)}</b>: {html.escape(v)}</li>" for k, v in meta["conventions"].items())

toc = "".join(f'<li><span class="no">{int(k)}</span> {CHAPTERS[k]} <span class="cnt">{len(entries_by_chapter[k])}</span></li>'
              for k in sorted(entries_by_chapter))

page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Soil Physics Universe: compendium of equations</title>
<style>
@page {{ size: letter; margin: 0.3in 0.3in 0.38in 0.3in;
  @bottom-center {{ content: "Soil Physics Universe · v{meta['version']} · " counter(page); font: 6.5pt Calibri, sans-serif; color: #777; }} }}
* {{ box-sizing: border-box; }}
html {{ font: 7pt/1.15 Calibri, "Segoe UI", sans-serif; color: #111; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
body {{ margin: 0; zoom: {ZOOM}; }}
math {{ font-family: "Cambria Math", math; font-size: 1em; }}
math[display=block] {{ font-size: 1.04em; }}
.cols {{ column-count: 2; column-gap: 0.22in; column-rule: 0.5pt solid #ccc; }}
h1 {{ font-size: 10pt; margin: 6pt 0 2pt; padding: 1.5pt 4pt; background: #1f3b57; color: #fff; break-after: avoid; }}
h1 .no {{ display: inline-block; min-width: 1.3em; }}
h1 .cnt {{ float: right; font-weight: normal; opacity: .75; font-size: 7pt; margin-top: 2pt; }}
p.cn {{ margin: 0 0 2pt; color: #444; font-style: italic; }}
h2 {{ font-size: 7.4pt; margin: 3pt 0 0.5pt; color: #1f3b57; border-bottom: 0.6pt solid #1f3b57; break-after: avoid; text-transform: uppercase; letter-spacing: .03em; }}
.eq {{ break-inside: avoid; padding: 1pt 0 1.1pt; border-bottom: 0.4pt dotted #bbb; }}
.top {{ display: grid; grid-template-columns: 36% 64%; align-items: center; }}
.top .hd {{ padding-right: 4pt; }}
.eq.wide .top {{ display: block; }}
.nm {{ font-weight: bold; font-size: 7.4pt; }}
.ka {{ font-weight: normal; font-style: italic; }}
.id {{ font-family: Consolas, monospace; font-size: 5.6pt; color: #777; white-space: nowrap; }}
.hd .id, .bs {{ flex: none; }}
.bs {{ font-size: 5.6pt; color: #777; white-space: nowrap; }}
math[display=block] {{ margin: 0.8pt 0; overflow: hidden; }}
math.cont {{ margin-top: -0.5pt; padding-left: 2.5em; text-align: left; }}
.sy {{ color: #223; font-size: 6.6pt; }}
.s {{ white-space: nowrap; margin-right: 4.5pt; }}
.nt .sy {{ margin-right: 3pt; }}
.s.c {{ color: #7a4b00; }}
.s i {{ color: #666; }}
.nt {{ color: #333; font-size: 6.5pt; }}
.nt b {{ color: #111; }}
.fx {{ color: #a00 !important; }}
.src {{ color: #777; }}
.front {{ column-span: all; }}
.title {{ font-size: 16pt; font-weight: bold; color: #1f3b57; margin: 0; }}
.sub {{ font-size: 8.5pt; margin: 1pt 0 5pt; color: #333; }}
.intro {{ display: grid; grid-template-columns: 1.15fr 1fr; gap: 0.25in; font-size: 7pt; margin-bottom: 4pt; border-bottom: 1pt solid #1f3b57; padding-bottom: 4pt; }}
.intro ul {{ margin: 1pt 0; padding-left: 10pt; }}
.toc {{ list-style: none; padding: 0; margin: 0; columns: 2; }}
.toc li {{ display: flex; padding-right: 10pt; }}
.toc .no {{ min-width: 1.4em; }}
.toc .cnt {{ margin-left: auto; color: #777; }}
.gl {{ margin-top: 4pt; }}
.glc {{ column-count: 4; column-gap: 0.14in; column-rule: 0.5pt solid #ccc; font-size: 6pt; }}
.g {{ break-inside: avoid; padding-left: 1.2em; text-indent: -1.2em; line-height: 1.18; }}
.gs {{ display: inline-block; min-width: 2.6em; text-indent: 0; font-weight: bold; }}
.gu {{ color: #224; white-space: nowrap; }}
.g .id {{ font-size: 5.2pt; }}
</style></head><body>
<div class="front">
<p class="title">Soil Physics Universe — compendium of equations</p>
<p class="sub">All {len(u.equations)} records of version {meta['version']}, generated from the records themselves. Equations are written in SI unless marked <b class="fx">Units as written</b>.</p>
<div class="intro"><div>
<b>How to read an entry.</b> Bold name, with the method name in italics. Under the equation, first each symbol with its SI unit;
<span style="color:#7a4b00">constants</span> with their value; a value in <i>(italics)</i> is the default used when none is given.
<b>Needs</b> are mathematical limits, <b>Only for</b> the conditions of validity. The note is shortened. Last come the source key in brackets, the record ID, and the kind of claim (def = definition, law, theory, semi-emp., empirical, approx.).
Full names of all symbols are in the table of symbols at the end.
<ul>{conventions}</ul></div>
<div><b>Contents</b> <span style="color:#777">(records per chapter)</span><ul class="toc">{toc}<li><span class="no"></span> Symbols <span class="cnt">{len(used)}</span></li></ul></div></div>
</div>
<div class="cols">
{''.join(body)}
</div>
<div class="gl"><h1>Symbols</h1>
<p class="cn">Sorted by printed symbol, Latin then Greek. The same printed symbol can stand for different quantities: the name and the unit tell them apart.</p>
<div class="glc">{''.join(gl)}</div></div>
<script>
// an equation too wide for the right cell goes below the name, across the column
document.querySelectorAll('.eq').forEach(e => {{
  if ([...e.querySelectorAll('math[display=block]')].some(m => m.scrollWidth > m.clientWidth + 0.5)) e.classList.add('wide');
}});
// a long equation that would print below 90 % of its size is broken into lines
const over = m => m.scrollWidth > m.clientWidth + 0.5;
document.querySelectorAll('.one').forEach(d => {{
  const m = d.querySelector('math'); m.style.fontSize = '0.97em';
  const many = d.nextElementSibling;
  if (over(m)) {{ many.style.display = 'block'; d.replaceWith(...many.childNodes); many.remove(); }}
  else {{ m.style.fontSize = ''; many.remove(); d.replaceWith(m); }}
}});
// then shrink equations still wider than the column
document.querySelectorAll('math[display=block]').forEach(m => {{
  let size = 1.04;
  while (m.scrollWidth > m.clientWidth + 0.5 && size > 0.55) {{ size -= 0.04; m.style.fontSize = size + 'em'; }}
  m.dataset.size = size.toFixed(2); if (m.scrollWidth > m.clientWidth + 0.5) m.dataset.over = 1, m.style.overflow = 'visible', m.classList.add('wide');
}});
</script>
</body></html>"""
out.write_text(page, encoding="utf-8")
print("wrote", out, len(u.equations), "equations,", len(used), "symbols")

import shutil, subprocess  # noqa: E401,E402
chrome = next((c for c in (shutil.which("chrome"), r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                           r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe") if c and Path(c).exists()), None)
if chrome:
    pdf = out.with_suffix(".pdf")
    subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--virtual-time-budget=20000",
                    f"--print-to-pdf={pdf.resolve()}", out.resolve().as_uri()], check=True, capture_output=True)
    print("printed", pdf)
