"""Using the universe: units, errors that help, routes, safety."""
import numpy as np
import pytest

from soiluniverse import UniverseError, convert
from soiluniverse.export import ROOT
from soiluniverse.expression import Expression, ExpressionError

LOAM = {"theta_r": 0.078, "theta_s": 0.43, "alpha_vg": "0.036 cm-1", "n_vg": 1.56, "K_s": "24.96 cm d-1"}


def code(call):
    with pytest.raises(UniverseError) as caught:
        call()
    return caught.value.code


def test_units():
    assert convert(1, "cm/d", "m s-1") == pytest.approx(1.157407e-7, rel=1e-6)
    assert convert(20, "degC", "K") == pytest.approx(293.15)
    assert convert(1, "bar", "kPa") == pytest.approx(100)
    with pytest.raises(ValueError):
        convert(1, "cm", "kPa")
    with pytest.raises(ValueError):
        convert(1, "furlong", "m")


def test_value_formats(universe):
    values = [universe.evaluate("hydraulic_head", h=h, z=0).value for h in (-1.0, "-100 cm", (-100, "cm"), "-1e2 cm")]
    assert np.allclose(values, -1.0)


def test_errors_say_what_to_do(universe):
    vg = universe["vg_retention"]
    good = {"h": -1.0, "alpha_vg": 3.6, "n_vg": 1.5, "m_vg": 1 / 3}
    assert code(lambda: vg.evaluate(**{**good, "n_vg": 0.9})) == "OUT_OF_RANGE"
    assert code(lambda: vg.evaluate(**{**good, "n_vg": 1.0})) == "OUT_OF_DOMAIN"
    assert code(lambda: vg.evaluate(**{**good, "h": "-100 kPa"})) == "BAD_UNIT"
    assert code(lambda: vg.evaluate(**{**good, "h": float("nan")})) == "BAD_VALUE"
    assert code(lambda: vg.evaluate(strict=True, **good)) == "UNIT_NEEDED"
    assert code(lambda: vg.evaluate(h=-1.0)) == "MISSING_INPUT"
    assert code(lambda: vg.evaluate(**good, K_s=1)) == "UNKNOWN_INPUT"
    assert code(lambda: universe["topp"].evaluate("eps_b", theta=0.2)) == "NOT_INVERTIBLE"
    assert code(lambda: universe["richards_mixed"].evaluate()) == "NOT_EVALUABLE"
    assert code(lambda: universe.get("van_genuchten")) == "UNKNOWN_EQUATION"
    with pytest.raises(UniverseError, match="soiluniverse.richards.solve"):
        universe["richards_mixed"].evaluate()


def test_warnings(universe):
    assert universe.evaluate("topp", eps_b=20).warnings == ["topp is a fit to a limited set of soils"]
    assert "recommended" in universe.evaluate("topp", eps_b=45).warnings[0]
    assert "default" in universe.evaluate("porosity", rho_b=1300.0).warnings[0]


def test_expressions_cannot_run_code():
    for text in ("__import__('os').getcwd()", "(1).__class__", "[x for x in y]", "lambda: 1", "open('f')", "'a'", "x if y else z"):
        with pytest.raises(ExpressionError):
            expression = Expression(text)
            expression.python()


def test_soil_from_head_to_conductivity(universe):
    """The chain h -> Se -> K, with m from n."""
    result = universe.compute("K", h="-100 cm", **LOAM)
    m = 1 - 1 / 1.56
    se = (1 + 3.6 ** 1.56) ** -m
    by_hand = 24.96 * np.sqrt(se) * (1 - (1 - se ** (1 / m)) ** m) ** 2
    assert result.to("cm d-1").value == pytest.approx(by_hand, rel=1e-9)
    assert [s["equation"] for s in result.steps] == ["vg_mualem_constraint", "vg_retention", "vg_mualem"]
    assert "vangenuchten1980" in result.references and "mualem_pores" in result.assumptions


