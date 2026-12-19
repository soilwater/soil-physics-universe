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
    assert universe.evaluate("topp", eps_b=20).warnings == ["topp is an empirical estimate; check it against local measurements"]
    assert universe.evaluate("saxton_rawls_33", f_sand=0.4, f_clay=0.2, f_om=0.025).warnings == ["saxton_rawls_33 is a fit to a limited set of soils"]
    assert universe.evaluate("tensiometer", **universe["tensiometer"].tests[0]["given"]).warnings == []          # theory: nothing was fitted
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
    assert text.endswith("\nEnd of file\n") and len(text.encode()) < 500_000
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


def test_capillary_bundles(universe):
    """From a retention curve to pore classes and to conductivity, the way of the Soil Physics Toolbox, and the relations between the three models."""
    soil = {k: v for k, v in universe.soil("rosetta_2001", "loamy sand").items() if k != "K_s"}
    m, n_classes = 1 - 1 / soil["n_vg"], 200
    water = {"rho_w": 998.2, "mu_w": 1.002e-3}

    def classes(theta_top):
        """Radii (m) at the middle of equal classes of water content between theta_r and theta_top."""
        width = (soil["theta_s"] - soil["theta_r"]) / n_classes
        middle = np.arange(theta_top - width / 2, soil["theta_r"], -width)
        se = (middle - soil["theta_r"]) / (soil["theta_s"] - soil["theta_r"])
        h = universe.evaluate("vg_retention", "h", Se=se, alpha_vg=soil["alpha_vg"], n_vg=soil["n_vg"], m_vg=m).value
        return universe.evaluate("capillary_rise", "r_p", h_c=-h, sigma_w=0.0728, rho_w=998.2).value, np.full(middle.size, width)

    r, width = classes(soil["theta_s"])
    theta = soil["theta_s"]
    marshall = universe.evaluate("marshall_conductivity", theta=theta, r_cl=r, **water).value
    assert universe.evaluate("marshall_conductivity", theta=theta, r_cl=r[::-1], **water).value == pytest.approx(marshall, rel=1e-12)     # the order does not matter
    smaller_of_two = np.minimum.outer(r, r) ** 2                                       # the derivation: every class meets every class
    assert marshall == pytest.approx(998.2 * 9.80665 / (8 * 1.002e-3) * theta**2 * smaller_of_two.mean(), rel=1e-9)
    quirk = universe.evaluate("millington_quirk_conductivity", theta=theta, n_cl=r.size, r_cl=r, **water).value
    assert quirk == pytest.approx(marshall * theta ** (-2 / 3), rel=1e-12)
    bundle = universe.evaluate("capillary_bundle_conductivity", r_cl=r, dtheta_cl=width, **water).value
    by_suction = 0.0728**2 * width[0] / (2 * 1.002e-3 * 998.2 * 9.80665) * np.sum(1 / (2 * 0.0728 / (998.2 * 9.80665 * r)) ** 2)          # the toolbox sums 1/h**2
    assert bundle == pytest.approx(by_suction, rel=1e-9) and bundle > quirk > marshall
    drier, _ = classes(0.2)
    assert universe.evaluate("marshall_conductivity", theta=0.2, r_cl=drier, **water).value < marshall / 10

    import sympy
    i = sympy.Symbol("n_classes", integer=True, positive=True)
    symbolic = universe["marshall_conductivity"].sympy().rhs.subs({sympy.Symbol("theta", real=True): 0.4, sympy.Symbol("rho_w", real=True): 1000.0, sympy.Symbol("mu_w", real=True): 1e-3,
                                                                  sympy.Symbol("g", real=True): 9.80665}).subs(i, 2).doit().subs({sympy.Indexed("r_cl", 1): 3e-5, sympy.Indexed("r_cl", 2): 1e-5})
    assert float(symbolic) == pytest.approx(universe.evaluate("marshall_conductivity", theta=0.4, rho_w=1000.0, mu_w=1e-3, r_cl=[3e-5, 1e-5]).value, rel=1e-12)


