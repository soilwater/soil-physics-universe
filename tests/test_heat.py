"""Heat: solutions satisfy their equations, models agree with measurements, and datasets feed the equations."""
import numpy as np
import pytest
import sympy as sp

from soiluniverse import UniverseError


def numeric_residual(universe, record, given, flux):
    """C dT/dt - lambda d2T/dz2 + rho c q dT/dz of a solution, by central differences, relative to its largest term."""
    z, t, dz, dt = -0.12, 30000.0, 1e-3, 5.0

    def T(z, t):
        return universe.evaluate(record, z=z, t=t, **given).value

    storage = 3e6 * (T(z, t + dt) - T(z, t - dt)) / (2 * dt)
    conduction = 1.5 * (T(z + dz, t) - 2 * T(z, t) + T(z - dz, t)) / dz**2
    convection = 4.18e6 * flux * (T(z + dz, t) - T(z - dz, t)) / (2 * dz)
    return abs(storage - conduction + convection) / max(abs(storage), abs(conduction), abs(convection))


@pytest.mark.parametrize("q", [-5e-6, -1e-7, 0.0, 1e-7, 5e-6])
def test_stallman_solves_conduction_convection(universe, q):
    given = dict(T_m=293.15, A_T=10, q=q, rho_w=1000, c_w=4180, lambda_T=1.5, C_T=3e6, omega_T=7.2722e-5)
    assert numeric_residual(universe, "stallman", given, q) < 1e-3


def test_stallman_without_flow_is_the_sinusoidal_solution(universe):
    d = universe.evaluate("damping_depth", D_T=5e-7, omega_T=7.2722e-5).value
    common = dict(T_m=293.15, A_T=10, omega_T=7.2722e-5, z=-0.2, t=12345)
    a = universe.evaluate("sinusoidal_temperature", d_T=d, **common).value
    b = universe.evaluate("stallman", q=0, lambda_T=1.5, C_T=3e6, rho_w=1000, **common).value
    assert a == pytest.approx(b, abs=1e-9)


def test_sinusoidal_flux_is_fouriers_law(universe):
    lam, C, w = 1.5, 3e6, 7.2722e-5
    d = np.sqrt(2 * lam / C / w)

    def T(z):
        return universe.evaluate("sinusoidal_temperature", T_m=293.15, A_T=10, z=z, d_T=d, omega_T=w, t=5000).value

    flux = universe.evaluate("sinusoidal_heat_flux", A_T=10, P_T=np.sqrt(lam * C), z=-0.05, d_T=d, omega_T=w, t=5000).value
    assert flux == pytest.approx(-lam * (T(-0.05 + 1e-4) - T(-0.05 - 1e-4)) / 2e-4, rel=1e-5)


@pytest.mark.parametrize("q", [-5e-6, -3e-7, -1e-8, 2e-7])
def test_flux_from_amplitude_and_lag(universe, q):
    """Amplitude and lag give back the flux and the diffusivity, without the conductivity."""
    soil = dict(lambda_T=1.3, C_T=2.6e6, omega_T=7.2722e-5, dz_T=0.25, rho_w=1000)
    low = universe.evaluate("tracer_amplitude", A_T1=8, q=q, **soil).value
    lag = universe.evaluate("tracer_lag", q=q, **soil).value
    seen = dict(A_T1=8, A_T2=low, t_lag=lag, dz_T=0.25, omega_T=7.2722e-5)
    assert universe.evaluate("tracer_flux", C_T=2.6e6, rho_w=1000, **seen).value == pytest.approx(q, rel=1e-6)
    assert universe.evaluate("tracer_diffusivity", **seen).value == pytest.approx(1.3 / 2.6e6, rel=1e-9)
    assert universe.evaluate("tracer_amplitude", "q", A_T1=8, A_T2=low, **soil).value == pytest.approx(q, rel=1e-6)
    z = universe.evaluate("stallman", T_m=0 + 290, A_T=8, z=-0.25, t=lag + 0.25 * 2 * np.pi / 7.2722e-5, q=q,
                          **{k: v for k, v in soil.items() if k != "dz_T"}).value
    assert z - 290 == pytest.approx(low, rel=1e-6)