def test_water_content_from_head(universe):
    assert universe.compute("theta", h="-15000 cm", **{k: v for k, v in LOAM.items() if k != "K_s"}).value == pytest.approx(0.088, abs=0.002)


def test_routes_do_not_mix_models(universe):
    known = ["h", "theta_r", "theta_s", "alpha_vg", "n_vg", "K_s", "lambda_bc"]
    for route in universe.routes("K", known):
        models = {universe[e].model for e, _ in route.steps} - {None}
        assert len(models) <= 1
    assert len(universe.routes("K", known, mixed=True)) > len(universe.routes("K", known))


def test_disagreement_is_reported(universe):
    """Texture alone leads to two different saturated conductivities."""
    with pytest.raises(UniverseError, match="cosby_ks") as caught:
        universe.compute("K_s", f_sand=0.4, f_clay=0.2, f_om=0.025, f_silt=0.4)
    assert caught.value.code == "AMBIGUOUS" and "saxton_rawls_ks" in caught.value.message


def test_missing_route_names_the_gap(universe):
    with pytest.raises(UniverseError, match="NO_ROUTE.*K_s") as caught:
        universe.compute("K", h=-1.0, alpha_G=2.0)
    assert "gardner_exponential needs K_s" in caught.value.fix


def test_long_chain_across_domains(universe):
    """Retention, humidity, vapor pressure, and gas diffusion joined from soil parameters alone."""
    soil, g = universe.soil("carsel_parrish_1988", "loam"), 9.80665
    got = universe.compute("K_vh", h=-50.0, T=293.15, phi=soil["theta_s"], **soil)
    assert len(got.steps) == 11
    se = (1 + (soil["alpha_vg"] * 50) ** soil["n_vg"]) ** (1 / soil["n_vg"] - 1)
    air = (soil["theta_s"] - soil["theta_r"]) * (1 - se)
    diffusivity = 2.12e-5 * (293.15 / 273.15) ** 2 * air ** (10 / 3) / soil["theta_s"] ** 2
    per_meter = 0.018015 * g / (8.314 * 293.15)
    want = diffusivity / 1000 * 0.0173 * per_meter * np.exp(-50 * per_meter)
    assert got.value == pytest.approx(want, rel=5e-3)


def test_special_situations_are_never_assumed(universe):
    """Without a temperature, the chain must not find one by assuming that the soil is frozen."""
    for e in (e for e in universe.equations.values() if not e.is_field and not e.conditions):
        for route in universe.routes(e.output, [v for v in e.inputs if v != "T"], max_steps=4):
            assert not any(universe[i].conditions for i, out in route.steps if out != e.output), route
    frozen = universe.compute("h", T="-1 degC")
    assert frozen.conditions and "Ice" in frozen.conditions[0]


def test_rival_models_in_long_chains(universe):
    """A model one step longer than its rival must still be compared, and `using` settles the choice."""
    given = dict(h="-1 m", P_d="24 h", rho_b="1.4 g cm-3", f_sand=0.4, f_clay=0.2, **universe.soil("carsel_parrish_1988", "loam"))
    with pytest.raises(UniverseError) as err:
        universe.compute("d_T", **given)
    assert err.value.code == "AMBIGUOUS"
    assert "campbell_thermal_conductivity" in err.value.message and "lu2014_conductivity" in err.value.message
    depth = universe.compute("d_T", using="lu2014_conductivity", **given)
    assert "lu2014_conductivity" in [s["equation"] for s in depth.steps] and 0.08 < depth.value < 0.2


def test_frozen_conductivity_is_not_a_rival(universe):
    assert not any("frozen" in str(r) for r in universe.routes("lambda_T", ["S", "lambda_sat", "rho_b"]))


def test_unused_states_are_reported(universe):
    soil = universe.soil("carsel_parrish_1988", "loam")
    assert "T was given, but no equation in this chain uses it" in universe.compute("K", h=-1.0, T=293.15, **soil).warnings
    assert not any("was given, but" in w for w in universe.compute("K", h=-1.0, **soil).warnings)