def toolbox_devries(theta, T, ice, rho_b, P, dg, lambda_s, q0, gs, air_follows_ice=False):
    """devries.m of the Soil Physics Toolbox (T.E. Ochsner, 2006), line by line, with the boiling point of water corrected from 375.15 to 373.15 K.

    With air_follows_ice the shape factor of the air follows water plus ice, as in the record; the toolbox has liquid water alone."""
    vs = rho_b / 2650
    porosity, vg = 1 - vs, 1 - vs - theta - ice
    c = T - 273.15
    water, air, frozen = 0.554 + 2.24e-3 * c - 9.87e-6 * c**2, 0.024 + 7.73e-5 * c - 2.6e-8 * c**2, 2.16 - 1.01e-2 * c + 5.28e-5 * c**2
    latent, q, xw0 = 45144 - 48 * c, q0 * (T / 303) ** 2, 0.267 * dg**-0.2
    fw = 1 / (1 + (theta / xw0) ** -q)
    density, diffusivity = 44.65 * (P / 101325) * (273.15 / T), 2.12e-5 * (101325 / P) * (T / 273.15) ** 1.75
    t = 1 - 373.15 / T
    e = 101325 * np.exp(13.3016 * t - 2.042 * t**2 + 0.26 * t**3 + 2.69 * t**4)
    slope = 373.15 * e * (13.3016 - 4.082 * t + 0.78 * t**2 + 10.76 * t**3) / T**2
    gas = air + latent * fw * density * diffusivity * slope / (P - e)
    medium = water if theta > 0.2 * porosity else frozen if ice > vg else gas
    k = lambda value, g: 2 / 3 / (1 + (value / medium - 1) * g) + 1 / 3 / (1 + (value / medium - 1) * (1 - 2 * g))
    gi = 1 / 3 if theta > xw0 else theta / xw0 / 3
    gg = min((theta + ice) / xw0, 1) / 3 if air_follows_ice else gi
    parts = [(k(water, gs) * theta, water), (k(frozen, gi) * ice, frozen), (k(lambda_s, gs) * vs, lambda_s), (k(gas, gg) * vg, gas)]
    return sum(w * v for w, v in parts) / sum(w for w, _ in parts), gas, frozen


def test_devries_family_agrees_with_the_toolbox(universe):
    for theta, T, ice in ((0.3, 293.15, 0), (0.12, 293.15, 0), (0.05, 293.15, 0), (0.25, 323.15, 0), (0.06, 270.15, 0.1), (0.06, 268.15, 0.3)):
        expected, gas, frozen = toolbox_devries(theta, T, ice, 1400.0, 95000.0, 60.0, 4.0, 4.0, 0.125, air_follows_ice=True)
        if ice == 0:                                                                   # the record leaves the toolbox in frozen soil only
            assert expected == toolbox_devries(theta, T, ice, 1400.0, 95000.0, 60.0, 4.0, 4.0, 0.125)[0]
        x = universe.evaluate("recirculation_water_content", d_g="60 um").value
        f = universe.evaluate("liquid_recirculation", theta=theta, x_w0=x, q_0r=4, T=T).value
        e = universe.evaluate("saturation_vapor_pressure", T=T).value
        air = universe.evaluate("moist_air_thermal_conductivity", lambda_ai=universe.evaluate("air_thermal_conductivity", T=T).value, f_wr=f, L_v=universe.evaluate("latent_heat_vaporization", T=T).value,
                                h_r=1, P_a=95000.0, D_va=2.12e-5 * 101325 / 95000 * (T / 273.15) ** 1.75, s_e=universe.evaluate("vapor_pressure_slope", T=T, e_s=e).value, T=T, e_s=e).value
        assert air == pytest.approx(gas, rel=0.02)                                     # our equations for vapor pressure and latent heat are others
        got = universe.evaluate("devries_four_phase_conductivity", theta=theta, theta_ice=ice, phi=1 - 1400 / 2650, lambda_wa=universe["water_thermal_conductivity"].function()(T=T),
                                lambda_ic=frozen, lambda_so=4.0, lambda_ga=gas, g_so=0.125, x_w0=x).value
        assert got == pytest.approx(expected, rel=1e-9)


