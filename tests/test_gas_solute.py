"""Gases, solutes, and moisture waves: mass balance, limits, and agreement between records that must agree."""
import numpy as np
import pytest

from soiluniverse import UniverseError

FLOW = dict(v=-1e-6, D_h=5e-8, R_f=2.0)                                 # downward, SI


def slope(f, x, step=1e-4):
    return (f(x + step) - f(x - step)) / (2 * step)


def integral(y, x):
    return float(np.sum((y[1:] + y[:-1]) / 2 * np.diff(x)))


# ---- solutes ------------------------------------------------------------------------------------

def test_third_type_solution_conserves_mass(universe):
    z, t, theta = np.linspace(-1.5, 0, 6001), 5 * 86400.0, 0.3
    c = universe["solute_step_third_type"].function()(z=z, t=t, c_in=10.0, **FLOW)
    assert theta * FLOW["R_f"] * integral(c, z) == pytest.approx(theta * 1e-6 * t * 10.0, rel=1e-5)
    first = universe["solute_step_first_type"].function()(z=z, t=t, c_in=10.0, mu_s=0.0, **FLOW)
    assert FLOW["R_f"] * integral(first, z) > 1.05 * 1e-6 * t * 10.0    # more than the water carries: the note says so


def test_flux_concentration_of_third_type_is_first_type(universe):
    third = universe["solute_step_third_type"].function()
    z, t = np.linspace(-0.5, -0.02, 20), 4 * 86400.0
    c_f = third(z=z, t=t, c_in=10.0, **FLOW) + 5e-8 / 1e-6 * slope(lambda s: third(z=s, t=t, c_in=10.0, **FLOW), z)
    assert np.allclose(c_f, universe["solute_step_first_type"].function()(z=z, t=t, c_in=10.0, mu_s=0.0, **FLOW), atol=1e-4)


def test_third_type_solution_satisfies_the_equation(universe):
    f = universe["solute_step_third_type"].function()
    z, t = np.linspace(-0.5, -0.02, 20), 4 * 86400.0
    dt = slope(lambda s: f(z=z, t=s, c_in=10.0, **FLOW), t, 10.0)
    dz = slope(lambda s: f(z=s, t=t, c_in=10.0, **FLOW), z)
    dzz = slope(lambda a: slope(lambda s: f(z=s, t=t, c_in=10.0, **FLOW), a, 2e-4), z, 2e-4)
    assert np.max(np.abs(2 * dt - 5e-8 * dzz - 1e-6 * dz)) < 1e-4 * np.max(np.abs(1e-6 * dz))


def test_surface_pulse(universe):
    """Nothing is lost through the surface, and the pulse is the time derivative of the step with the same inflow."""
    p = dict(v=-1e-6, D_h=5e-8, R_f=1.5)
    z, t = np.linspace(-1.5, 0, 3001), 3e5
    c = universe["solute_surface_pulse"].function()(z=z, t=t, M_as=1.0, theta=0.3, mu_s=1e-6, **p)
    assert 0.3 * 1.5 * integral(c, z) == pytest.approx(np.exp(-1e-6 * t / 1.5), rel=1e-5)
    step = universe["solute_step_third_type"].function()
    rate = slope(lambda s: step(z=z, t=s, c_in=1.0, **p), t, 10.0) / (0.3 * 1e-6)
    assert np.allclose(c, rate * np.exp(-1e-6 * t / 1.5), rtol=1e-5, atol=1e-6)


def test_leached_fraction_with_dispersion_is_what_drains(universe):
    """Water and dispersion carry the same total past a depth as the closed form says."""
    p = dict(v=-1e-6, D_h=5e-8, R_f=1.5, mu_s=1e-6, M_as=1.0, theta=0.3)
    c = universe["solute_surface_pulse"].function()
    t = np.linspace(1e3, 6e6, 60001)
    J = 0.3 * (1e-6 * c(z=-0.5, t=t, **p) + 5e-8 * slope(lambda z: c(z=z, t=t, **p), -0.5))
    F = universe.evaluate("leached_fraction_dispersion", v=-1e-6, D_h=5e-8, mu_s=1e-6, L_z=0.5).value
    assert integral(J, t) == pytest.approx(F, rel=1e-4)
    assert F > universe.evaluate("leached_fraction", t_tr=0.5 * 1.5 / 1e-6, t_half=np.log(2) * 1.5 / 1e-6).value