def test_held_back_equation_is_named(universe):
    with pytest.raises(UniverseError) as err:
        universe.compute("theta", T="-2 degC", **universe.soil("carsel_parrish_1988", "silt loam"))
    assert "freezing_head gives h" in err.value.fix


def test_saline_frozen_soil(universe):
    """Salt concentrates as water freezes; compared with a fixed-point solution written out by hand."""
    from scipy.optimize import brentq
    soil, total, T = universe.soil("carsel_parrish_1988", "silt loam"), 0.33, 271.15

    def excess(theta):
        c = universe.evaluate("freezing_solute_concentration", c_s0=50.0, theta_tot=total, theta=theta).value
        psi = universe.evaluate("osmotic_potential", nu_i=1.86, c_s=c, T=T).value
        h = universe.evaluate("freezing_head", T=T, psi_o=psi, rho_w=1000.0).value
        return universe.compute("theta", h=h, **soil).value - theta

    liquid = brentq(excess, 0.09, 0.2)
    n, x = soil["n_vg"], 0.1
    for _ in range(200):
        h = 333700 / 9.80665 * np.log(T / 273.15) + 1.86 * 50 * total / x * 8.314462618 * T / 9806.65
        x = soil["theta_r"] + (soil["theta_s"] - soil["theta_r"]) * (1 + (-soil["alpha_vg"] * h) ** n) ** (1 / n - 1)
    assert liquid == pytest.approx(x, rel=1e-8)
    assert 0.097 < liquid < 0.105


def test_haverkamp_has_one_solution(universe):
    """Large times used to overflow and show a second, false solution."""
    given = {"S_p": 9.515e-5, "K_s": 6.596e-7, "beta_i": 0.6}
    for hours in (6, 600, 2000):
        depth = universe.evaluate("haverkamp_infiltration", "I_c", t=hours * 3600.0, **given).value
        assert universe.evaluate("haverkamp_infiltration", I_c=depth, **given).value == pytest.approx(hours * 3600.0, rel=1e-6)


def test_search(universe):
    assert universe.search("freezing point depression")[0].id == "freezing_head"
    assert universe.search("ice impedance")[0].id == "frozen_conductivity"
    assert "void_ratio" not in [e.id for e in universe.search("ice")]


def test_gap_is_the_real_one(universe):
    """Inputs that can be computed are not reported as missing."""
    with pytest.raises(UniverseError) as err:
        universe.compute("K_vh", h=-50.0, theta=0.1, phi=0.4)
    assert err.value.code == "NO_ROUTE"
    assert " T" in err.value.fix or "rho_vs" in err.value.fix
    assert "psi_p" not in err.value.fix


def test_field_equations_are_never_in_a_route(universe):
    for want in ("q", "theta", "K"):
        for route in universe.routes(want, ["h", "K_s", "alpha_G", "theta_s", "theta_r", "z", "t"]):
            assert not any(universe[e].is_field for e, _ in route.steps)


def test_connections(universe):
    links = universe.connections("richards_mixed")
    assert links["derived_from"] == ["continuity", "buckingham_darcy"]
    assert "richards_theta" in links["leads_to"]
    assert "bc_retention" in universe.connections("vg_retention")["alternatives"]
    assert "bulk_density_mixture" in universe.connections("particle_density_mixture")["same_form"]


def test_search_by_name_and_domain(universe):
    assert universe.search("genuchten retention")[0].id == "vg_retention"
    assert all("gas" in e.domains for e in universe.search(domain="gas"))