def test_devries_frozen_soil_with_a_trace_of_liquid_water(universe):
    """Ice is continuous. With air pores shaped by liquid water alone, as in the toolbox, this soil conducts 29 to 72% as well as with the equation of Johansen."""
    phi, soil = 1 - 1400 / 2650, dict(theta=0.001, lambda_wa=0.56, lambda_ic=2.2, lambda_so=4.0)
    values = []
    for ice in (0.3, 0.35, 0.4, 0.45):
        values.append(universe.evaluate("devries_four_phase_conductivity", theta_ice=ice, phi=phi, lambda_ga=0.024, g_so=0.125, x_w0=0.12, **soil).value)
        full = universe.evaluate("frozen_saturated_conductivity", phi=phi, **soil).value
        johansen = universe.evaluate("johansen_frozen_conductivity", lambda_satf=full, rho_b=1400.0, theta=0.001, theta_ice=ice, phi=phi).value
        assert values[-1] == pytest.approx(johansen, rel=0.25)
        assert toolbox_devries(0.001, 268.15, ice, 1400.0, 95000.0, 60.0, 4.0, 4.0, 0.125)[0] < 0.75 * johansen
    assert values == sorted(values)


def test_devries_versions_meet(universe):
    """With water as the continuous phase the three versions are one model."""
    soil = dict(theta=0.25, phi=0.45, lambda_wa=0.594, lambda_so=4.0, g_so=0.125)
    water = universe.evaluate("devries_conductivity", lambda_ai=0.06, g_ai=0.125, **soil).value
    assert universe.evaluate("campbell1994_conductivity", lambda_ga=0.06, f_wr=1.0, **soil).value == pytest.approx(water, rel=1e-12)
    four = universe.evaluate("devries_four_phase_conductivity", lambda_ga=0.06, x_w0=0.1, theta_ice=0.0, **soil).value
    assert four == pytest.approx(universe.evaluate("devries_conductivity", lambda_ai=0.06, g_ai=1 / 3, **soil).value, rel=1e-12)


