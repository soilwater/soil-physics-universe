"""Load the universe, look things up, and evaluate equations."""
from __future__ import annotations

import ast
import csv
import difflib
import functools
import inspect
import keyword
import re
import textwrap
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path

import numpy as np
import yaml

from . import units as un
from .expression import Expression, ExpressionError

ROOT = Path(__file__).resolve().parent.parent           # the project folder
if not (ROOT / "universe" / "variables.yaml").exists():
    ROOT = Path(__file__).resolve().parent              # installed from a wheel
DATA = ROOT / "universe"

LAYERS = ("definition", "balance", "flux", "constitutive", "governing", "solution", "estimation")
BASES = ("definition", "law", "theory", "semi_empirical", "regression")
DOMAINS = ("soil", "water", "heat", "gas", "solute")
REQUIRED = ("id", "name", "layer", "basis", "topic", "domains", "expr", "source")
OPTIONAL = ("known_as", "model", "where", "inverse", "solve_for", "units", "requires", "valid", "assumptions",
            "conditions", "derived_from", "solver", "solutions", "fitted_to", "note", "tests", "reviewed_by")


class UniverseError(Exception):
    """An error with a code, a message, and a suggested fix, so that people and agents can recover."""

    def __init__(self, code, message, fix=""):
        self.code, self.message, self.fix = code, message, fix
        super().__init__(f"{code}: {message}" + (f" {fix}" if fix else ""))


# ---- numeric functions the generated code may call ------------------------------------------
def _one_minus_pow(x, m, lib=np):
    with np.errstate(divide="ignore"):
        return -lib.expm1(m * lib.log1p(-x))


def _numpy_namespace():
    from scipy.special import erfc, exp1, gamma, k0, k1
    return {"exp": np.exp, "log": np.log, "log10": np.log10, "sqrt": np.sqrt, "abs": np.abs,
            "sin": np.sin, "cos": np.cos, "tan": np.tan, "acos": np.arccos, "erfc": erfc, "Gamma": gamma, "E1": exp1, "K0": k0, "K1": k1, "max": np.maximum, "min": np.minimum,
            "where": np.where, "one_minus_pow": _one_minus_pow, "sum": lambda x: np.sum(np.atleast_1d(x), axis=-1),
            "rank": lambda x: np.argsort(np.argsort(-np.atleast_1d(x), axis=-1, kind="stable"), axis=-1) + 1.0, "count": lambda x: float(np.atleast_1d(x).shape[-1])}


def _torch_namespace():
    import torch

    def tensors(*values):
        """Plain numbers take the precision of the tensors they are combined with."""
        kind = next((v.dtype for v in values if torch.is_tensor(v) and v.is_floating_point()), torch.float64)
        return [v if torch.is_tensor(v) else torch.as_tensor(v, dtype=kind) for v in values]

    names = {n: (lambda x, f=getattr(torch, n): f(*tensors(x))) for n in ("exp", "log", "log10", "sqrt", "abs", "sin", "cos", "tan", "acos", "erfc")}

    def where(c, a, b):
        return torch.where(torch.as_tensor(c), *tensors(a, b))

    # Both branches of a Piecewise are computed, and one NaN slope in the unused branch would spoil the gradients of a whole
    # batch. So bases <= 0 and Se = 1 are replaced before the operation. The infinite slope dK/dSe at saturation becomes zero.
    def power(x, p):
        if isinstance(p, int) or not (torch.is_tensor(x) or torch.is_tensor(p)):
            return x ** p
        x, p = tensors(x, p)
        inside = x > 0
        return torch.where(inside, torch.where(inside, x, torch.ones_like(x)) ** p, x.detach() ** p.detach())

    def one_minus_pow(x, m):
        x, m = tensors(x, m)
        inside = x < 1
        return torch.where(inside, -torch.expm1(m * torch.log1p(-torch.where(inside, x, torch.zeros_like(x)))),
                           _one_minus_pow(x.detach(), m.detach(), torch))

    def absent(*_):
        raise UniverseError("NO_TORCH", "E1, K0, and K1 have no differentiable version in PyTorch.", "Use the NumPy function.")
    return {**names, "where": where, "Gamma": lambda x: torch.exp(torch.lgamma(*tensors(x))), "E1": absent, "K0": absent, "K1": absent,
            "max": lambda a, b: torch.maximum(*tensors(a, b)),
            "min": lambda a, b: torch.minimum(*tensors(a, b)),
            "one_minus_pow": one_minus_pow, "power": power, "sum": lambda x: torch.sum(torch.atleast_1d(*tensors(x)), -1),
            "rank": lambda x: torch.argsort(torch.argsort(-torch.atleast_1d(*tensors(x)), stable=True)) + 1.0, "count": lambda x: float(torch.atleast_1d(*tensors(x)).shape[-1])}