def test_ice_is_never_assumed_away(universe):
    """With the total water given, ice must be computed; a default of zero gave results wrong by orders of magnitude."""
    soil = universe.soil("carsel_parrish_1988", "silt loam")
    k = universe.compute("K_f", theta=0.0839, theta_tot=0.35, Omega_f=7, **soil)
    assert "ice_content" in [s["equation"] for s in k.steps] and k.value < 1e-23
    with pytest.raises(UniverseError) as err:
        universe.compute("C_app", T="-1 degC", psi_o=0, rho_b="1.4 g cm-3", theta_tot=0.35, **soil)
    assert err.value.code == "NO_ROUTE" and "freezing_head" in err.value.fix
    h = universe.evaluate("freezing_head", T="-1 degC").value
    right = universe.compute("C_app", T="-1 degC", h=h, rho_b="1.4 g cm-3", theta_tot=0.35, **soil).value
    assert 5e6 < right < 1e7


def test_temperature_differences_refuse_celsius(universe):
    for call in (lambda: universe.evaluate("stefan", lambda_T=1.5, dT_f="8 degC", t="30 d", theta_fr=0.3),
                 lambda: universe.compute("z_f", lambda_T=1.5, dT_f=(8, "degC"), t="30 d", theta_fr=0.3)):
        with pytest.raises(UniverseError) as err:
            call()
        assert err.value.code == "DIFFERENCE"
    assert universe.evaluate("stefan", lambda_T=1.5, dT_f="8 K", t="30 d", theta_fr=0.3).value < 1


def test_numerical_inverse_takes_arrays(universe):
    Se = np.array([0.2, 0.5, 0.9])
    K = universe.evaluate("vg_mualem", K_s=1e-6, Se=Se, m_vg=0.36).value
    assert np.allclose(universe.evaluate("vg_mualem", "Se", K=K, K_s=1e-6, m_vg=0.36).value, Se, rtol=1e-6)


def test_step_solution(universe):
    z, t, D, Ti, T0, lam = sp.Symbol("z", negative=True), *sp.symbols("t D Ti T0 lam", positive=True)
    s = universe["step_temperature"].sympy().rhs
    T = s.subs({x: {"z": z, "t": t, "D_T": D, "T_i": Ti, "T_sf": T0}[x.name] for x in s.free_symbols})
    assert sp.simplify(sp.diff(T, t) - D * sp.diff(T, z, 2)) == 0
    into_soil = lam * sp.diff(T, z).subs(z, 0)
    assert sp.simplify(into_soil - lam * (T0 - Ti) / sp.sqrt(sp.pi * D * t)) == 0


def test_steady_profile_gives_the_water_flux_back(universe):
    given = dict(T_1=283.15, T_2=293.15, z_b=0.5, L_z=1.0, rho_w=1000, lambda_T=1.8)
    for q in (-3e-7, 2e-8, 6e-7):
        T = universe.evaluate("bredehoeft_papadopulos", q=q, **given).value
        assert universe.evaluate("bredehoeft_papadopulos", "q", T=T, **given).value == pytest.approx(q, rel=1e-5)
    down = universe.evaluate("bredehoeft_papadopulos", q=-3e-7, **given).value
    assert down > 288.15, "downward flow carries the warm upper temperature down"


def test_heat_pulse_records_agree(universe):
    """The maximum of the temperature curve gives the heat capacity and diffusivity that produced it."""
    r, lam, C, Q = 0.006, 1.2, 2.4e6, 600.0
    t = np.linspace(5, 60, 200001)
    rise = universe.evaluate("heat_pulse_temperature", Q_l=Q, lambda_T=lam, r=r, D_T=lam / C, t=t).value
    peak = int(np.argmax(rise))
    assert universe.evaluate("heat_pulse_capacity", Q_l=Q, r=r, dT_max=rise[peak]).value == pytest.approx(C, rel=1e-6)
    assert universe.evaluate("heat_pulse_diffusivity", r=r, t_max=t[peak]).value == pytest.approx(lam / C, rel=1e-4)