def test_dual_crop_coefficient_fao56_example_35(universe):
    """Ten days of a sandy loam after irrigation, with rain on day 6. FAO-56 prints two digits; its 2.8 mm on day 3 is a misprint (0.62 times 3.9 is 2.4)."""
    f = {k: universe[k].function() for k in ("exposed_wetted_fraction", "evaporation_reduction", "soil_evaporation_coefficient", "evaporation_depletion", "dual_crop_evapotranspiration")}
    mm, day = 1e-3, 86400.0
    tew = universe.evaluate("total_evaporable_water", theta_fc=0.23, theta_1500=0.10, Z_e="0.1 m").value
    kc_max = universe.evaluate("maximum_crop_coefficient", u_2=1.6, RH_min="35 %", h_cr=0.3, K_cb=0.3).value
    et0 = [4.5, 5.0, 3.9, 4.2, 4.8, 2.7, 5.8, 5.1, 4.7, 5.2]
    kcb = [0.30, 0.31, 0.32, 0.33, 0.34, 0.36, 0.37, 0.38, 0.39, 0.40]
    exposed = [0.92, 0.91, 0.91, 0.90, 0.89, 0.89, 0.88, 0.87, 0.87, 0.86]
    printed_ke = [0.91, 0.90, 0.62, 0.35, 0.18, 0.64, 0.45, 0.17, 0.08, 0.04]
    printed_de = [5, 11, 14, 16, 17, 13, 16, 17, 18, 18]
    printed_et = [5.5, 6.1, 4.0, 2.9, 2.5, 2.7, 4.7, 2.8, 2.2, 2.3]
    depletion = tew
    for i in range(10):
        rain, irrigation, wet = 6 * mm * (i == 5), 40 * mm * (i == 0), 0.8 if i < 5 else 1.0
        few = f["exposed_wetted_fraction"](f_cv=1 - exposed[i], f_wt=wet)
        kr = f["evaporation_reduction"](TEW=tew, REW=8 * mm, D_ev=max(0.0, depletion - rain - irrigation / wet))
        ke = f["soil_evaporation_coefficient"](K_re=kr, K_cmax=kc_max, K_cb=kcb[i], f_ew=few)
        depletion = f["evaporation_depletion"](TEW=tew, D_ev0=depletion, P_r=rain, R_o=0.0, I_r=irrigation, f_wt=wet, K_ev=ke, ET_0=et0[i] * mm / day, t=day, f_ew=few)
        et = f["dual_crop_evapotranspiration"](K_st=1.0, K_cb=kcb[i], K_ev=ke, ET_0=et0[i] * mm / day, t=day) / mm
        assert ke == pytest.approx(printed_ke[i], abs=0.05) and depletion / mm == pytest.approx(printed_de[i], abs=0.75) and et == pytest.approx(printed_et[i], abs=0.3)


def test_initial_crop_coefficient_is_the_mean_of_two_stage_drying(universe):
    """The formula of Annex 7 of FAO-56 against small steps of evaporation_reduction."""
    tew, rew, wet, et0, days = 20.0, 9.0, 1.15, 5.0, 7.0
    kr, depletion, step = universe["evaporation_reduction"].function(), 0.0, 1e-3
    for _ in range(round(days / step)):
        half = depletion + step / 2 * wet * et0 * kr(TEW=tew, REW=rew, D_ev=depletion)
        depletion += step * wet * et0 * kr(TEW=tew, REW=rew, D_ev=half)
    formula = universe.evaluate("initial_crop_coefficient", TEW=f"{tew} mm", REW=f"{rew} mm", t_wet=f"{days} d", ET_0=f"{et0} mm d-1").value
    assert formula == pytest.approx(depletion / (days * et0), rel=1e-5)


def test_shao_horton_is_consistent(universe):
    """The assumed profile holds the infiltrated water, and Darcy's law at the inlet gives the observed rate."""
    s, d, ks, ts, ti, tr = 0.1, 0.5, 1.0, 0.45, 0.10, 0.05                              # cm and hours
    n = universe.evaluate("shao_horton_n", S_p=f"{s} cm h-0.5", d_wf=f"{d} cm h-0.5", theta_s=ts, theta_i=ti).value
    alpha = universe.evaluate("shao_horton_alpha", S_p=f"{s} cm h-0.5", d_wf=f"{d} cm h-0.5", theta_s=ts, theta_i=ti, theta_r=tr, K_s=f"{ks} cm h-1", n_vg=n, m_vg=1 - 1 / n).to("cm-1").value
    x = (np.arange(100000) + 0.5) / 100000                                              # distance relative to the front
    assert d * np.mean((ts - ti) * (1 - x**n)) == pytest.approx(s, rel=1e-6)
    suction_at_front = ((ts - ti) / ((1 - 1 / n) * (ts - tr))) ** (1 / n) / alpha         # where 1 - m*(alpha*h)**n reaches theta_i
    assert ks * suction_at_front / d == pytest.approx(s / 2, rel=1e-9)