def test_gradients_with_torch(universe):
    """The same record as a differentiable function, for physics-informed learning."""
    torch = pytest.importorskip("torch")
    retention = universe["vg_retention"].function(backend="torch")
    h = torch.tensor([-1.0, -0.2, 0.5], dtype=torch.float64, requires_grad=True)
    retention(h=h, alpha_vg=3.6, n_vg=1.56, m_vg=1 - 1 / 1.56).sum().backward()
    expected = [universe.evaluate("vg_capacity", h=x, alpha_vg=3.6, n_vg=1.56, m_vg=1 - 1 / 1.56,
                                  theta_r=0.0, theta_s=1.0).value for x in h.tolist()]
    assert np.allclose(h.grad[:2].numpy(), expected[:2], rtol=1e-10)


def test_gradients_survive_saturation_and_match_numpy(universe):
    """One saturated node must not spoil the gradients of a batch, and every record must run in PyTorch."""
    torch = pytest.importorskip("torch")
    n = torch.tensor(1.56, dtype=torch.float64, requires_grad=True)
    h = torch.tensor([-1.0, 0.0, 0.1], dtype=torch.float64)
    m = 1 - 1 / n
    se = universe["vg_retention"].function(backend="torch")(h=h, alpha_vg=3.6, n_vg=n, m_vg=m)
    k = universe["vg_mualem"].function(backend="torch")(K_s=1.0, Se=se, m_vg=m, l_p=0.5)
    slope, = torch.autograd.grad(k.sum(), n)

    def total(x):
        se = universe["vg_retention"].function()(h=-1.0, alpha_vg=3.6, n_vg=x, m_vg=1 - 1 / x)
        return universe["vg_mualem"].function()(K_s=1.0, Se=se, m_vg=1 - 1 / x, l_p=0.5)
    assert slope.item() == pytest.approx((total(1.56 + 1e-6) - total(1.56 - 1e-6)) / 2e-6, rel=1e-5)

    for eq in universe.equations.values():
        if eq.is_field or not eq.tests or any(f in eq.record["expr"] + str(eq.where) for f in ("E1(", "K0(", "K1(")):
            continue
        given = {k: universe.quantity(k, v) for k, v in eq.tests[-1]["given"].items()}
        want = eq.tests[-1].get("want", eq.output)
        for v in eq.variables:
            var = universe.variables[v]
            if v not in given and v != want and var.value is None:
                given[v] = var.default
        expected = eq.function(want)(**{k: np.float64(v) for k, v in given.items()})
        got = eq.function(want, backend="torch")(**{k: torch.tensor(v, dtype=torch.float64) for k, v in given.items()})
        assert float(got) == pytest.approx(float(expected), rel=1e-9, nan_ok=True), eq.id


def test_functions_take_and_give_si(universe):
    for name, given in {"saturation_vapor_pressure": {"T": 293.15}, "cosby_ks": {"f_sand": 0.4, "f_clay": 0.2},
                        "lu2014_conductivity": {"theta": 0.2, "phi": 0.5, "rho_b": 1300.0, "f_sand": 0.4, "f_clay": 0.2}}.items():
        given = {k: v for k, v in given.items() if k in universe[name].inputs}
        assert universe[name].function()(**given) == pytest.approx(universe.evaluate(name, **given).value, rel=1e-12)
    assert "Fixed units: e_s Pa, T degC" in (ROOT / "llms.txt").read_text(encoding="utf-8")


def test_names_cannot_carry_code(universe):
    from soiluniverse.core import Equation
    record = universe["void_ratio"].record
    for bad in ({"id": "x():\n pass\nprint(1)\ndef f"}, {"where": {"a = print(1); b": "1"}}, {"id": "lambda"}):
        with pytest.raises(ExpressionError):
            Equation({**record, **bad}, universe)


def test_small_targets_are_checked(universe):
    with pytest.raises(UniverseError) as err:
        universe.evaluate("gardner_exponential", "h", K=1.5e-12, K_s=1e-12, alpha_G=2.0)
    assert err.value.code in ("NO_SOLUTION", "OUT_OF_DOMAIN")


