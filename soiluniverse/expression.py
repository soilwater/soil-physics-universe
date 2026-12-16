"""One expression in, everything out.

Equations are written in a small, whitelisted subset of Python syntax. From the parsed
tree this module generates LaTeX, MathML, Python, SymPy, and dimensions, so
the typeset formula and the code that runs can never disagree.

Grammar: numbers, registered variable IDs, ``+ - * / **``, comparisons, and

    exp log log10 sqrt abs sin cos tan acos erfc Gamma max min
    E1 K0 K1                              exponential integral, modified Bessel functions
    sum(x)                                sum over the classes of an input given as a list
    rank(x)  count(x)                     place of a class, 1 for the largest value, and number of classes
    one_minus_pow(x, m)                   1 - (1 - x)**m, accurate for small x
    Piecewise((value, condition), ..., (value, True))
    D(y, x)  Dt(y, x)                     partial and total derivative
    Integral(f, x, a, b)                  definite integral (``oo`` is infinity)
    K(h)                                  a registered variable used as a function

The last three groups are for field equations, which are not evaluated directly.
"""
from __future__ import annotations

import ast
from fractions import Fraction
from html import escape

from .units import ONE, describe

FUNCTIONS = {"exp": 1, "log": 1, "log10": 1, "sqrt": 1, "abs": 1, "sin": 1, "cos": 1, "tan": 1, "acos": 1,
             "erfc": 1, "Gamma": 1, "E1": 1, "K0": 1, "K1": 1, "max": 2, "min": 2, "one_minus_pow": 2, "sum": 1, "rank": 1, "count": 1}
FIELD = {"D", "Dt", "Integral"}
RESERVED = set(FUNCTIONS) | FIELD | {"Piecewise", "oo", "True"}

_BINARY = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.Pow: "**"}
_COMPARE = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "=="}


class ExpressionError(ValueError):
    """The expression uses something outside the grammar, or is dimensionally wrong."""


def _parse(text: str) -> ast.expr:
    try:
        node = ast.parse(text.strip(), mode="eval").body
    except SyntaxError as err:
        raise ExpressionError(f"Cannot parse '{text}': {err.msg}") from None
    _check(node, text)
    return node


def _check(node, text):
    def fail(what):
        raise ExpressionError(f"{what} is not allowed in '{text}'")

    if isinstance(node, ast.Constant):
        if node.value is True or type(node.value) in (int, float):
            return
        fail(repr(node.value))
    elif isinstance(node, ast.Name):
        return
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        _check(node.operand, text)
    elif isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        _check(node.left, text)
        _check(node.right, text)
    elif isinstance(node, ast.Compare) and all(type(o) in _COMPARE for o in node.ops):
        for child in [node.left, *node.comparators]:
            _check(child, text)
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
        name, args = node.func.id, node.args
        if name == "Piecewise":
            if not args or not all(isinstance(a, ast.Tuple) and len(a.elts) == 2 for a in args):
                fail("Piecewise without (value, condition) pairs")
            last = args[-1].elts[1]
            if not (isinstance(last, ast.Constant) and last.value is True):
                fail("Piecewise without a final (value, True)")
            for pair in args:
                for child in pair.elts:
                    _check(child, text)
            return
        counts = {"D": 2, "Dt": 2, "Integral": 4, **FUNCTIONS}
        if name in counts and len(args) != counts[name]:
            fail(f"{name} with {len(args)} arguments")
        if name in FIELD and not isinstance(args[1], ast.Name):
            fail(f"{name} over something that is not a variable")
        for child in args:
            _check(child, text)
    else:
        fail(type(node).__name__)


def _calls(node):
    return {n.func.id for n in ast.walk(node)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}