def test_apparent_heat_capacity_is_the_slope_of_liquid_water(universe):
    """C_app - C_T = rho_w L_f d(theta)/dT along the freezing curve of a loam."""
    soil = universe.soil("carsel_parrish_1988", "loam")

    def liquid(T):
        h = universe.evaluate("freezing_head", T=T, rho_w=1000).value
        return universe.compute("theta", h=h, **soil).value

    T = 272.65
    h = universe.evaluate("freezing_head", T=T, rho_w=1000).value
    slope = universe.compute("C_h", h=h, **soil).value
    got = universe.evaluate("apparent_heat_capacity", C_T=2.5e6, rho_w=1000, T=T, C_h=slope).value - 2.5e6
    assert got == pytest.approx(1000 * 333700 * (liquid(T + 1e-3) - liquid(T - 1e-3)) / 2e-3, rel=1e-5)


def conductivity_errors(universe, record, extra=lambda soil: {}):
    """Relative errors against the measured curves of Sepaskhah (2024), from 10% to 90% saturation."""
    out = {}
    for name in universe.soils["sepaskhah_2024"]["soils"]:
        s = universe.soil("sepaskhah_2024", name)
        theta = np.linspace(0.1, 0.9, 9) * s["phi"]
        measured = universe.evaluate("sigmoidal_conductivity", theta=theta, K_sg=s["K_sg"], A_sg=s["A_sg"], B_sg=s["B_sg"]).value
        known = {"theta": theta, "S": theta / s["phi"], **s, **extra(s)}
        model = universe.evaluate(record, **{v: known[v] for v in universe[record].inputs if v in known}).value
        out[name] = np.mean(np.abs(model / measured - 1))
    return out


def test_conductivity_models_against_measured_soils(universe):
    """Loose limits: the models are approximate. They catch a wrong coefficient or unit."""
    def saturated(s):
        solids = universe.evaluate("solids_thermal_conductivity", f_q=0.5 * s["f_sand"]).value
        return {"lambda_sat": universe.evaluate("saturated_thermal_conductivity", lambda_so=solids, phi=s["phi"]).value,
                "alpha_lu": 0.96 if s["f_sand"] > 0.4 else 0.27}

    for record, limit in (("lu2014_conductivity", 0.30), ("lu2007_conductivity", 0.30), ("johansen_conductivity", 0.40),
                          ("campbell_thermal_conductivity", 0.45)):
        errors = conductivity_errors(universe, record, saturated)
        assert np.mean(list(errors.values())) < limit, (record, errors)


def test_models_are_dry_conductivity_at_low_saturation(universe):
    wet = universe.evaluate("johansen_conductivity", lambda_sat=2.0, rho_b=1300, S=[0.0, 0.05, 1.0], f_clay=0.3).value
    assert wet[0] == wet[1] == pytest.approx((0.135 * 1300 + 64.7) / (2700 - 0.947 * 1300))
    assert wet[2] == pytest.approx(2.0)


# ---- heat pulse sensors -------------------------------------------------------------------------------------

SOIL = dict(lambda_T=1.2, D_T=5e-7, r=0.006)


def rise(universe, t, t_h=8.0, **other):
    return universe.evaluate("heat_pulse_rise", P_l=40, t=t, t_h=t_h, **{**SOIL, **other}).value


def test_short_pulse_is_the_instantaneous_solution(universe):
    t = np.array([10.0, 30.0, 90.0])
    short = universe.evaluate("heat_pulse_rise", P_l=600 / 0.01, t=t, t_h=0.01, **SOIL).value
    assert np.allclose(short, universe.evaluate("heat_pulse_temperature", Q_l=600, t=t, **SOIL).value, rtol=1e-3)


def test_single_point_recovers_the_soil(universe):
    t = np.linspace(10, 60, 500001)
    curve = rise(universe, t)
    peak = int(np.argmax(curve))
    D = universe.evaluate("single_point_diffusivity", r=0.006, t_max=t[peak], t_h=8).value
    C = universe.evaluate("single_point_capacity", P_l=40, D_T=D, dT_max=curve[peak], r=0.006, t_max=t[peak], t_h=8).value
    assert D == pytest.approx(5e-7, rel=1e-4) and C == pytest.approx(2.4e6, rel=1e-4)