def test_falling_head_with_evaporation(universe):
    """Against small steps of the falling level: dh/dt = -K*h/L + E."""
    k, length, evaporation, h, step = 0.3, 5.0, 0.0864, 3.0, 1e-4                        # cm and days
    for _ in range(10000):
        middle = h + step / 2 * (-k * h / length + evaporation)
        h += step * (-k * middle / length + evaporation)
    got = universe.evaluate("falling_head", A_t="50 cm2", A_c="50 cm2", L_c="5 cm", t="1 d", H_a="3 cm", H_e=f"{h!r} cm", E_x="0.0864 cm d-1").to("cm d-1").value
    assert got == pytest.approx(k, rel=1e-3)


def test_depletion_drives_the_stress_coefficient(universe):
    result = universe.compute("K_st", D_rz="67 mm", W_p="160 mm", p_d=0.4)
    assert result.value == pytest.approx(0.97, abs=0.005)


def test_green_ampt_storm(universe):
    """The storm of Tarboton (2003) on a sandy loam, as solved in PyNotes in Agriscience: ponding begins within the fourth interval and 0.8 cm run off."""
    soil = universe.soil("rawls_1983", "sandy loam")
    known = {"K_s": soil["K_s"], "h_f": soil["h_f"], "theta_s": soil["theta_s"], "theta_i": 0.259, "h_0": 0.0}
    step, cm, total, runoff = 900.0, 0.01, 0.0, []
    for rain in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.4, 0.6, 0.6):
        rate = rain * cm / step
        ponding = universe.evaluate("ponding_infiltration", r_r=rate, **{k: v for k, v in known.items() if k != "h_0"}).value if rate > known["K_s"] else np.inf
        start = max(total, ponding)                                          # ponded from the beginning, or later, or never
        if total + rain * cm <= start:
            after = total + rain * cm
        else:
            after = universe.evaluate("green_ampt_time", "I_c", t=step - (start - total) / rate, I_p0=start, **known).value
        runoff.append((total + rain * cm - after) / cm)
        total = after
    assert np.allclose(runoff, [0, 0, 0, 0.00008, 0.14641, 0.30342, 0, 0.15964, 0.17822], atol=2e-5)
    assert total / cm == pytest.approx(4.11224, abs=2e-5)


def test_conductivity_raises_the_reading_of_a_sensor(universe):
    """The excess of sqrt(eps_b) grows with conductivity to the power 2 at low loss, 1 near a loss tangent of 4.1, and 1/2 only in the limit of very high loss."""
    read = universe["apparent_permittivity_lossy"].function()

    def exponent(tangent):
        excess = [np.sqrt(read(eps_r=20, eps_l=20 * t, EC_b=0.0, f_em=1e8)) - np.sqrt(20) for t in (tangent / 1.001, tangent * 1.001)]
        return np.log(excess[1] / excess[0]) / (2 * np.log(1.001))
    assert exponent(0.1) == pytest.approx(2, abs=0.01)
    assert exponent(4.116) == pytest.approx(1, abs=0.001)
    assert 0.5 < exponent(1e4) < 0.51
    reading = universe.evaluate("apparent_permittivity_lossy", eps_r=20, eps_l=2, EC_b="1.5 dS m-1", f_em="70 MHz").value
    assert universe.evaluate("apparent_permittivity_lossy", "eps_r", eps_b=reading, eps_l=2, EC_b="1.5 dS m-1", f_em="70 MHz").value == pytest.approx(20)


def test_sensing_volumes(universe):
    """The volumes printed in both papers follow from their axes, within the rounding of the axes."""
    for name in universe.soils["sensor_sensing_volume"]["soils"]:
        p = universe.soil("sensor_sensing_volume", name)
        assert universe.evaluate("sensing_volume", a_maj=p["a_maj"], a_mnr=p["a_mnr"], h_sv=p["h_sv"]).value == pytest.approx(p["V_sv"], rel=0.02)