_NAMESPACES = {"numpy": _numpy_namespace, "torch": _torch_namespace}


class _PowerCalls(ast.NodeTransformer):
    """x**p -> power(x, p)"""

    def visit_BinOp(self, node):
        self.generic_visit(node)
        if isinstance(node.op, ast.Pow):
            return ast.copy_location(ast.Call(ast.Name("power", ast.Load()), [node.left, node.right], []), node)
        return node


@dataclass
class Variable:
    """One entry of the registry. `range` and `value` are in `unit`, which is always SI."""
    id: str
    name: str
    latex: str
    unit: str
    kind: str                    # state, parameter, constant, coordinate
    range: list | None = None    # physical bounds; outside them is an error
    value: float | None = None   # constants
    default: float | None = None
    unless: list = field(default_factory=list)
    difference: bool = False
    show: str | None = None      # usual unit for display
    model: str | None = None     # parameters that belong to one model
    state_of: str | None = None  # the general quantity, e.g. theta for theta_i
    note: str | None = None

    @property
    def dims(self):
        return un.parse(self.unit).dims


@dataclass
class Result:
    """The answer to an evaluation, with everything needed to judge it."""
    variable: str
    value: object
    unit: str
    warnings: list = field(default_factory=list)
    defaults: dict = field(default_factory=dict)
    assumptions: list = field(default_factory=list)
    steps: list = field(default_factory=list)
    references: list = field(default_factory=list)
    conditions: list = field(default_factory=list)      # situations the equations are limited to
    difference: bool = False                            # a temperature difference, not a temperature

    def to(self, unit):
        """The same result in another unit."""
        if self.difference and un.parse(unit).offset:
            raise UniverseError("DIFFERENCE", f"{self.variable} is a temperature difference, not a temperature.", "Use .to('K').")
        return replace(self, value=un.convert(self.value, self.unit, unit), unit=unit)

    def __repr__(self):
        value = self.value if np.ndim(self.value) else f"{self.value:.6g}"
        text = f"{self.variable} = {value} {'' if self.unit == '1' else self.unit}".rstrip()
        return text + "".join(f"\n  only if: {c}" for c in self.conditions) + "".join(f"\n  warning: {w}" for w in self.warnings)


class Condition(Expression):
    """A limit on the inputs. A number may carry a unit: "d_p <= 50 um"."""

    def __init__(self, text):
        match = re.match(r"^(.+?) (<=|>=|<|>) (\S+) ([A-Za-z].*)$", text)
        self.unit = match.group(4) if match else None
        if match:
            left, sign, number, unit = match.groups()
            super().__init__(f"{left} {sign} {un.to_si(float(number), unit)!r}")
            self.limited = Expression(left)
        else:
            super().__init__(text)
        self.text = text
        if not isinstance(self.node, ast.Compare):
            raise ExpressionError(f"'{text}' is not a comparison, such as 'h < 0'")

    def dimensions(self, dims):
        if self.unit is None:
            return super().dimensions(dims)
        if self.limited.dimensions(dims) != un.parse(self.unit).dims:
            raise ExpressionError(f"Wrong unit in '{self.text}'")
        return un.ONE


def _where(wrong):
    """Says how many elements of an array are wrong, and which is the first."""
    if not np.ndim(wrong):
        return ""
    return f" ({np.count_nonzero(wrong)} of {np.size(wrong)} values, the first at index {int(np.argmax(np.ravel(wrong)))})"