class Expression:
    """A parsed expression. Typesetting methods take a map from variable ID to LaTeX."""

    def __init__(self, text: str):
        self.text = " ".join(str(text).split())
        self.node = _parse(self.text)
        calls = _calls(self.node)
        self.closures = sorted(calls - RESERVED)
        self.is_field = bool(calls & FIELD) or bool(self.closures)
        seen = dict.fromkeys(n.id for n in ast.walk(self.node) if isinstance(n, ast.Name))
        self.names = [n for n in seen if n not in RESERVED]

    def __repr__(self):
        return f"Expression({self.text!r})"

    def latex(self, symbols) -> str:
        return _latex(_layout(self.node), symbols)

    def mathml(self, symbols) -> str:
        return _mathml(_layout(self.node), symbols)

    def python(self) -> str:
        return _code(self.node)

    def sympy(self, names=None):
        """SymPy object; every ID becomes a real symbol of the same name."""
        import sympy
        return _sympy(self.node, sympy, names or {})

    def dimensions(self, dims):
        """Dimensions of the result, or None for a bare zero. Raises if inhomogeneous."""
        return _dimensions(self.node, dims)

    def structure(self) -> str:
        """The expression with names removed, for finding equations of the same form."""
        return _structure(self.node)


# ---- layout: a neutral tree from which both LaTeX and MathML are written -------------------
def _prec(node):
    if isinstance(node, ast.BinOp):
        return {ast.Add: 1, ast.Sub: 1, ast.Mult: 2, ast.Div: 2, ast.Pow: 4}[type(node.op)]
    if isinstance(node, ast.UnaryOp):
        return 1
    return 5


def _paren(node, needed, inline=False):
    inner = _layout(node, inline)
    return ("fence", "(", inner, ")") if needed else inner


def _starts_with_number(node):
    while isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mult, ast.Pow)):
        node = node.left
    return isinstance(node, ast.Constant)


def _layout(node, inline=False):
    """`inline` writes fractions with a slash, for exponents."""
    if isinstance(node, ast.Constant):
        return ("num", node.value)
    if isinstance(node, ast.Name):
        return ("op", "∞") if node.id == "oo" else ("sym", node.id)
    if isinstance(node, ast.UnaryOp):
        return ("row", [("op", "−" if isinstance(node.op, ast.USub) else "+"),
                        _paren(node.operand, _prec(node.operand) == 1, inline)])
    if isinstance(node, ast.Compare):
        signs = {"<": "<", "<=": "≤", ">": ">", ">=": "≥", "==": "="}
        row = [_layout(node.left, True)]
        for op, right in zip(node.ops, node.comparators):
            row += [("op", signs[_COMPARE[type(op)]]), _layout(right, True)]
        return ("row", row)
    if isinstance(node, ast.BinOp):
        left, right, op = node.left, node.right, type(node.op)
        if op is ast.Div:
            if inline:
                return ("row", [_paren(left, _prec(left) < 2 and not isinstance(left, ast.UnaryOp), True),
                                ("op", "/"), _paren(right, _prec(right) <= 2, True)])
            if isinstance(left, ast.UnaryOp) and isinstance(left.op, ast.USub):
                return ("row", [("op", "−"), ("frac", _layout(left.operand), _layout(right))])
            return ("frac", _layout(left), _layout(right))
        if op is ast.Pow:
            call = isinstance(left, ast.Call) and left.func.id not in ("abs", "one_minus_pow", "rank", "count")
            return ("sup", _paren(left, _prec(left) < 5 or call, inline), _layout(right, True))
        if op is ast.Mult:
            space = ("op", "×") if _starts_with_number(right) else ("space",)
            return ("row", [_paren(left, _prec(left) < 2 and not isinstance(left, ast.UnaryOp), inline),
                            space, _paren(right, _prec(right) < 2, inline)])
        wrap = isinstance(right, ast.UnaryOp) or (op is ast.Sub and _prec(right) == 1)
        return ("row", [_layout(left, inline), ("op", "+" if op is ast.Add else "−"),
                        _paren(right, wrap, inline)])
    name, args = node.func.id, node.args
    if name == "Piecewise":
        return ("cases", [(_layout(p.elts[0]), None if isinstance(p.elts[1], ast.Constant)
                           else _layout(p.elts[1])) for p in args])
    if name in ("D", "Dt"):
        d = ("op", "∂" if name == "D" else "d")
        simple = isinstance(args[0], ast.Name) or (
            isinstance(args[0], ast.Call) and args[0].func.id not in RESERVED)
        below = ("row", [d, _layout(args[1])])
        if simple:
            return ("frac", ("row", [d, _layout(args[0])]), below)
        return ("row", [("frac", d, below), ("fence", "[", _layout(args[0]), "]")])
    if name == "Integral":
        f, x, a, b = args
        return ("row", [("int", _layout(a, True), _layout(b, True)), _paren(f, _prec(f) == 1),
                        ("space",), ("op", "d"), _layout(x)])
    if name == "abs":
        return ("fence", "|", _layout(args[0], inline), "|")
    if name == "sqrt":
        return ("sqrt", _layout(args[0]))
    if name == "one_minus_pow":
        one = ast.Constant(1)
        power = ast.BinOp(ast.BinOp(one, ast.Sub(), args[0]), ast.Pow(), args[1])
        return ("fence", "[", _layout(ast.BinOp(one, ast.Sub(), power), inline), "]")
    if name == "sum":
        return ("row", [("op", "∑"), _paren(args[0], _prec(args[0]) == 1, inline)])
    if name in ("rank", "count"):
        return ("fn", name)
    inner = []
    for i, a in enumerate(args):
        inner += ([("op", ",")] if i else []) + [_layout(a, inline)]
    head = ("sym", name) if name not in RESERVED else ("fn", "ln" if name == "log" else name)
    return ("row", [head, ("fence", "(", ("row", inner), ")")])