def test_respiration_falls_on_both_sides_of_its_optimum(universe):
    """Continuous at the optimum, zero in dry and in saturated soil, and the rate multiplies through to a production rate."""
    S = np.linspace(0, 1, 201)
    for p in ({}, {"S_op": 0.81, "K_th": 0.001, "a_co": 0.61, "n_do": 3, "b_ox": 0.73}):
        f = universe.evaluate("yan_moisture_factor", S=S, phi=0.5, **{"a_co": 0.5, **p}).value
        peak = p.get("S_op", 0.65)
        assert f[0] == 0 and f[-1] == 0 and f.max() == pytest.approx(1) and S[f.argmax()] == pytest.approx(peak)
        assert np.all(np.diff(f[S <= peak]) > 0) and np.all(np.diff(f[S >= peak]) < 0)


def test_chamber_flux_as_published(universe):
    """Equation 4 of Widanagamage et al. (2025), which uses the molar volume of an ideal gas at 0 degrees Celsius."""
    ours = universe.evaluate("chamber_flux_fraction", H_c=0.2, xdot_c=0.4e-6, P_a="98 kPa", T="22 degC").value
    assert ours * 1e6 == pytest.approx(0.4 * 980 / 1013 * 273 / (273 + 22) / 22.414 * 0.2 * 1e3, rel=1e-3)


def test_phase_from_the_coldest_day(universe):
    """The annual model of PyNotes (depth positive downward, time lag of 15 days) is sinusoidal_temperature with the phase in its note."""
    day = 86400
    omega, t_0 = 2 * np.pi / (365 * day), 15 * day
    d = universe.evaluate("damping_depth", D_T=0.203e-6, omega_T=omega).value
    assert d == pytest.approx(1.4275, abs=1e-3)
    t = np.arange(1, 366) * day
    for depth in (0, 0.5, 2):
        ours = universe.evaluate("sinusoidal_temperature", T_m="25 degC", A_T=10, z=-depth, d_T=d, omega_T=omega, t=t, phi_T=-(np.pi / 2 + omega * t_0)).value
        pynotes = 25 + 10 * np.exp(-depth / d) * np.sin(omega * t - depth / d - (np.pi / 2 + omega * t_0))
        assert np.allclose(ours - 273.15, pynotes)
        if depth == 0:
            assert t[ours.argmin()] == t_0


def test_boundary_fluxes_join_the_chains(universe):
    """Drainage, infiltration, and heat flux at the surface reach the equations written with q and q_H, but the two ends of a profile are never equated."""
    v = universe.compute("v", q_d="300 mm yr-1", theta=0.25)
    assert v.to("m yr-1").value == pytest.approx(-1.2)
    leached = universe.compute("M_L", q_d="1 mm d-1", c_f="2 mol m-3", t="365 d")
    assert leached.value == pytest.approx(0.73)
    le = universe.compute("LE", R_n="400 W m-2", q_H="-50 W m-2", s_e="145 Pa K-1", gamma_p="66 Pa K-1", alpha_PT=1.26)
    assert le.value == pytest.approx(1.26 * 145 / 211 * 350)
    assert not universe.routes("i_r", ["q_d"]) and not universe.routes("G_0", ["G_z"]) == universe.routes("G_0", ["G_z", "q_H"])
    assert universe.compute("q_v", J_v="1e-6 kg m-2 s-1").value == pytest.approx(1e-9)


def test_water_content_at_named_suctions(universe):
    """A Rosetta loam reaches the wilting point and plant-available water; the named suctions agree with the retention curve."""
    soil = universe.soil("rosetta_2001", "loam")
    wilting = universe.compute("theta_1500", **soil).value
    curve = universe.compute("theta", h=-1.5e6 / (1000 * 9.80665), **soil).value
    assert wilting == pytest.approx(curve, rel=1e-9)
    assert universe.compute("W_p", L_z="1 m", **soil).value > 0.1
    campbell = universe.soil("clapp_hornberger_1978", "loam")
    assert universe.compute("theta_33", **campbell).value == pytest.approx(
        universe.compute("theta", h=-33000 / (1000 * 9.80665), **campbell).value, rel=1e-9)