def test_messages_of_the_gas_trial(universe):
    """What stopped the AI that tried the gas and solute records."""
    assert universe.evaluate("partial_pressure", x_g="420 ppm", P_a=1e5).value == pytest.approx(42)
    with pytest.raises(UniverseError, match="1 of 3 values, the first at index 1"):
        universe.evaluate("swlr_gas", eps_a=[0.1, 0.5, 0.2], phi=0.45)
    with pytest.raises(UniverseError) as err:
        universe.compute("D_rel", eps_a=0.2, phi=0.45, using="moldrup_campbell_gas")
    assert "eps_100" in err.value.fix and "b_c" in err.value.fix
    with pytest.raises(UniverseError) as err:
        universe.compute("K_aw", T="20 degC", H_cp25=1.0)
    assert "B_H" in err.value.fix
    r = universe.compute("S_g", T="25 degC", T_rr="20 degC", S_gr=2e-6, f_w=1.0, using="lloyd_taylor_factor")
    assert any(w.startswith("T_rr was given") for w in r.warnings)


def test_decaying_front_becomes_steady(universe):
    given = dict(z=np.linspace(-0.5, 0, 6), v=-1e-6, D_h=5e-8, mu_s=1e-6, c_in=10.0)
    late = universe["solute_step_first_type"].function()(t=1e8, R_f=2.0, **given)
    assert np.allclose(late, universe["solute_steady_decay"].function()(**given), rtol=1e-8)


def test_pulses_conserve_mass_and_agree(universe):
    p = dict(t=2e5, v=-1e-6, D_h=5e-8, R_f=1.5, mu_s=1e-6, theta=0.3)
    left = np.exp(-1e-6 * 2e5 / 1.5) / (0.3 * 1.5)
    z, x = np.linspace(-0.8, 0.5, 651), np.linspace(-0.5, 0.5, 501)
    assert integral(universe["solute_pulse"].function()(z=z, M_as=1.0, **p), z) == pytest.approx(left, rel=1e-6)
    line = universe["solute_line_pulse"].function()(x=x[:, None], z=z, N_ls=1.0, D_hT=1e-8, **p)
    assert integral(np.array([integral(row, z) for row in line]), x) == pytest.approx(left, rel=1e-6)
    point = universe["solute_point_pulse"].function()(x=0.05, y=x, z=-0.1, N_s=1.0, D_hT=1e-8, **p)
    assert integral(point, x) == pytest.approx(universe["solute_line_pulse"].function()(x=0.05, z=-0.1, N_ls=1.0, D_hT=1e-8, **p), rel=1e-6)


@pytest.mark.parametrize("isotherm, factor, given", [
    ("freundlich_isotherm", "retardation_freundlich", dict(K_F=1e-3, n_F=0.7, c_r=1.0)),
    ("langmuir_isotherm", "retardation_langmuir", dict(s_max=0.01, k_La=0.5))])
def test_retardation_is_the_slope_of_the_isotherm(universe, isotherm, factor, given):
    s = slope(lambda c: universe.evaluate(isotherm, c_s=c, **given).value, 3.0)
    assert universe.evaluate(factor, c_s=3.0, rho_b=1400.0, theta=0.25, **given).value == pytest.approx(1 + 1400 * s / 0.25, rel=1e-6)


def test_leached_fraction_agrees_with_steady_transport(universe):
    """Without dispersion the steady profile is the attenuation factor."""
    mu = universe.evaluate("decay_half_life", "mu_s", t_half="30 d", R_f=2).value
    time = universe.compute("t_tr", L_z=0.5, theta=0.3, R_f=2, q=-3e-7).value
    F = universe.evaluate("leached_fraction", t_tr=time, t_half="30 d").value
    c = universe["solute_steady_decay"].function()(z=-0.5, v=-1e-6, D_h=1e-12, mu_s=mu, c_in=1.0)
    assert c == pytest.approx(F, rel=1e-4)