def _number(value):
    """(mantissa text, exponent or None)"""
    if value == int(value) and abs(value) < 1e6:
        return str(int(value)), None
    text = repr(float(value))
    if "e" not in text and 1e-4 <= abs(value) < 1e6:
        return text, None
    mantissa, exponent = f"{value:.12e}".split("e")
    return mantissa.rstrip("0").rstrip("."), int(exponent)


_TEX = {"−": "-", "×": r"\times ", "≤": r"\le ", "≥": r"\ge ", "∂": r"\partial ", "∞": r"\infty ", "∑": r"\sum ",
        "d": r"\mathrm{d}", ",": ",\\,"}
_TEX_FN = {"ln": r"\ln", "exp": r"\exp", "log10": r"\log_{10}", "sin": r"\sin", "cos": r"\cos", "tan": r"\tan", "acos": r"\arccos",
           "max": r"\max", "min": r"\min", "erfc": r"\operatorname{erfc}", "Gamma": r"\Gamma",
           "rank": "i", "count": "n", "E1": "E_{1}", "K0": "K_{0}", "K1": "K_{1}"}


def _latex(t, sym):
    kind = t[0]
    if kind == "num":
        mantissa, exponent = _number(t[1])
        if exponent is None:
            return mantissa
        power = f"10^{{{exponent}}}"
        return power if mantissa == "1" else rf"{mantissa}\times {power}"
    if kind == "sym":
        return sym[t[1]]
    if kind == "op":
        return _TEX.get(t[1], t[1])
    if kind == "space":
        return r"\,"
    if kind == "fn":
        return _TEX_FN[t[1]]
    if kind == "row":
        return " ".join(_latex(x, sym) for x in t[1])
    if kind == "frac":
        return rf"\frac{{{_latex(t[1], sym)}}}{{{_latex(t[2], sym)}}}"
    if kind == "sup":
        return rf"{{{_latex(t[1], sym)}}}^{{{_latex(t[2], sym)}}}"
    if kind == "sqrt":
        return rf"\sqrt{{{_latex(t[1], sym)}}}"
    if kind == "fence":
        return rf"\left{t[1]} {_latex(t[2], sym)} \right{t[3]}"
    if kind == "int":
        return rf"\int_{{{_latex(t[1], sym)}}}^{{{_latex(t[2], sym)}}}"
    rows = [rf"{_latex(v, sym)} & " + (r"\text{otherwise}" if c is None else _latex(c, sym))
            for v, c in t[1]]
    return r"\begin{cases} " + r" \\ ".join(rows) + r" \end{cases}"