class Equation:
    """One record of the universe."""

    def __init__(self, record: dict, universe: "Universe"):
        self.record, self.universe = record, universe
        unknown = set(record) - set(REQUIRED) - set(OPTIONAL)
        missing = [k for k in REQUIRED if k not in record]
        self.id = record.get("id", "?")
        if unknown or missing:
            raise ExpressionError(f"{self.id}: unknown fields {sorted(unknown)}, missing fields {missing}")
        for key in ("requires", "valid"):                       # a mapping would be read as its keys, and the limits ignored
            if not isinstance(record.get(key, []), list):
                raise ExpressionError(f"{self.id}: `{key}` is a list of conditions, such as ['h < 0', 'theta <= 0.5']")
        for name in (self.id, *record.get("where", {})):        # these names become part of generated code
            if not (isinstance(name, str) and name.isascii() and name.isidentifier()) or keyword.iskeyword(name):
                raise ExpressionError(f"{name!r} is not a valid name.")
        self.name, self.layer, self.basis = record["name"], record["layer"], record["basis"]
        self.topic, self.domains = record["topic"], record["domains"]
        self.model, self.note = record.get("model"), record.get("note", "")
        self.known_as = record.get("known_as", "")   # the name the field uses for this method, e.g. Green-Ampt
        self.assumptions = record.get("assumptions", [])
        self.derived_from = record.get("derived_from", [])
        self.source, self.tests = record["source"], record.get("tests", [])
        self.units = record.get("units", {})
        self.conditions = record.get("conditions", "")
        self.solve_for = record.get("solve_for", {})
        left, _, right = record["expr"].partition(" = ")
        self.lhs, self.rhs = Expression(left), Expression(right)
        self.where = {k: Expression(v) for k, v in record.get("where", {}).items()}
        self.inverse = {k: Expression(v) for k, v in record.get("inverse", {}).items()}
        self.requires = [Condition(c) for c in record.get("requires", [])]
        self.valid = [Condition(c) for c in record.get("valid", [])]
        self.is_field = any(e.is_field for e in (self.lhs, self.rhs, *self.where.values()))
        self.output = None if self.is_field and self.lhs.text not in universe.variables else self.lhs.text
        names = dict.fromkeys([*self.lhs.names, *self.lhs.closures])
        for e in (*self.where.values(), self.rhs):
            names.update(dict.fromkeys([*e.names, *e.closures]))
        self.variables = [n for n in names if n not in self.where]
        self.inputs = [n for n in self.variables if n != self.output]

    def __repr__(self):
        return f"<Equation {self.id}: {self.record['expr']}>"

    # ---- typesetting ---------------------------------------------------------------------
    def _symbols(self):
        """The printed symbol of every name in the record."""
        symbols = {v: self.universe.variables[v].latex for v in self.variables}
        symbols.update({w: local_symbol(w) for w in self.where})
        for e in (self.lhs, self.rhs, *self.where.values(), *self.requires, *self.valid):
            for n in (*e.names, *e.closures):
                if n not in symbols:
                    symbols[n] = self.universe.variables[n].latex
        return symbols

    def latex(self) -> str:
        s = self._symbols()
        lines = [f"{self.lhs.latex(s)} = {self.rhs.latex(s)}"]
        lines += [f"{s[k]} = {e.latex(s)}" for k, e in self.where.items()]
        return lines[0] if len(lines) == 1 else r"\begin{gathered} " + r" \\ ".join(lines) + r" \end{gathered}"

    def mathml(self) -> list[str]:
        """One MathML row per line: the equation, then its `where` terms."""
        from .expression import symbol_mathml
        s = self._symbols()
        pairs = [(self.lhs.mathml(s), self.rhs)] + [(symbol_mathml(s[k]), e) for k, e in self.where.items()]
        return [f"<mrow>{left}<mo>=</mo>{e.mathml(s)}</mrow>" for left, e in pairs]

    def sympy(self):
        """The record as a SymPy equation, for symbolic work."""
        import sympy
        names = {}
        for k, e in self.where.items():
            names[k] = e.sympy(names)
        return sympy.Eq(self.lhs.sympy(), self.rhs.sympy(names), evaluate=False)

    # ---- code ----------------------------------------------------------------------------
    def python(self, want=None) -> str:
        """Source of a plain function. Physical constants have defaults. The values are in SI, except for the variables in `units`."""
        want = want or self.output
        expression = self.rhs if want == self.output else self.inverse[want]
        args = self.inputs if want == self.output else [v for v in self.variables if v != want]
        known = self.universe.variables
        fixed = {v: known[v].default if known[v].value is None else known[v].value for v in args}      # optional inputs, then constants
        fixed = {v: fixed[v] for v in sorted(args, key=lambda v: known[v].value is not None) if fixed[v] is not None}
        lines = [f"def {self.id}({', '.join([v for v in args if v not in fixed] + [f'{v}={float(self._convert(v, x))!r}' for v, x in fixed.items()])}):",
                 *self._docstring(want, [*(v for v in args if v not in fixed), *fixed], self.units)]
        if want == self.output:
            lines += [f"    {k} = {e.python()}" for k, e in self.where.items()]
        return "\n".join([*lines, f"    return {expression.python()}"])

    def _docstring(self, want, args, units):
        def describe(v):
            return f"{v}: {self.universe.variables[v].name} [{units.get(v, self.universe.variables[v].unit)}]"
        parts = [f"{self.name}.", f"Gives {describe(want)}", *(f"  {describe(v)}" for v in args)]
        parts += [f"Only for: {self.conditions}"] if self.conditions else []
        parts += [" ".join(self.note.split())] if self.note else []
        parts += [f"Source: {', '.join(self.source)}"]
        wrapped = [line for part in parts for line in textwrap.wrap(part, 110, subsequent_indent="    " if part.startswith("  ") else "")]
        text = "\n".join(f"    {line}" for line in wrapped).strip().replace("\\", "\\\\")
        return f'    """{text}\n    """'.split("\n")

    def function(self, want=None, backend="numpy"):
        """Compiled function of SI values that returns SI. It checks no limits. backend='torch' keeps gradients."""
        native, want = self._native(want, backend), want or self.output
        if not self.units:
            return native
        names = native.__code__.co_varnames[:native.__code__.co_argcount]

        @functools.wraps(native)
        def function(*args, **given):
            given = {**dict(zip(names, args)), **given}
            return self._convert(want, native(**{k: self._convert(k, v) for k, v in given.items()}), back=True)
        function.__doc__ = "\n".join(self._docstring(want, names, {})).strip().strip('"')                # this one takes and returns SI
        function.__signature__ = inspect.Signature([p if p.default is p.empty else p.replace(default=float(self._convert(k, p.default, back=True)))
                                                    for k, p in inspect.signature(native).parameters.items()])
        return function

    def _native(self, want=None, backend="numpy"):
        """The same in the fixed units of a regression."""
        self._refuse_field()
        space, tree = _NAMESPACES[backend](), ast.parse(self.python(want))      # built from the whitelisted tree
        if backend == "torch":
            tree = ast.fix_missing_locations(_PowerCalls().visit(tree))
        exec(compile(tree, f"<{self.id}>", "exec"), space)
        return space[self.id]

    def _refuse_field(self):
        if self.is_field:
            fix = []
            if self.record.get("solver"):
                fix.append(f"Solve it numerically with {self.record['solver']}.")
            if self.record.get("solutions"):
                fix.append("Solutions for particular conditions: " + ", ".join(self.record["solutions"]) + ".")
            raise UniverseError("NOT_EVALUABLE", f"{self.id} is a field equation (it has derivatives, "
                                "integrals, or unspecified functions).", " ".join(fix))

    @cached_property
    def _compiled(self):
        return {w: self._native(w) for w in (self.output, *self.inverse)}

    def directions(self):
        """Variables this record may be used to compute."""
        return [] if self.is_field else [self.output, *self.inverse, *self.solve_for]

    # ---- evaluation ----------------------------------------------------------------------
    def evaluate(self, want=None, strict=False, **given) -> Result:
        """Compute `want` (default: the variable on the left side).

        Values are SI numbers, strings with units ("-100 cm"), or (value, unit) pairs.
        With strict=True a bare number is refused for a variable that has units.
        """
        self._refuse_field()
        want = want or self.output
        uni = self.universe
        if want not in self.directions():
            raise UniverseError("NOT_INVERTIBLE", f"{self.id} does not give {want}.",
                                f"It gives: {', '.join(self.directions())}.")
        si, defaults, warnings = {}, {}, []
        needed = [v for v in self.variables if v != want]
        for name in given:
            if name not in needed:
                raise UniverseError("UNKNOWN_INPUT", f"{self.id} does not take {name}.",
                                    f"It needs: {', '.join(needed)}.")
        for name in needed:
            var = uni.variables[name]
            if name in given:
                si[name] = uni.quantity(name, given[name], strict)
            elif var.value is not None:
                si[name] = var.value
            elif var.default is not None:
                si[name] = defaults[name] = var.default
        missing = [n for n in needed if n not in si]
        if missing:
            raise UniverseError("MISSING_INPUT", f"{self.id} needs {', '.join(missing)}.",
                                "; ".join(f"{m}: {uni.variables[m].name} [{uni.variables[m].unit}]" for m in missing))
        for name, value in si.items():
            uni.check_range(name, value)
        if want in self.solve_for:
            value = self._solve(want, si)
        else:
            value = self._run(want, si)
        uni.check_finite(self.id, want, value)
        everything = {**si, want: value}
        self._check_conditions(everything, warnings)
        if want in self.inverse:
            self._check_round_trip(want, everything)
        uni.check_range(want, value, computed=True)
        for name, d in defaults.items():
            unit = uni.variables[name].unit
            warnings.append(f"{name} was not given; used the default {d:g}" + (f" {unit}" if unit != "1" else ""))
        if self.layer == "estimation" and self.basis in ("semi_empirical", "regression"):
            if self.topic == "Heat dissipation sensing":
                warnings.append(f"{self.id} is the calibration of one type of sensor")
            elif self.topic == "Pedotransfer functions":
                warnings.append(f"{self.id} is a fit to a limited set of soils")
            else:
                warnings.append(f"{self.id} is an empirical estimate; check it against local measurements")
        step = {"equation": self.id, "gives": want, "value": value, "unit": uni.variables[want].unit,
                "from": {k: v for k, v in si.items()}}
        return Result(want, value, uni.variables[want].unit, warnings, defaults,
                      list(self.assumptions), [step], list(self.source),
                      [self.conditions] if self.conditions else [], uni.variables[want].difference)

    def _convert(self, name, value, back=False):
        """Between SI and the fixed units of a regression."""
        if name not in self.units:
            return value
        return (un.to_si if back else un.from_si)(value, self.units[name])

    def _run(self, want, si):
        args = self.inputs if want == self.output else [v for v in self.variables if v != want]
        values = {a: np.asarray(self._convert(a, si[a]), dtype=float) for a in args}
        with np.errstate(all="ignore"):
            result = self._compiled[want](**values)
        result = self._convert(want, result, back=True)
        return result if np.ndim(result) else float(result)

    def _solve(self, want, si):
        from scipy.optimize import brentq
        if any(np.ndim(v) for v in si.values()):
            names, arrays = list(si), np.broadcast_arrays(*si.values())
            found = [self._solve(want, dict(zip(names, map(float, row)))) for row in zip(*(x.ravel() for x in arrays))]
            return np.reshape(found, arrays[0].shape)
        low, high = (self.universe.quantity(want, x) for x in self.solve_for[want])
        if low * high > 0 and abs(np.log10(abs(high / low))) > 2:
            grid = np.sign(low) * np.geomspace(abs(low), abs(high), 400)
        else:
            grid = np.linspace(low, high, 400)

        def residual(x):
            return np.asarray(self._run(self.output, {**si, want: x})) - si[self.output]

        y = residual(grid) * np.ones_like(grid)
        roots = [float(grid[i]) for i in np.flatnonzero(y == 0)]
        for i in np.flatnonzero(y[:-1] * y[1:] < 0):
            roots.append(brentq(lambda x: float(residual(x)), grid[i], grid[i + 1], xtol=1e-14 * abs(grid[i]) + 1e-300,
                                rtol=1e-13))
        unit = self.universe.variables[want].unit
        if not roots:
            raise UniverseError("NO_SOLUTION", f"{self.id} has no solution for {want} between "
                                f"{low:g} and {high:g} {unit}.", "Check the inputs and their units.")
        if len(roots) > 1:
            raise UniverseError("NOT_UNIQUE", f"{self.id} has several solutions for {want}: "
                                + ", ".join(f"{r:g}" for r in roots[:5]) + f" {unit}.", "")
        return roots[0]

    def _check_conditions(self, values, warnings):
        native = {k: self._convert(k, v) for k, v in values.items()}
        for expression, fatal in [(e, True) for e in self.requires] + [(e, False) for e in self.valid]:
            needed = set(expression.names)
            if any(n not in native and self.universe.variables[n].value is None for n in needed):
                continue                # only when a parameter set is checked without its states
            space = {**_numpy_namespace(), **native}
            space.update({n: self.universe.variables[n].value for n in needed - set(space)
                          if n in self.universe.variables})
            with np.errstate(all="ignore"):
                met = np.asarray(eval(expression.python(), space))  # built from the whitelisted tree
            if not np.all(met):
                shown = ", ".join(f"{n} = {native[n]:g}" + (f" {self.units.get(n, self.universe.variables[n].unit)}"
                                  if self.universe.variables[n].unit != "1" else "")
                                  for n in expression.names if n in native and not np.ndim(native[n]))
                if fatal:
                    raise UniverseError("OUT_OF_DOMAIN", f"{self.id} requires {expression.text}; got {shown or 'arrays that violate it'}{_where(~met)}.",
                                        self.note)
                warnings.append(f"{self.id} is recommended for {expression.text}; got {shown or 'values outside it'}{_where(~met)}")

    def _check_round_trip(self, want, values):
        back = self._run(self.output, {k: v for k, v in values.items() if k != self.output})
        target = values[self.output]
        if not np.allclose(back, target, rtol=1e-6, atol=np.where(np.asarray(target) == 0, 1e-12, 0)):
            raise UniverseError("NO_SOLUTION", f"{self.id} cannot give {self.output} = {target} for any {want}.",
                                "The requested value is outside what the equation can produce.")