def test_finite_heater(universe):
    """A long heater is the line source, and averaging over the heating time gives the pulsed solution."""
    long = universe["heat_pulse_finite_heater"].function()
    s, w = np.polynomial.legendre.leggauss(60)
    for t in (12.0, 40.0, 150.0):
        times = t - 4 + 4 * s
        pulse = np.sum(w / 2 * long(Q_l=320.0, lambda_T=1.2, D_T=5e-7, r=0.006, t=times, L_h=10.0, z_h=5.0))
        assert pulse == pytest.approx(float(rise(universe, t)), rel=1e-6)
    short = universe.evaluate("heat_pulse_finite_heater", Q_l=320, t=150, L_h=0.034, z_h=0.019, **SOIL).value
    assert short < universe.evaluate("heat_pulse_temperature", Q_l=320, t=150, **SOIL).value


def test_icpc(universe):
    from soiluniverse.laplace import invert
    model, t = universe["heat_pulse_icpc"].function(), np.array([-3.0, 5.0, 20.0, 40.0, 100.0])

    def pulse(radius):
        def heating(t):
            return invert(lambda p: model(P_l=40.0, lambda_T=1.2, C_T=2.4e6, r=0.006, r_n=radius, C_n=2.8e6, p_L=p), t)
        return heating(t) - heating(t - 8)

    thin, thick = pulse(1e-6), pulse(0.00105)
    assert thin[0] == 0 and np.allclose(thin[1:], rise(universe, t[1:]), rtol=1e-4)
    assert 0.01 < np.max(np.abs(thick[1:] / thin[1:] - 1)) < 1, "needles of 2 mm change the curve"


def test_laplace_inversion():
    from soiluniverse.laplace import invert
    t = np.array([0.5, 1.0, 3.0])
    assert np.allclose(invert(lambda p: 1 / (p + 1), t), np.exp(-t), rtol=1e-4)
    assert np.allclose(invert(lambda p: 1 / p**2, t), t, rtol=1e-6)


def test_spacing_calibration(universe):
    """A wrong spacing gives a wrong heat capacity; the apparent spacing recovers the true one."""
    wrong = 2.4e6 * (0.0066 / 0.006) ** 2
    assert universe.evaluate("apparent_needle_spacing", r=0.006, C_fit=wrong, C_ref=2.4e6).value == pytest.approx(0.0066)
    far = rise(universe, 30.0, r=0.0066)
    assert far == pytest.approx(float(rise(universe, 30.0, D_T=1.2 / wrong)), rel=1e-12)


def test_heater_needle_cooling(universe):
    late = universe.evaluate("heater_needle_cooling", P_l=40, lambda_T=1.2, t=3000, t_h=8).value
    assert float(rise(universe, 3000.0, r=1e-4)) == pytest.approx(late, rel=1e-4)


def test_heat_pulse_water_flux(universe):
    """Moving line source: the rise above and below the heater gives back the flux."""
    q, lam, C, r = 3e-6, 1.2, 2.4e6, 0.006
    v, D, t = q * 1000 * 4182 / C, lam / C, 25.0
    up, low = (np.exp(-((x - v * t) ** 2) / (4 * D * t)) for x in (r, -r))
    assert universe.evaluate("heat_pulse_water_flux", lambda_T=lam, r=r, rho_w=1000, dT_up=up, dT_lo=low).value == pytest.approx(q, rel=1e-9)


# ---- datasets -----------------------------------------------------------------------------------------------

def test_every_dataset_value_is_possible(universe):
    for name, about in universe.datasets.items():
        table = universe.dataset(name)
        assert {*about["columns"], *about["info"]} == set(table)
        assert len({len(v) for v in table.values()}) == 1
        assert about["source"] in universe.references
        for column in about["columns"]:
            values = table[column][~np.isnan(table[column])]
            assert len(values) and np.isfinite(values).all()
            universe.check_range(column, values)


def test_dataset_rows_and_units(universe):
    assert len(universe.dataset("gshp")["id"]) == 11705
    assert len(universe.dataset("unsoda")["id"]) == 790
    first = universe.dataset("unsoda", id="1010")
    assert first["location"][0] == "Union Springs, AL, USA"
    assert first["K_s"][0] == pytest.approx(171.1 / 100 / 86400) and first["rho_b"][0] == pytest.approx(1640)
    points = universe.dataset("unsoda_points", need=["h", "theta"], id="1010", place="lab")
    assert points["theta"][0] == 0.38 and points["h"].min() < 0
    sand = universe.dataset("gshp", need="K_s", texture="sand", database="Florida_database")
    assert 2 < np.median(sand["K_s"]) * 86400 < 12, "m per day; the original unit was cm/h"