def test_green_ampt_from_the_rawls_table(universe):
    soil = universe.soil("rawls_1983", "loam")
    assert universe.compute("I_c", t="1 h", theta_i=0.15, h_0="0 m", **soil).value > 0


def test_condition_as_last_step_must_use_what_was_given(universe):
    """Soil temperature from the air temperature must not come from the freezing equation, unless the user names it."""
    given = dict(T_air="25 degC", theta=0.25, **universe.soil("rosetta_2001", "loam"))
    with pytest.raises(UniverseError) as err:
        universe.compute("T", **given)
    assert err.value.code == "NO_ROUTE" and "freezing_head" in err.value.message and "T_air" in err.value.message
    assert universe.compute("T", using="freezing_head", **given).value < 273.15


def test_using_allows_a_condition_in_the_middle(universe):
    given = dict(q="-300 mm yr-1", L_z="1 m", theta=0.25, rho_b="1400 kg m-3", K_oc="0.1 m3 kg-1", f_oc=0.01, t_half="30 d")
    with pytest.raises(UniverseError) as err:
        universe.compute("F_L", **given)
    assert 'using="equation_id"' in err.value.fix and "solute_travel_time" in err.value.fix
    steps = [s["equation"] for s in universe.compute("F_L", using="solute_travel_time", **given).steps]
    assert steps[-2:] == ["solute_travel_time", "leached_fraction"]


def test_disagreement_names_the_equation_that_uses_a_given_input(universe):
    with pytest.raises(UniverseError) as err:
        universe.compute("S_g", S_gr="5e-6 mol m-3 s-1", T="25 degC", T_rr="20 degC", Q_10=2, theta=0.2, theta_rr=0.3, b_wc=1)
    assert err.value.code == "AMBIGUOUS" and "Q_10 is used only by q10_factor" in err.value.fix


def test_field_capacity_by_drainage_or_by_matric_potential(universe):
    """Negligible drainage is the default; a matric potential chosen by the user replaces it without a disagreement."""
    soil = universe.soil("rosetta_2001", "loam")
    default = universe.compute("theta_fc", **soil)
    assert [s["equation"] for s in default.steps] == ["field_capacity_flux"]
    classical = universe.compute("theta_fc", psi_fc="-33 kPa", **soil).value
    assert classical == pytest.approx(universe.compute("theta_33", **soil).value, rel=1e-9)
    modern = universe.compute("theta_fc", psi_fc="-10 kPa", **soil).value
    assert modern > classical
    assert universe.compute("W_p", L_z="1 m", psi_fc="-10 kPa", **soil).value == pytest.approx((modern - universe.compute("theta_1500", **soil).value) * 1.0)
    campbell = universe.compute("theta_fc", psi_fc="-10 kPa", **universe.soil("clapp_hornberger_1978", "loam"))
    assert campbell.steps[-1]["equation"] == "campbell_field_capacity_matric"


def test_instantaneous_profile_method(universe):
    """Storage lost above a depth with a covered surface gives the flux there, and with the head gradient K."""
    given = dict(dW="-25 mm", t="1 d", h_up="-80 cm", h_lo="-70 cm", dz_T="30 cm")
    with pytest.raises(UniverseError):
        universe.compute("K", **given)
    k = universe.compute("K", using="flux_from_storage_change", **given)
    assert k.value == pytest.approx(25 / (1 - 10 / 30) / 1000 / 86400)


def test_wetting_front_suction_from_the_retention_curve(universe):
    a = universe.compute("h_f", h_b="25.4 cm", lambda_bc=0.25)
    b = universe.compute("h_f", alpha_vg="0.002403846 cm-1", m_vg=0.2)
    assert a.value == pytest.approx(0.40, rel=0.005) and b.value == pytest.approx(0.40, rel=0.005)
    assert not a.warnings