def local_symbol(name: str) -> str:
    """Symbol of a `where` term: x_a becomes x_{a}, Gamma_0 becomes \\Gamma_{0}."""
    from .expression import GREEK
    head, _, tail = name.partition("_")
    head = f"\\{head}" if head in GREEK else head if len(head) == 1 else f"\\mathrm{{{head}}}"
    return f"{head}_{{{tail}}}" if tail else head


class Universe:
    """All records, the registry, the references, and the soil parameter sets."""

    def __init__(self, path=DATA):
        self.path = Path(path)

        def load(name):
            with open(self.path / name, encoding="utf-8") as f:
                return yaml.safe_load(f)

        self.variables = {k: Variable(id=k, **v) for k, v in load("variables.yaml").items()}
        self.assumptions = load("assumptions.yaml")
        self.references = load("references.yaml")
        self.soils = load("soils.yaml")
        for table in self.soils.values():
            table["source"] = [table["source"]] if isinstance(table["source"], str) else table["source"]
        self.texture_classes = load("texture_classes.yaml")
        self.datasets = load("datasets.yaml")
        self.benchmarks = load("benchmarks.yaml")
        self.equations: dict[str, Equation] = {}
        for file in sorted((self.path / "equations").glob("*.yaml")):
            for record in load(f"equations/{file.name}"):
                eq = Equation(record, self)
                if eq.id in self.equations:
                    raise ExpressionError(f"Duplicate equation id {eq.id} in {file.name}")
                self.equations[eq.id] = eq

    def __repr__(self):
        return f"<Universe: {len(self.equations)} equations, {len(self.variables)} variables>"

    def __getitem__(self, equation_id) -> Equation:
        return self.get(equation_id)

    # ---- looking things up ---------------------------------------------------------------
    def get(self, equation_id) -> Equation:
        if equation_id in self.equations:
            return self.equations[equation_id]
        near = difflib.get_close_matches(equation_id, self.equations, n=3, cutoff=0.4)
        raise UniverseError("UNKNOWN_EQUATION", f"No equation '{equation_id}'.",
                            f"Did you mean {', '.join(near)}?" if near else "Use search().")

    def variable(self, variable_id) -> Variable:
        if variable_id in self.variables:
            return self.variables[variable_id]
        near = difflib.get_close_matches(variable_id, self.variables, n=3, cutoff=0.4)
        raise UniverseError("UNKNOWN_VARIABLE", f"No variable '{variable_id}'.",
                            f"Did you mean {', '.join(near)}?" if near else "See variables.yaml.")

    def search(self, text="", domain=None, layer=None, variable=None, model=None) -> list[Equation]:
        """Equations that match all the given filters. Those with every word of `text`, or if there are none, with the most words."""
        words = [re.compile(r"\b" + re.escape(w)) for w in text.lower().split()]
        hits = []
        for eq in self.equations.values():
            if (domain and domain not in eq.domains) or (layer and eq.layer != layer) \
                    or (variable and variable not in eq.variables) or (model and eq.model != model):
                continue
            body = " ".join([eq.id, eq.name, eq.known_as, eq.topic, eq.note, eq.record.get("fitted_to", ""), *eq.source,
                             *(self.variables[v].name for v in eq.variables)]).lower().replace("_", " ")
            found = sum(bool(w.search(body)) for w in words)
            if found or not words:
                hits.append((found, sum(bool(w.search(f"{eq.id} {eq.name} {eq.known_as}".lower().replace("_", " "))) for w in words), eq))
        best = max((h[0] for h in hits), default=0)
        return [h[2] for h in sorted(hits, key=lambda h: -h[1]) if h[0] == best]

    def evaluate(self, equation_id, want=None, strict=False, **given) -> Result:
        return self.get(equation_id).evaluate(want, strict, **given)

    def soil(self, set_id, soil) -> dict:
        """A published parameter set in SI, for example soil('carsel_parrish_1988', 'loam'). Spread, if known: universe.soils[set_id]["sd"], in the published units."""
        if set_id not in self.soils:
            raise UniverseError("UNKNOWN_SOIL_SET", f"No soil set '{set_id}'.", f"Available: {', '.join(self.soils)}.")
        table = self.soils[set_id]
        if soil not in table["soils"]:
            raise UniverseError("UNKNOWN_SOIL", f"No soil '{soil}' in {set_id}.", f"Available: {', '.join(table['soils'])}.")
        return {name: un.to_si(float(value), unit) for (name, unit), value
                in zip(table["columns"].items(), table["soils"][soil])}

    def texture_class(self, f_sand, f_clay) -> str:
        """The USDA texture class of a soil from its mass fractions of sand and clay, for example texture_class(0.40, 0.20)."""
        sand, clay = (round(100 * self.quantity(k, x), 9) for k, x in (("f_sand", f_sand), ("f_clay", f_clay)))
        if sand < 0 or clay < 0 or sand + clay > 100:
            raise UniverseError("OUT_OF_RANGE", f"Sand {sand:g}% and clay {clay:g}% are not a texture.", "Give fractions between 0 and 1 that add up to 1 at most.")
        known = {"sand": sand, "clay": clay, "silt": round(100 - sand - clay, 9)}
        return next(name for name, ways in self.texture_classes.items()
                    if any(all(eval(limit, {"__builtins__": {}}, known) for limit in way) for way in ways))

    def dataset(self, name, need=(), **match) -> dict:
        """Measured soils as arrays in SI, one per column, ready to pass to evaluate and compute.

        dataset("gshp", need=["K_s", "f_clay"], texture="loam") keeps the rows that have those values and that texture.
        Numbers that were not measured are NaN, so list the columns you will use in `need`.
        """
        if name not in self.datasets:
            raise UniverseError("UNKNOWN_DATASET", f"No dataset '{name}'.", f"Available: {', '.join(self.datasets)}.")
        about = self.datasets[name]
        with open(self.path / "data" / about["file"], encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        need = [need] if isinstance(need, str) else need
        for column in (*need, *match):
            if column not in rows[0]:
                raise UniverseError("UNKNOWN_COLUMN", f"{name} has no column '{column}'.", f"It has: {', '.join(rows[0])}.")
        rows = [r for r in rows if all(r[c] for c in need) and all(r[c] == str(v) for c, v in match.items())]
        if not rows:
            with open(self.path / "data" / about["file"], encoding="utf-8", newline="") as f:
                values = {c: sorted({r[c] for r in csv.DictReader(f)} - {""}) for c in match}
            listed = "".join(f" {c} is one of: {', '.join(v)}." for c, v in values.items() if len(v) <= 40)
            raise UniverseError("NO_ROWS", f"No row of {name} has all of this.", "Ask for fewer columns, or check the spelling." + listed)
        table = {}
        for column in rows[0]:
            values = [r[column] for r in rows]
            if column in about["columns"]:
                table[column] = un.to_si(np.array([float(v or "nan") for v in values]), about["columns"][column])
            elif column in ("latitude", "longitude", "top_cm", "bottom_cm"):
                table[column] = np.array([float(v or "nan") for v in values])
            else:
                table[column] = np.array(values)
        return table

    # ---- connections ---------------------------------------------------------------------
    def connections(self, equation_id) -> dict:
        """Typed links of one record. Only `derived_from` is written by hand."""
        eq = self.get(equation_id)
        form = eq.lhs.structure() + "=" + eq.rhs.structure()
        others = [o for o in self.equations.values() if o is not eq]

        def rival(e):           # retention models give theta or Se, but they compete all the same
            return e.model and e.topic == "Water retention" and "h" in e.inputs

        feeds = [o.id for o in others if eq.output and not eq.is_field and eq.output in o.inputs]
        return {
            "derived_from": list(eq.derived_from),
            "leads_to": [o.id for o in others if eq.id in o.derived_from],
            "alternatives": [o.id for o in others if eq.output and o.output and not o.is_field and o.topic == eq.topic
                             and (o.output == eq.output or rival(eq) and rival(o) and o.model != eq.model)],
            "output_used_by": feeds,
            "same_form": [o.id for o in others if not eq.where and not o.where
                          and o.lhs.structure() + "=" + o.rhs.structure() == form],
        }

    # ---- values --------------------------------------------------------------------------
    def quantity(self, variable_id, value, strict=False):
        """An SI value from a number, a string with units, or a (value, unit) pair."""
        var = self.variable(variable_id)
        unit = None
        if isinstance(value, str):
            match = re.match(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*(.*?)\s*$", value)
            if not match:
                raise UniverseError("BAD_VALUE", f"Cannot read '{value}' for {variable_id}.", "Write it like '-100 cm'.")
            value, unit = float(match.group(1)), match.group(2) or None
        elif isinstance(value, (tuple, list)) and len(value) == 2 and isinstance(value[1], str):
            value, unit = value
        if unit is None:
            if strict and var.unit != "1" and var.dims != un.ONE:
                raise UniverseError("UNIT_NEEDED", f"{variable_id} has units of {var.unit}.",
                                    f"Write it like '{value} {var.show or var.unit}'.")
            unit = var.unit
        if var.difference and isinstance(unit, str) and unit != var.unit and un.same_dimension(unit, var.unit) and un.parse(unit).offset:
            raise UniverseError("DIFFERENCE", f"{variable_id} is a temperature difference, not a temperature.",
                                f"Write it as '{np.asarray(value).tolist()} K'.")
        try:
            si = un.to_si(np.asarray(value, dtype=float), unit, var.unit)
        except un.UnitError as err:
            raise UniverseError("BAD_UNIT", f"{variable_id}: {err}", f"Use units compatible with {var.unit}.") from None
        if np.any(np.isnan(si)):
            raise UniverseError("BAD_VALUE", f"{variable_id} contains NaN{_where(np.isnan(si))}.", "Remove missing values first.")
        return si if si.ndim else float(si)

    def check_range(self, variable_id, value, computed=False):
        var = self.variables[variable_id]
        if not var.range:
            return
        low, high = var.range
        slack = 1e-9 * max(abs(x) for x in (low or 0, high or 0, 1e-300))
        wrong = np.zeros(np.shape(value), dtype=bool)
        if low is not None:
            wrong |= np.asarray(value) < low - slack
        if high is not None:
            wrong |= np.asarray(value) > high + slack
        if np.any(wrong):
            shown = f"{value:g}" if not np.ndim(value) else f"an array{_where(wrong)}"
            limits = f"{'-inf' if low is None else low} to {'inf' if high is None else high} {var.unit}"
            raise UniverseError("OUT_OF_RANGE", f"{'Computed ' if computed else ''}{variable_id} = {shown} "
                                f"is outside its physical range ({limits}).",
                                var.note or "Check the inputs and their units.")

    def check_finite(self, equation_id, variable_id, value):
        if not np.all(np.isfinite(value)):
            raise UniverseError("NOT_FINITE", f"{equation_id} gave a non-finite {variable_id}.",
                                "An input is outside the mathematical domain of the equation, or the result is too large to represent.")

    # ---- routes --------------------------------------------------------------------------
    def routes(self, want, known, model=None, max_steps=16, mixed=False, using=()):
        from .routes import find
        return find(self, want, known, model, max_steps, mixed, using)

    def compute(self, want, route=None, model=None, strict=False, mixed=False, using=(), **given) -> Result:
        from .routes import compute
        return compute(self, want, given, route, model, strict, mixed, using)


def load(path=DATA) -> Universe:
    """Load the universe."""
    return Universe(path)