def _mathml(t, sym):
    kind = t[0]

    def m(x):
        return _mathml(x, sym)

    if kind == "num":
        mantissa, exponent = _number(t[1])
        if exponent is None:
            return f"<mn>{mantissa}</mn>"
        power = f"<msup><mn>10</mn><mn>{str(exponent).replace('-', '−')}</mn></msup>"
        return power if mantissa == "1" else f"<mrow><mn>{mantissa}</mn><mo>×</mo>{power}</mrow>"
    if kind == "sym":
        return symbol_mathml(sym[t[1]])
    if kind == "op":
        if t[1] in ("d", "∂"):
            return f'<mi mathvariant="normal">{t[1]}</mi>'
        return f"<mo>{escape(t[1])}</mo>"
    if kind == "space":
        return '<mspace width="0.17em"></mspace>'
    if kind == "fn":
        base, sub = {"rank": ("i", None), "count": ("n", None), "acos": ("arccos", None), "Gamma": ("Γ", None), "log10": ("log", "10"), "E1": ("E", "1"), "K0": ("K", "0"), "K1": ("K", "1")}.get(t[1], (t[1], None))
        return f"<msub><mi>{base}</mi><mn>{sub}</mn></msub>" if sub else f"<mi>{base}</mi>"
    if kind == "row":
        return "<mrow>" + "".join(m(x) for x in t[1]) + "</mrow>"
    if kind == "frac":
        return f"<mfrac>{m(t[1])}{m(t[2])}</mfrac>"
    if kind == "sup":
        return f"<msup>{m(t[1])}{m(t[2])}</msup>"
    if kind == "sqrt":
        return f"<msqrt>{m(t[1])}</msqrt>"
    if kind == "fence":
        return (f'<mrow><mo stretchy="true" form="prefix">{t[1]}</mo>{m(t[2])}'
                f'<mo stretchy="true" form="postfix">{t[3]}</mo></mrow>')
    if kind == "int":
        return f"<msubsup><mo>∫</mo>{m(t[1])}{m(t[2])}</msubsup>"
    rows = "".join(f"<mtr><mtd>{m(v)}</mtd><mtd>" + ("<mtext>otherwise</mtext>" if c is None else m(c))
                   + "</mtd></mtr>" for v, c in t[1])
    return ('<mrow><mo stretchy="true" form="prefix">{</mo><mtable columnalign="left left">'
            f"{rows}</mtable></mrow>")


# ---- symbols: the small piece of LaTeX allowed in the registry -----------------------------
GREEK = dict(zip(
    "alpha beta gamma delta epsilon varepsilon zeta eta theta kappa lambda mu nu xi pi rho sigma tau phi "
    "chi psi omega Gamma Delta Theta Lambda Phi Psi Omega ell varphi infty".split(),
    "α β γ δ ϵ ε ζ η θ κ λ μ ν ξ π ρ σ τ ϕ χ ψ ω Γ Δ Θ Λ Φ Ψ Ω ℓ φ ∞".split()))


def symbol_mathml(latex: str) -> str:
    r"""MathML for a symbol such as ``\theta_{r}``, ``K_{vT}`` or ``\Delta H``."""
    text, i, out = latex, 0, []

    def group():
        nonlocal i
        if text[i] != "{":
            return atom()
        depth, start = 0, i
        while True:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
            if depth == 0:
                return symbol_mathml(text[start + 1:i - 1])

    def atom():
        nonlocal i
        c = text[i]
        if c == "\\":
            j = i + 1
            while j < len(text) and text[j].isalpha():
                j += 1
            name, i = text[i + 1:j], j
            if name in GREEK:
                return f"<mi>{GREEK[name]}</mi>"
            if name == "mathrm":
                end = text.index("}", i)
                word, i = text[i + 1:end], end + 1
                return f'<mi mathvariant="normal">{escape(word)}</mi>'
            if name == "bar":
                return f"<mover>{group()}<mo>¯</mo></mover>"
            raise ExpressionError(f"LaTeX command \\{name} is not supported in symbol '{latex}'")
        i += 1
        if c.isdigit():
            while i < len(text) and text[i].isdigit():
                c, i = c + text[i], i + 1
            return f"<mn>{c}</mn>"
        return f"<mi>{c}</mi>" if c.isalpha() else f"<mo>{escape(c)}</mo>"

    while i < len(text):
        if text[i] == " ":
            i += 1
        elif text[i] in "_^":
            first, i = text[i], i + 1
            base, script = out.pop(), group()
            if i < len(text) and text[i] in "_^" and text[i] != first:
                i += 1
                other = group()
                sub, sup = (script, other) if first == "_" else (other, script)
                out.append(f"<msubsup>{base}{sub}{sup}</msubsup>")
            else:
                tag = "msub" if first == "_" else "msup"
                out.append(f"<{tag}>{base}{script}</{tag}>")
        else:
            out.append(group())
    return out[0] if len(out) == 1 else "<mrow>" + "".join(out) + "</mrow>"