def test_dataset_refuses(universe):
    for call, code in ((lambda: universe.dataset("gsph"), "UNKNOWN_DATASET"),
                       (lambda: universe.dataset("gshp", need="K"), "UNKNOWN_COLUMN"),
                       (lambda: universe.dataset("gshp", texture="Loam"), "NO_ROWS")):
        with pytest.raises(UniverseError) as err:
            call()
        assert err.value.code == code


def test_chain_over_thousands_of_soils(universe):
    """From a pressure head to the damping depth of thousands of measured soils in one call per step."""
    s = universe.dataset("gshp", need=["f_sand", "f_clay", "rho_b"])
    hydraulic = {k: s[k] for k in ("theta_r", "theta_s", "alpha_vg", "n_vg")}
    theta = universe.compute("theta", h="-3.3 m", **hydraulic).value
    ok = s["rho_b"] > 1100
    theta, sand, clay, rho_b = theta[ok], s["f_sand"][ok], s["f_clay"][ok], s["rho_b"][ok]
    conductivity = universe.compute("lambda_T", route=[("porosity", "phi"), ("lu2014_conductivity", "lambda_T")],
                                    theta=theta, f_sand=sand, f_clay=clay, rho_b=rho_b).value
    capacity = universe.evaluate("heat_capacity", rho_b=rho_b, theta=theta, rho_w=1000).value
    depth = universe.compute("d_T", lambda_T=conductivity, C_T=capacity, P_d="24 h").value
    assert len(depth) > 8000 and 0.05 < np.quantile(depth, 0.01) and np.quantile(depth, 0.99) < 0.25


def test_gshp_fits_reproduce_unsoda_measurements(universe):
    """The soils in both datasets: fitted curves of one against the measured points of the other."""
    soils = universe.dataset("gshp", database="UNSODA")
    points = universe.dataset("unsoda_points", need=["h", "theta"], place="lab", branch="drying")
    errors = []
    for i, name in enumerate(soils["id"]):
        mine = (points["id"] == name.removeprefix("UNSODA")) & (points["h"] < 0)
        if mine.sum() >= 5:
            fit = {k: soils[k][i] for k in ("theta_r", "theta_s", "alpha_vg", "n_vg")}
            theta = universe.compute("theta", h=points["h"][mine], **fit).value
            errors.append(np.sqrt(np.mean((theta - points["theta"][mine]) ** 2)))
    assert len(errors) > 100 and np.median(errors) < 0.02


def test_percolation_conductivity(universe):
    """All 38 samples of Patrignani et al. (2023): the implicit equation of Ghanbarian and Daigle (2016) is satisfied from dry to saturated."""
    names = list(universe.soils["kansas_mesonet_thermal"]["soils"])
    assert len(names) == 38
    for name in names:
        soil = universe.soil("kansas_mesonet_thermal", name)
        wet, dry, theta_s = soil["lambda_sat"], soil["lambda_dry"], soil["theta_s"]
        estimated = {"theta_c": universe.evaluate("percolation_critical_water_content", f_clay=soil["f_clay"]).value, "t_sc": universe.evaluate("percolation_exponent", f_clay=soil["f_clay"]).value}
        for p in (estimated, {"theta_c": soil["theta_c"], "t_sc": soil["t_sc"]}):
            theta = np.linspace(0, theta_s, 30)
            result = universe.evaluate("percolation_conductivity", theta=theta, theta_s=theta_s, lambda_sat=wet, lambda_dry=dry, **p).value
            assert result[0] == pytest.approx(dry, rel=1e-6) and result[-1] == pytest.approx(wet, rel=1e-9) and np.all(np.diff(result) > 0)
            x, r, k = (result / wet) ** (1 / p["t_sc"]), (dry / wet) ** (1 / p["t_sc"]), (theta_s - p["theta_c"]) / p["theta_c"]
            assert np.allclose((theta_s - theta) * (r - x) / (r + k * x) + theta * (1 - x) / (1 + k * x), 0, atol=1e-6)