def test_yield_and_leaching(universe):
    assert universe.evaluate("salinity_yield", b_Y="0.2 m dS-1", EC_e="50 dS m-1", EC_t="1 dS m-1").value == 0
    with pytest.raises(UniverseError):
        universe.evaluate("leaching_requirement", EC_iw="5 dS m-1", EC_e="1 dS m-1")


# ---- gases --------------------------------------------------------------------------------------

def test_steady_profiles_solve_the_diffusion_equation(universe):
    z, D = np.linspace(-0.9, -0.1, 9), 1e-6
    cases = [("gas_steady_production", dict(c_ga=0.017, S_g=5e-6, L_z=1.0), lambda c: 5e-6),
             ("gas_steady_exponential", dict(c_ga=0.017, S_g0=5e-6, z_p=0.2), lambda c: 5e-6 * np.exp(z / 0.2)),
             ("gas_steady_loss", dict(c_ga=0.017, S_g=5e-6, k_g1=2e-6), lambda c: 5e-6 - 2e-6 * c)]
    for name, given, source in cases:
        f = universe[name].function()
        c = f(z=z, D_g=D, **given)
        curvature = (f(z=z + 1e-3, D_g=D, **given) - 2 * c + f(z=z - 1e-3, D_g=D, **given)) / 1e-6
        assert np.allclose(D * curvature, -source(c), rtol=1e-4, atol=1e-11)
        assert f(z=0.0, D_g=D, **given) == pytest.approx(0.017)


def test_surface_flux_agrees_with_the_profile(universe):
    given = dict(c_ga=0.017, S_g=5e-6, D_g=1e-6)
    loss = universe["gas_steady_loss"].function()
    J = -1e-6 * (loss(z=0.0, k_g1=2e-6, **given) - loss(z=-1e-6, k_g1=2e-6, **given)) / 1e-6
    assert universe.evaluate("gas_surface_flux_loss", k_g1=2e-6, **given).value == pytest.approx(J, rel=1e-4)
    f = universe["gas_steady_production"].function()
    J = -1e-6 * (f(z=0.0, L_z=1.0, **given) - f(z=-1e-6, L_z=1.0, **given)) / 1e-6
    assert universe.evaluate("gas_surface_flux_production", S_g=5e-6, L_z=1.0).value == pytest.approx(J, rel=1e-4)


def test_oxygen_limits(universe):
    """At the penetration depth, and at the critical radius, the concentration just reaches zero."""
    L = universe.evaluate("oxygen_penetration_depth", D_g=1e-7, c_ga=8.0, S_g=-1e-5).value
    assert universe["gas_steady_production"].function()(z=-L, L_z=L, c_ga=8.0, S_g=-1e-5, D_g=1e-7) == pytest.approx(0, abs=1e-9)
    R = universe.evaluate("aggregate_critical_radius", D_ag=1e-10, c_ga=8.0, S_g=-1e-5).value
    assert universe["aggregate_oxygen"].function()(r=0.0, R_ag=R, c_ga=8.0, S_g=-1e-5, D_ag=1e-10) == pytest.approx(0, abs=1e-9)
    with pytest.raises(UniverseError):
        universe.evaluate("aggregate_oxygen", r=0.0, R_ag=2 * R, c_ga=8.0, S_g=-1e-5, D_ag=1e-10)


def test_diffusivity_models(universe):
    """In dry soil the WLR model is Marshall's; SWLR with C_m = 1 is close to it; Penman is the highest."""
    assert universe.evaluate("wlr_marshall_gas", eps_a=0.45, phi=0.45).value == pytest.approx(universe.evaluate("marshall_gas", eps_a=0.45).value)
    given = dict(eps_a=0.2, phi=0.45)
    D = {m: universe.evaluate(m, **{k: v for k, v in given.items() if k in universe[m].variables}).value
         for m in ("penman_gas", "marshall_gas", "millington_quirk_1960_gas", "millington_quirk_gas", "wlr_marshall_gas", "swlr_gas")}
    assert max(D, key=D.get) == "penman_gas" and min(D.values()) > 0.01
    assert universe.evaluate("swlr_gas", C_m=1, **given).value == pytest.approx(D["wlr_marshall_gas"], rel=0.1)


