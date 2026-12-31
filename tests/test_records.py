"""Every record must be complete, consistent, dimensionally right, and numerically right."""
import re
from collections import Counter

import numpy as np
import yaml
import pytest

import soiluniverse
from soiluniverse import units
from soiluniverse.core import BASES, DATA, DOMAINS, LAYERS
from soiluniverse.expression import RESERVED, symbol_mathml

U = soiluniverse.load()
EQUATIONS = list(U.equations.values())
EVALUABLE = [e for e in EQUATIONS if not e.is_field]
CASES = [pytest.param(e, t, id=f"{e.id}-{i}") for e in EQUATIONS for i, t in enumerate(e.tests)]
by_id = pytest.mark.parametrize("eq", EQUATIONS, ids=lambda e: e.id)
evaluable = pytest.mark.parametrize("eq", EVALUABLE, ids=lambda e: e.id)


@pytest.mark.parametrize("var", U.variables.values(), ids=lambda v: v.id)
def test_variable(var):
    assert var.id.isidentifier() and var.id not in RESERVED
    assert var.kind in ("state", "parameter", "constant", "coordinate")
    assert units.parse(var.unit).factor == 1 and units.parse(var.unit).offset == 0, "registry units must be SI"
    assert (var.kind == "constant") == (var.value is not None)
    assert symbol_mathml(var.latex)
    if var.show:
        assert units.same_dimension(var.show, var.unit)
    if var.state_of:
        assert var.state_of in U.variables


MODELS = yaml.safe_load((DATA / "models.yaml").read_text(encoding="utf-8"))
SIMULATORS = ("DSSAT", "CropSyst", "APSIM", "WEPP", "SWAT", "EPIC", "HYDRUS")      # programs that use equations, not names of methods


def mentions(text, name):
    return re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text)


@pytest.mark.parametrize("var", U.variables.values(), ids=lambda v: v.id)
def test_variable_name(var):
    """The name says the quantity: not the source, and not how the value was obtained."""
    assert not re.search(r"\b(fitted|measured|calibrated|model of|et al)\b", var.name, re.I), var.name
    assert not any(mentions(var.name, s) for s in (*SIMULATORS, "FAO-56")), var.name
    if var.model:
        assert var.model in MODELS, f"add {var.model} to universe/models.yaml"
        assert var.name.startswith(MODELS[var.model]), f"a parameter of one model starts with its name: {MODELS[var.model]}"
    else:
        assert not any(mentions(var.name, m) for m in MODELS.values()), f"{var.name}: give it `model:` or drop the name of the model"


def test_equation_names():
    """Names say what an equation gives; the name the field uses is in known_as, and the source in source."""
    for eq in EQUATIONS:
        assert "(" not in eq.name and "(" not in eq.topic and "(" not in eq.known_as, eq.id
        assert not any(mentions(f"{eq.name} {eq.known_as} {eq.topic}", s) for s in SIMULATORS), eq.id
    same = Counter((eq.name, eq.known_as) for eq in EQUATIONS)
    assert not [k for k, n in same.items() if n > 1], "equations with the same name need known_as to tell them apart"


def test_no_orphans():
    used = {v for e in EQUATIONS for v in e.variables} | {c for s in U.soils.values() for c in s["columns"]}
    assert not set(U.variables) - used, "variables that no equation or soil table uses"
    cited = {r for e in EQUATIONS for r in e.source} | {r for s in U.soils.values() for r in s["source"]} | {"benham2009"}     # the texture classes
    assert not set(U.references) - cited, "references that nothing cites"
    assumed = {a for e in EQUATIONS for a in e.assumptions}
    assert not set(U.assumptions) - assumed, "assumptions that no equation uses"


@by_id
def test_vocabulary(eq):
    assert eq.layer in LAYERS and eq.basis in BASES
    assert eq.domains and set(eq.domains) <= set(DOMAINS)
    assert eq.model is None or eq.model in MODELS, f"add {eq.model} to universe/models.yaml"
    assert set(eq.assumptions) <= set(U.assumptions)
    assert eq.source and set(eq.source) <= set(U.references)
    for link in (*eq.derived_from, *eq.record.get("solutions", [])):
        assert link in U.equations and link != eq.id
    assert set(eq.units) <= set(eq.variables)
    for name in eq.where:
        assert name not in U.variables, f"local name {name} hides a registered variable"


@by_id
def test_symbols_are_registered(eq):
    for name in eq.variables:
        assert name in U.variables, f"{name} is not in variables.yaml"
    for condition in (*eq.requires, *eq.valid, *eq.inverse.values()):
        assert set(condition.names) <= set(eq.variables) | {v.id for v in U.variables.values() if v.value is not None}


@by_id
def test_dimensions(eq):
    dims = {v: U.variables[v].dims for v in U.variables}
    for name, unit in eq.units.items():
        assert units.same_dimension(unit, U.variables[name].unit)
    if eq.units:                       # fixed units: every variable is a plain number in its unit
        dims = {v: units.ONE for v in U.variables}
    local = dict(dims)
    for name, expression in eq.where.items():
        local[name] = expression.dimensions(local) or units.ONE
    left, right = eq.lhs.dimensions(local), eq.rhs.dimensions(local)
    assert right is None or left == right, f"left [{units.describe(left)}], right [{units.describe(right)}]"
    for name, expression in eq.inverse.items():
        assert expression.dimensions(local) == local[name]
    for condition in (*eq.requires, *eq.valid):
        condition.dimensions(local)


@by_id
def test_typesetting(eq):
    assert eq.latex().count("{") == eq.latex().count("}")
    from xml.dom.minidom import parseString
    for line in eq.mathml():
        parseString(line)