def test_temperatures(universe):
    with pytest.raises(UniverseError):
        universe.evaluate("q10_factor", T="25 degC", T_rr=20, Q_10=2.0)
    rise = universe.evaluate("heat_pulse_rise", **universe["heat_pulse_rise"].tests[0]["given"])
    with pytest.raises(UniverseError):
        rise.to("degC")


def test_unused_air_entry_is_not_silent(universe):
    soil = universe.soil("carsel_parrish_1988", "loam")
    with pytest.raises(UniverseError) as err:
        universe.compute("K", h="-1 m", h_s="2 cm", **soil)
    assert err.value.code == "AMBIGUOUS" and "vg_air_entry_mualem" in str(err.value)
    plain = universe.compute("K", h="-1 m", h_s="2 cm", using="vg_mualem", **soil)
    assert any("h_s" in w for w in plain.warnings)
    assert universe.compute("K", h="-1 m", h_s="2 cm", using="vg_air_entry_mualem", **soil).value > 1.5 * plain.value


def test_uniform_gas_at_different_temperatures_does_not_flow(universe):
    c = [universe.evaluate("gas_concentration", p_j=0.2095 * 101325, T=t).value for t in (303.15, 293.15)]
    assert abs(universe.evaluate("flux_gradient", D_g=2e-6, c_g1=c[0], c_g2=c[1], dz_T=0.1).value) > 5e-6
    assert universe.evaluate("flux_gradient_fraction", D_g=2e-6, x_g1=0.2095, x_g2=0.2095, dz_T=0.1, T_m=298.15).value == 0


def test_class_averages_against_measured_retention(universe):
    """Curves averaged over a texture class come near the mean measured water contents of that class in other soils."""
    for network, count, limit in (("oklahoma_mesonet", 10, 0.04), ("kansas_mesonet", 8, 0.08)):    # the soils of Kansas were measured wetter in every class
        errors = []
        for soil in universe.soils[network]["soils"]:
            curve = {k: v for k, v in universe.soil("rosetta_2001", soil).items() if k != "K_s"}
            measured = universe.soil(network, soil)
            assert measured["theta_1500"] < measured["theta_33"]
            errors += [universe.compute("theta", h=h, **curve).value - measured[k] for k, h in (("theta_33", -3.37), ("theta_1500", -153.0))]
        assert len(errors) == 2 * count and np.sqrt(np.mean(np.square(errors))) < limit


def test_water_held_at_wilting_point_rises_with_clay(universe):
    """Caught two rows that were exchanged in a published table."""
    from scipy.stats import spearmanr
    for network in ("oklahoma_mesonet", "kansas_mesonet"):
        soils = [universe.soil(network, s) for s in universe.soils[network]["soils"]]
        assert spearmanr([s["f_clay"] for s in soils], [s["theta_1500"] for s in soils]).statistic > 0.93


def test_from_weather_and_soil_to_the_water_balance(universe):
    """The terms of the soil water balance follow from weather and soil properties, and the infiltration closes it."""
    soil = universe.soil("carsel_parrish_1988", "loam")
    runoff = universe.compute("R_o", P_r="60 mm", CN=75)
    crop = universe.compute("ET", ET_0="5 mm d-1", K_c=1.1, t="3 d")
    drainage = universe.evaluate("drainage_from_rate", q_d=universe.evaluate("unit_gradient_drainage", K=universe.compute("K", h="-1 m", **soil).value).value, t="3 d")
    change = universe.compute("dW", P_r="60 mm", I_r=0.0, ET=crop.value, R_o=runoff.value, D_r=drainage.value)
    infiltrated = universe.evaluate("infiltration_from_rain", P_r="60 mm", I_r=0.0, R_o=runoff.value)
    assert 0 < runoff.value < 0.06 and crop.to("mm").value == pytest.approx(16.5)
    assert change.value == pytest.approx(infiltrated.value - crop.value - drainage.value, rel=1e-12)