def test_hutchinson_mosier_recovers_the_first_flux(universe):
    """A chamber above a source of constant concentration fills exponentially."""
    H, rate, rise, dt = 0.15, 1e-3, 0.01, 300.0
    c = [0.016 + rise * (1 - np.exp(-rate * k * dt)) for k in range(3)]
    J = universe.evaluate("chamber_flux_hutchinson_mosier", H_c=H, dt_c=dt, c_c0=c[0], c_c1=c[1], c_c2=c[2]).value
    assert J == pytest.approx(H * rise * rate, rel=1e-6)
    assert universe.evaluate("chamber_flux_linear", H_c=H, dt_c=dt, c_c0=c[0], c_c1=c[1]).value < J


def test_chain_from_gas_table_to_flux(universe):
    """Gas table, temperature, porosity and two concentrations to a flux, in one call."""
    co2 = universe.soil("gases", "CO2")
    r = universe.compute("J_g", D_gr=co2["D_gr"], T="20 degC", P_a="100 kPa", eps_a=0.2, phi=0.45, c_g1=0.1, c_g2=0.2, dz_T="10 cm",
                         using="swlr_gas")
    by_hand = 0.1381e-4 * (293.15 / 273.15)**1.81 * 1.01325 * 0.2**(1 + 2.1 * 0.45) * 0.2 / 0.45 * 0.1 / 0.1
    assert r.value == pytest.approx(by_hand, rel=1e-6)
    K = universe.compute("K_aw", H_cp25=co2["H_cp25"], B_H=co2["B_H"], T="25 degC").value
    assert K == pytest.approx(1.19, abs=0.02)


# ---- moisture waves -----------------------------------------------------------------------------

def test_moisture_wave_inversion(universe):
    p = dict(D_w=1e-7, k_th=1e-6, omega_m=1.4544e-5, dz_T=0.2)
    A2 = universe.evaluate("moisture_wave_amplitude", A_w1=0.02, **p).value
    lag = universe.evaluate("moisture_wave_lag", **p).value
    seen = dict(A_w1=0.02, A_w2=A2, t_lag=lag, omega_m=p["omega_m"], dz_T=0.2)
    assert universe.evaluate("moisture_wave_diffusivity", **seen).value == pytest.approx(1e-7, rel=1e-9)
    assert universe.evaluate("moisture_wave_velocity", **seen).value == pytest.approx(1e-6, rel=1e-9)
    assert universe.evaluate("diffusivity", "K", C_h=0.05, D_w=universe.evaluate("moisture_wave_diffusivity", **seen).value).value == pytest.approx(5e-9, rel=1e-9)


def test_moisture_wave_in_a_nonlinear_soil(universe):
    """Water contents simulated with the nonlinear equation give K back within 5% (loam, flux 5 mm/d +- 50%, period 5 d)."""
    from scipy.integrate import solve_ivp
    from scipy.optimize import brentq
    soil = universe.soil("carsel_parrish_1988", "loam")
    soil.update(m_vg=1 - 1 / soil["n_vg"], l_p=0.5)
    f = {k: universe[k] for k in ("vg_retention", "vg_mualem", "vg_capacity")}

    def call(name, **given):
        return f[name].function()(**{k: v for k, v in given.items() if k in f[name].inputs})

    def theta(h):
        return soil["theta_r"] + (soil["theta_s"] - soil["theta_r"]) * call("vg_retention", h=h, **soil)

    def K(h):
        return call("vg_mualem", Se=call("vg_retention", h=h, **soil), **soil)

    def C(h):
        return call("vg_capacity", h=h, **soil)
    q0, w = 0.005 / 86400, 2 * np.pi / (5 * 86400)
    h0 = brentq(lambda h: np.log(K(h) / q0), -10, -0.01)
    n, depth = 101, 3.0
    z = np.linspace(-depth, 0, n)
    dz = z[1] - z[0]
    cell = np.full(n, dz)
    cell[[0, -1]] = dz / 2

    def rate(t, h):
        k = K(h)
        q = -(k[1:] + k[:-1]) / 2 * (np.diff(h) / dz + 1)
        q = np.concatenate([[-k[0]], q, [-q0 * (1 + 0.5 * np.sin(w * t))]])
        return -np.diff(q) / cell / C(h)
    period = 5 * 86400
    times = np.linspace(8 * period, 10 * period, 200, endpoint=False)
    run = solve_ivp(rate, (0, 10 * period), np.full(n, h0), method="BDF", t_eval=times, rtol=1e-6, atol=1e-8, max_step=period / 20)
    upper, lower = (int(np.argmin(abs(z - d))) for d in (-0.2, -0.6))
    wave = [2 * np.mean(theta(run.y[i]) * np.exp(-1j * w * times)) for i in (upper, lower)]
    lag = (np.angle(wave[0] / wave[1]) % (2 * np.pi)) / w
    D = universe.evaluate("moisture_wave_diffusivity", A_w1=abs(wave[0]), A_w2=abs(wave[1]), t_lag=lag, omega_m=w, dz_T=z[upper] - z[lower]).value
    assert D * C(h0) == pytest.approx(q0, rel=0.05)