@by_id
def test_has_tests_and_conditions(eq):
    assert eq.is_field or eq.tests, "evaluable records need a numeric test"
    for t in eq.tests:
        assert t["kind"] in ("exact", "published", "hand")
        assert set(t) <= {"given", "expect", "kind", "why", "rtol", "atol"}, "a comma in `why` splits it: put the text in quotes"
    if eq.is_field and not eq.record.get("solutions"):
        assert eq.id in {"continuity", "bruce_klute", "drainage_characteristic", "actual_transpiration", "vapor_flux",
                         "liquid_flux_nonisothermal", "philip_de_vries", "total_heat_flux", "coupled_heat", "continuity_3d", "gas_continuity", "air_flux", "kinetic_sorption", "solute_flux", "solute_transport", "flux_concentration",
                         "mobile_immobile", "mobile_immobile_exchange", "integral_energy", "desorption_mean_diffusivity",
                         "richards_head", "richards_storage", "sorptivity_parlange", "microbial_growth"}, "say how to solve it"


@pytest.mark.parametrize("eq, case", CASES)
def test_expected_value(eq, case):
    got = eq.evaluate(**case["given"]).value
    want = U.quantity(eq.output, case["expect"])
    tolerance = case.get("rtol", 2e-5)
    assert np.isclose(got, want, rtol=tolerance, atol=case.get("atol", 0)), f"got {got}, expected {want}"


@pytest.mark.parametrize("eq, case", [c for c in CASES if c.values[0].directions()[1:]])
def test_inverse_round_trip(eq, case):
    given = {k: U.quantity(k, v) for k, v in case["given"].items()}
    out = eq.evaluate(**given).value
    for name in eq.directions()[1:]:
        if name not in given:
            continue
        known = {**{k: v for k, v in given.items() if k != name}, eq.output: out}
        if name == "h" and given["h"] >= 0 or eq.output in ("Se", "theta") and name == "h" and out == 0:
            continue                    # a saturated or fully dry soil does not define the head
        back = eq.evaluate(name, **known).value
        forward = eq.evaluate(**{**given, name: back}).value
        assert np.isclose(forward, out, rtol=1e-6, atol=1e-15)


@evaluable
def test_sympy_agrees(eq):
    """The symbolic form gives the same number as the compiled function."""
    import sympy
    if "sum(" in eq.record["expr"]:
        pytest.skip("a sum over lists; see test_sum_over_classes and test_capillary_bundles")
    case = eq.tests[-1]
    given = {k: U.quantity(k, v) for k, v in case["given"].items()}
    for v in eq.inputs:
        var = U.variables[v]
        given.setdefault(v, var.value if var.value is not None else var.default)
    native = {sympy.Symbol(k, real=True): sympy.Float(float(eq._convert(k, v)), 30) for k, v in given.items()}
    symbolic = eq.sympy().rhs.subs(native)
    got = eq._convert(eq.output, float(sympy.N(symbolic, 20)), back=True)
    assert np.isclose(got, eq.evaluate(**given).value, rtol=1e-8, atol=1e-12)


@evaluable
def test_arrays(eq):
    """Functions accept arrays."""
    given = {k: U.quantity(k, v) for k, v in eq.tests[0]["given"].items()}
    first = next(iter(given))
    many = eq.evaluate(**{**given, first: np.full(3, given[first])}).value
    assert np.allclose(many, eq.evaluate(**given).value, rtol=1e-12)


@pytest.mark.parametrize("name", U.soils)
def test_soil_sets(name):
    table = U.soils[name]
    assert table["source"] and set(table["source"]) <= set(U.references)
    assert set(table.get("log10_sd", [])) <= set(table["columns"])
    for part in ("sd", "samples"):
        assert part not in table or list(table[part]) == list(table["soils"])
    assert all(len(row) == len(table["columns"]) and all(x is None or x >= 0 for x in row) for row in table.get("sd", {}).values())
    for soil in table["soils"]:
        values = U.soil(name, soil)
        assert len(values) == len(table["columns"]) == len(table["soils"][soil])
        for k, v in values.items():
            U.check_range(k, v)


@pytest.mark.parametrize("name", ["variables.yaml", "references.yaml", "soils.yaml"])
def test_no_duplicate_keys(name):
    """YAML keeps the last of two equal keys without a word."""
    import re
    keys = re.findall(r"^(\w+):", (U.path / name).read_text(encoding="utf-8"), re.M)
    assert len(keys) == len(set(keys)), sorted({k for k in keys if keys.count(k) > 1})


@evaluable
def test_every_input_is_tested(eq):
    """Some test must notice a change of 3% in each input. A test at zero, at saturation, or at a reference value hides errors."""
    def value(v, given):
        var = U.variables[v]
        return U.quantity(v, given[v]) if v in given else var.value if var.value is not None else var.default

    unseen = {v for v in eq.inputs if U.variables[v].value is None}
    if eq.id == "johansen_conductivity":
        unseen.discard("f_clay")        # only chooses between two formulas; each has a test
    if eq.id == "aggregate_geometric_mean_diameter":
        unseen.discard("w_ag")          # 3% more in every class cancels; test_sum_over_classes changes the classes
    if eq.id == "curve_number_average":
        unseen.discard("A_ar")        # 3% more of every area cancels; the tests change the areas
    for test in eq.tests:
        si = {v: value(v, test["given"]) for v in eq.inputs}
        with np.errstate(all="ignore"):
            base = eq._run(eq.output, si)
            unseen -= {v for v in unseen if abs(eq._run(eq.output, {**si, v: si[v] * 1.03}) - base) > 1e-6 * abs(base)}
    assert not unseen, f"no test notices a change of {sorted(unseen)}"