def test_the_file_for_ai_models_is_enough_without_python(universe):
    """A chat that has only llms.txt finds every equation with its conditions, every table value, and the mark that shows that the file is whole."""
    text = (ROOT / "llms.txt").read_text(encoding="utf-8")
    assert text.endswith("\nEnd of file\n") and len(text.encode()) < 170_000
    for equation in universe.equations.values():
        assert f"- {equation.id}: " in text and equation.record["expr"] in text
    for key in universe.references:
        assert f"- {key}: " in text
    for table in universe.soils.values():
        for soil, row in [*table["soils"].items(), *table.get("sd", {}).items()]:
            assert f"{soil}: {', '.join('-' if x is None else str(x) for x in row)}" in text


def test_texture_classes_cover_the_triangle_once(universe):
    """Every whole percentage of sand and clay belongs to exactly one class."""
    for sand in range(101):
        for clay in range(101 - sand):
            known = {"sand": sand, "clay": clay, "silt": 100 - sand - clay}
            found = [name for name, ways in universe.texture_classes.items() if any(all(eval(x, {}, known) for x in way) for way in ways)]
            assert len(found) == 1, (sand, clay, found)
    assert [universe.texture_class(*x) for x in ((0.92, 0.05), (0.40, 0.20), ("20 %", "15 %"), (0.10, 0.35), (0.20, 0.60))] == [
        "sand", "loam", "silt loam", "silty clay loam", "clay"]
    assert set(universe.texture_classes) == set(universe.soils["rosetta_2001"]["soils"])


def test_fao56_from_a_weather_station(universe):
    """FAO-56, example 18 (Brussels, 6 July), from what a station measures to the printed 3.88 mm per day."""
    station = {"T_max": "21.5 degC", "T_min": "12.3 degC"}
    sun = universe.compute("R_so", J_d=187, phi_L="50.8 deg", z_el="100 m").value
    e_a = universe.evaluate("vapor_pressure_from_humidity", RH_max="84 %", RH_min="63 %", **station).value
    radiation = universe.compute("R_n", R_s="22.07 MJ m-2 d-1", R_so=sun, e_a=e_a, a_sf=0.23, using="net_radiation_fao56", **station)
    assert radiation.to("MJ m-2 d-1").value == pytest.approx(13.28, abs=0.03)
    air = universe.evaluate("air_pressure_elevation", z_el="100 m").value
    wind = universe.evaluate("wind_speed_2m", u_a="10 km h-1", z_u="10 m").value
    e_s = universe.evaluate("mean_saturation_vapor_pressure", **station).value
    result = universe.evaluate("fao56_reference_et", T="16.9 degC", R_n=radiation.value, G_0=0.0, u_2=wind, e_s=e_s, e_a=e_a,
                               s_e=universe.compute("s_e", T="16.9 degC").value, gamma_p=universe.compute("gamma_p", T="16.9 degC", P_a=air).value)
    assert result.to("mm d-1").value == pytest.approx(3.88, abs=0.02)


def test_generated_functions_show_defaults_and_a_docstring(universe):
    """Optional inputs have their default in the signature, and the docstring names the inputs, their units, and the note."""
    runoff = universe["curve_number_runoff"]
    assert "def curve_number_runoff(CN, P_r, f_ia=0.2):" in runoff.python()
    text = " ".join(runoff.function().__doc__.split())
    assert "f_ia = 0.05" in text and "P_r: Precipitation [m]" in text
    assert runoff.function()(CN=75, P_r=0.06) == pytest.approx(runoff.evaluate(CN=75, P_r=0.06).value, rel=1e-12)
    assert universe["vg_mualem"].function()(K_s=1.0, Se=0.5, m_vg=0.5) == pytest.approx(universe.evaluate("vg_mualem", K_s=1.0, Se=0.5, m_vg=0.5).value, rel=1e-12)
    for equation in universe.equations.values():
        if not equation.is_field:
            for want in (None, *equation.inverse):
                assert equation.function(want).__doc__.startswith(equation.name)
    import inspect
    fixed_units = universe["groenevelt_grant_retention"]                            # written in cm, but function() takes SI
    assert "oven dryness [cm]" in fixed_units.python() and "oven dryness [m]" in fixed_units.function().__doc__
    assert inspect.signature(fixed_units.function()).parameters["h_ov"].default == pytest.approx(79432.82, rel=1e-6)