# ---- code generation -----------------------------------------------------------------------
def _code(node):
    if isinstance(node, ast.Constant):
        return "True" if node.value is True else repr(float(node.value))
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.UnaryOp):
        return f"({'-' if isinstance(node.op, ast.USub) else '+'}{_code(node.operand)})"
    if isinstance(node, ast.BinOp):
        return f"({_code(node.left)} {_BINARY[type(node.op)]} {_code(node.right)})"
    if isinstance(node, ast.Compare):
        items = [node.left, *node.comparators]
        return "(" + " & ".join(f"({_code(a)} {_COMPARE[type(op)]} {_code(b)})"
                                for a, op, b in zip(items, node.ops, items[1:])) + ")"
    name, args = node.func.id, node.args
    if name == "Piecewise":
        text = _code(args[-1].elts[0])
        for pair in reversed(args[:-1]):
            value, condition = map(_code, pair.elts)
            text = f"where({condition}, {value}, {text})"
        return text
    if name not in FUNCTIONS:
        raise ExpressionError(f"'{name}' cannot be evaluated; this is a field equation")
    return f"{name}({', '.join(map(_code, args))})"


def _sympy(node, sp, names):
    def go(n):
        return _sympy(n, sp, names)

    if isinstance(node, ast.Constant):
        v = node.value
        return sp.true if v is True else sp.Integer(v) if isinstance(v, int) else sp.Float(v)
    if isinstance(node, ast.Name):
        return sp.oo if node.id == "oo" else names.get(node.id, sp.Symbol(node.id, real=True))
    if isinstance(node, ast.UnaryOp):
        return -go(node.operand) if isinstance(node.op, ast.USub) else go(node.operand)
    if isinstance(node, ast.BinOp):
        a, b, op = go(node.left), go(node.right), _BINARY[type(node.op)]
        if op == "/":
            return a / b
        return a ** b if op == "**" else a * b if op == "*" else a + b if op == "+" else a - b
    if isinstance(node, ast.Compare):
        rel = {"<": sp.Lt, "<=": sp.Le, ">": sp.Gt, ">=": sp.Ge, "==": sp.Eq}
        items = [node.left, *node.comparators]
        return sp.And(*[rel[_COMPARE[type(o)]](go(a), go(b))
                        for a, o, b in zip(items, node.ops, items[1:])])
    name, args = node.func.id, node.args
    if name == "Piecewise":
        return sp.Piecewise(*[(go(p.elts[0]), go(p.elts[1])) for p in args])
    a = [go(x) for x in args]
    if name in ("D", "Dt"):
        return sp.Derivative(a[0], a[1], evaluate=False)
    if name == "Integral":
        return sp.Integral(a[0], (a[1], a[2], a[3]))
    i, count = sp.Symbol("i", integer=True), sp.Symbol("n_classes", integer=True, positive=True)
    if name in ("rank", "count"):       # the symbolic form expects the classes in decreasing order
        return i if name == "rank" else count
    if name == "sum":                   # every symbol inside is a list with one value per class
        return sp.Sum(a[0].subs({s: sp.Indexed(s.name, i) for s in a[0].free_symbols - {i, count}}), (i, 1, count))
    if name == "log10":
        return sp.log(a[0], 10)
    if name == "one_minus_pow":
        return 1 - (1 - a[0]) ** a[1]
    if name == "E1":
        return sp.expint(1, a[0])
    if name in ("K0", "K1"):
        return sp.besselk(int(name[1]), a[0])
    if name in FUNCTIONS:
        return getattr(sp, {"abs": "Abs", "Gamma": "gamma", "max": "Max", "min": "Min"}.get(name, name))(*a)
    return sp.Function(name, real=True)(*a)