def test_bicarbonate_slows_co2(universe):
    """K_aw/B_ic in gas_capacity counts all dissolved carbon, and pure water in equilibrium with the air has the known pH."""
    b = universe.evaluate("dissolved_carbon_ratio", pH=7.5, T="25 degC").value
    stored = universe.evaluate("gas_capacity", eps_a=0.2, theta=0.3, K_aw=1.2 / b).value
    c_s = universe.evaluate("henry_law", "c_s", c_g=0.1, K_aw=1.2).value
    assert stored * 0.1 == pytest.approx(0.2 * 0.1 + 0.3 * b * c_s, rel=1e-12)
    # rain water: the only ions are H+ and HCO3-, so [H+] = (B_ic - 1)*c_s; at 400 ppm and 25 degC the pH is about 5.6
    c_s = 400e-6 * 101325 * 3.4e-4
    from scipy.optimize import brentq
    excess = lambda x: (universe.evaluate("dissolved_carbon_ratio", pH=x, T="25 degC").value - 1) * c_s - 1e3 * 10**-x
    assert brentq(excess, 4, 7) == pytest.approx(5.61, abs=0.02)


# ---- clay: records found wrong by independent solutions ---------------------------------------------

def test_clay_charge_gives_a_negative_potential(universe):
    psi = universe.compute("psi_ch", CEC="900 mmol kg-1", a_m="750 m2 g-1", c_s="10 mol m-3", T="298.15 K", z_v=1)
    assert float(psi.value) == pytest.approx(-0.153339, rel=1e-4)


def test_cooling_does_not_remove_salt(universe):
    cold = universe.evaluate("conductivity_ec_temperature", EC_w="2 dS m-1", T="10 degC").value
    salts = universe.compute("TDS", EC_wT=float(cold), T="10 degC")
    assert float(salts.value) == pytest.approx(1.28, rel=1e-6)                  # 640 mg/L for each dS/m at 25 °C


@pytest.mark.parametrize("z_v", [1, 2, 3])
@pytest.mark.parametrize("d", [1e-9, 2e-9, 5e-9])
def test_midplane_concentration_against_the_exact_solution(universe, z_v, d):
    """Poisson-Boltzmann between two plates without added salt, for a charge of 0.11 C/m2."""
    from scipy.optimize import brentq
    thermal, e, avogadro = 1.380649e-23 * 298.15, 1.602176634e-19, 6.02214076e23
    eps, charge = 78.54 * 8.8541878128e-12, 0.11
    wall = z_v * e * charge / (2 * eps * thermal)
    k = brentq(lambda x: x * np.tan(x * d) - wall, 1e-3 / d, (np.pi / 2 - 1e-9) / d)
    exact = 2 * eps * thermal * (k / (z_v * e)) ** 2 / avogadro
    c = universe.evaluate("midplane_concentration", z_v=z_v, d_cl=d, x_0c=1 / wall, eps_w=78.54, T=298.15).value
    assert float(c) == pytest.approx(exact, rel=0.03)


def test_swelling_pressure_counts_both_ions(universe):
    c_md, c_s = 205.0, 100.0
    both = 8.314462618 * 298.15 * (c_md + c_s ** 2 / c_md - 2 * c_s)            # the anions follow from Boltzmann
    assert float(universe.evaluate("swelling_pressure", T=298.15, c_md=c_md, c_s=c_s).value) == pytest.approx(both, rel=1e-6)