def test_sum_over_classes(universe):
    """Lists hold one value per class; the symbolic form has the same sum; two samples can be given as rows."""
    import sympy
    sieves = universe["aggregate_geometric_mean_diameter"]
    mass, size = [20.0, 50.0, 30.0], [4.0, 1.0, 0.25]
    assert sieves.evaluate(w_ag=[50.0, 20.0, 30.0], d_ag=(size, "mm")).to("mm").value > 1.2          # the masses matter
    want = 4**0.2 * 0.25**0.3
    assert sieves.evaluate(w_ag=mass, d_ag=(size, "mm")).to("mm").value == pytest.approx(want, rel=1e-12)
    assert np.allclose(sieves.evaluate(w_ag=[mass, mass], d_ag=(size, "mm")).to("mm").value, [want, want])
    total = sieves.sympy().rhs.subs(sympy.Symbol("n_classes", integer=True, positive=True), 3).doit()
    values = {sympy.Indexed(k, i + 1): v[i] for k, v in (("w_ag", mass), ("d_ag", size)) for i in range(3)}
    assert float(total.subs(values)) == pytest.approx(want, rel=1e-12)


def test_soil_moisture_limits_evapotranspiration(universe):
    """FAO-56, example 37: ten days without rain. The default of no stress is used only if nothing is said about the soil."""
    soil = {"theta_fc": 0.32, "theta_1500": 0.12, "p_d": 0.4}
    crop = {"K_c": 1.2, "ET_0": "5 mm d-1", "t": "1 d"}
    depletion, published = 55.0, [6.0, 6.0, 5.8, 5.4, 5.1, 4.8, 4.5, 4.2, 3.9, 3.7]
    for want in published:
        result = universe.compute("ET", theta=0.32 - depletion / 800, **soil, **crop)
        assert [s["equation"] for s in result.steps] == ["fraction_available_water", "water_stress_coefficient", "crop_evapotranspiration"]
        assert result.to("mm").value == pytest.approx(want, abs=0.06)
        depletion += result.to("mm").value
    assert depletion == pytest.approx(104.5, abs=0.2)
    assert universe.compute("ET", **crop).to("mm").value == pytest.approx(6.0)


def test_pressure_follows_elevation(universe):
    high = universe.compute("gamma_p", z_el="1800 m", L_v="2.45e6 J kg-1")
    assert "air_pressure_elevation" in [s["equation"] for s in high.steps]


def test_brooks_corey_table(universe):
    loam = universe.soil("rawls_1982", "loam")
    assert universe.evaluate("bc_retention", h="-330 cm", **loam).value == pytest.approx((11.2 / 330) ** 0.220, rel=1e-9)


def test_heat_dissipation_sensor_leads_to_water_content(universe):
    """From the temperature rise of the sensor to the water content of the soil, with the recommended calibration unless the other is named."""
    soil = {k: v for k, v in universe.soil("oklahoma_mesonet_vg", "silt loam").items() if k != "K_s"}
    result = universe.compute("theta", dT_ref="2.5 K", model="van_genuchten", **soil)
    assert "heat_dissipation_matric" in [s["equation"] for s in result.steps]
    h = -2083 / (1 + np.exp(-3.35 * (2.5 - 3.17))) / 9.80665
    n = soil["n_vg"]
    by_hand = soil["theta_r"] + (soil["theta_s"] - soil["theta_r"]) * (1 + (soil["alpha_vg"] * -h) ** n) ** (1 / n - 1)
    assert result.value == pytest.approx(by_hand, rel=1e-6)