# ---- dimensions ----------------------------------------------------------------------------
def _constant(node):
    """Exact value of a purely numeric expression, else None."""
    if isinstance(node, ast.Constant):
        return Fraction(str(node.value))
    if isinstance(node, ast.UnaryOp):
        v = _constant(node.operand)
        return None if v is None else (-v if isinstance(node.op, ast.USub) else v)
    if isinstance(node, ast.BinOp) and not isinstance(node.op, ast.Pow):
        a, b = _constant(node.left), _constant(node.right)
        if a is None or b is None:
            return None
        op = _BINARY[type(node.op)]
        return a / b if op == "/" else a * b if op == "*" else a + b if op == "+" else a - b
    return None


def _dimensions(node, dims):
    show = ast.unparse

    def go(n):
        return _dimensions(n, dims)

    def same(a, b, what):
        da, db = go(a), go(b)
        if da is not None and db is not None and da != db:
            raise ExpressionError(
                f"{what}: '{show(a)}' is [{describe(da)}] but '{show(b)}' is [{describe(db)}]")
        return db if da is None else da

    def pure(n, what):
        d = go(n)
        if d not in (None, ONE):
            raise ExpressionError(f"{what} must be dimensionless: '{show(n)}' is [{describe(d)}]")

    if isinstance(node, ast.Constant):
        return None if node.value == 0 else ONE
    if isinstance(node, ast.Name):
        return None if node.id == "oo" else dims[node.id]
    if isinstance(node, ast.UnaryOp):
        return go(node.operand)
    if isinstance(node, ast.Compare):
        items = [node.left, *node.comparators]
        for a, b in zip(items, items[1:]):
            same(a, b, "Comparison")
        return ONE
    if isinstance(node, ast.BinOp):
        op = type(node.op)
        if op in (ast.Add, ast.Sub):
            return same(node.left, node.right, "Sum")
        a = go(node.left) or ONE
        if op is ast.Pow:
            pure(node.right, "Exponent")
            if a == ONE:
                return ONE
            power = _constant(node.right)
            if power is None:
                raise ExpressionError(f"'{show(node.left)}' has units but a variable exponent")
            return tuple(x * power for x in a)
        b = go(node.right) or ONE
        return tuple(x + y if op is ast.Mult else x - y for x, y in zip(a, b))
    name, args = node.func.id, node.args
    if name == "Piecewise":
        result = None
        for pair in args:
            if not isinstance(pair.elts[1], ast.Constant):
                go(pair.elts[1])
            d = go(pair.elts[0])
            if result is not None and d is not None and d != result:
                raise ExpressionError("Piecewise branches have different dimensions")
            result = result if d is None else d
        return result
    if name in ("D", "Dt"):
        return tuple(x - y for x, y in zip(go(args[0]) or ONE, go(args[1])))
    if name == "Integral":
        same(args[1], args[2], "Lower limit")
        same(args[1], args[3], "Upper limit")
        return tuple(x + y for x, y in zip(go(args[0]) or ONE, go(args[1])))
    if name == "sqrt":
        return tuple(x / 2 for x in (go(args[0]) or ONE))
    if name in ("rank", "count"):
        return ONE
    if name in ("abs", "sum"):
        return go(args[0])
    if name in ("max", "min"):
        return same(args[0], args[1], name)
    if name in FUNCTIONS:
        for a in args:
            pure(a, f"Argument of {name}")
        return ONE
    for a in args:
        go(a)
    return dims[name]


def _structure(node):
    def go(n):
        if isinstance(n, ast.Constant):
            return repr(n.value)
        if isinstance(n, ast.Name):
            return "x"
        if isinstance(n, ast.UnaryOp):
            return f"neg({go(n.operand)})"
        if isinstance(n, ast.Compare):
            return "cmp(" + ",".join(map(go, [n.left, *n.comparators])) + ")"
        if isinstance(n, ast.Tuple):
            return "(" + ",".join(map(go, n.elts)) + ")"
        if isinstance(n, ast.BinOp):
            parts = [go(n.left), go(n.right)]
            if isinstance(n.op, (ast.Add, ast.Mult)):
                parts.sort()
            return f"({_BINARY[type(n.op)].join(parts)})"
        head = n.func.id if n.func.id in RESERVED else "f"
        return f"{head}(" + ",".join(map(go, n.args)) + ")"

    return go(node)
