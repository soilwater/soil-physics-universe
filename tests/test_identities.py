"""Derived records must agree with their parents, computed independently."""
import numpy as np
import pytest
from scipy.integrate import quad

HEADS = -np.geomspace(1e-3, 1e3, 60)
VG = {"alpha_vg": 3.6, "n_vg": 1.56, "m_vg": 1 - 1 / 1.56}


def slope(f, x):
    step = 1e-6 * abs(x)
    return (f(x + step) - f(x - step)) / (2 * step)


@pytest.mark.parametrize("retention, capacity, params", [
    ("vg_retention", "vg_capacity", VG),
    ("bc_retention", "bc_capacity", {"h_b": 0.2, "lambda_bc": 0.5}),
])
def test_capacity_is_the_slope_of_retention(universe, retention, capacity, params):
    limits = {"theta_r": 0.05, "theta_s": 0.45}
    for h in HEADS[::4]:
        numeric = 0.4 * slope(lambda x: universe.evaluate(retention, h=x, **params).value, h)
        assert universe.evaluate(capacity, h=h, **params, **limits).value == pytest.approx(numeric, rel=1e-5, abs=1e-12)


def statistical(head, se, kind, l_p=0.5):
    """Relative conductivity by quadrature; `head` gives suction from effective saturation."""
    def integral(top):
        power = 1 if kind == "mualem" else 2
        f = lambda u: head(np.exp(u)) ** -power * np.exp(u)          # noqa: E731  (x = e^u resolves the dry end)
        return quad(f, np.log(top) - 60, np.log(top), limit=400, epsabs=0, epsrel=1e-11)[0]

    ratio = integral(se) / integral(1 - 1e-13)
    return se ** l_p * ratio ** 2 if kind == "mualem" else se ** 2 * ratio


@pytest.mark.parametrize("se", [0.05, 0.3, 0.7, 0.95])
@pytest.mark.parametrize("n", [1.3, 1.56, 2.68])
def test_van_genuchten_mualem(universe, n, se):
    m = 1 - 1 / n
    numeric = statistical(lambda x: (x ** (-1 / m) - 1) ** (1 / n), se, "mualem")
    assert universe.evaluate("vg_mualem", Se=se, m_vg=m, K_s=1.0, l_p=0.5).value == pytest.approx(numeric, rel=1e-3)


@pytest.mark.parametrize("se", [0.05, 0.3, 0.7, 0.95])
def test_van_genuchten_burdine(universe, se):
    n = 3.2
    m = 1 - 2 / n
    numeric = statistical(lambda x: (x ** (-1 / m) - 1) ** (1 / n), se, "burdine")
    assert universe.evaluate("vg_burdine", Se=se, m_vg=m, K_s=1.0).value == pytest.approx(numeric, rel=1e-3)


@pytest.mark.parametrize("se", [0.1, 0.5, 0.9])
def test_brooks_corey(universe, se):
    for kind in ("mualem", "burdine"):
        numeric = statistical(lambda x: x ** (-1 / 1.7), se, kind)
        extra = {"l_p": 0.5} if kind == "mualem" else {}
        assert universe.evaluate(f"bc_{kind}", Se=se, lambda_bc=1.7, K_s=1.0, **extra).value == pytest.approx(numeric, rel=1e-6)


@pytest.mark.parametrize("h", [-0.1, -1.0, -10.0])
def test_kosugi(universe, h):
    p = {"h_med": 0.8, "sigma_k": 1.1}
    from scipy.special import erfcinv
    se = universe.evaluate("kosugi_retention", h=h, **p).value
    numeric = statistical(lambda x: p["h_med"] * np.exp(np.sqrt(2) * p["sigma_k"] * erfcinv(2 * x)), se, "mualem")
    assert universe.evaluate("kosugi_mualem", h=h, K_s=1.0, l_p=0.5, **p).value == pytest.approx(numeric, rel=1e-5)


def mualem_over_head(retention, h, first):
    """Mualem's ratio from the sum of dSe/|h|, which needs no inverse of the retention curve."""
    def total(start):
        suction = np.geomspace(start, 1e30, 2_000_001)
        return np.sum(-np.diff(retention(-suction)) / np.sqrt(suction[1:] * suction[:-1]))
    return retention(h) ** 0.5 * (total(-h) / total(first)) ** 2


@pytest.mark.parametrize("h", [-0.05, -1.0, -30.0])
def test_durner(universe, h):
    p = {"w_1": 0.4, "alpha_1": 20.0, "n_1": 2.2, "alpha_2": 0.5, "n_2": 1.5}
    numeric = mualem_over_head(lambda x: universe.evaluate("durner_retention", h=x, **p).value, h, 1e-9)
    assert universe.evaluate("durner_mualem", h=h, K_s=1.0, l_p=0.5, **p).value == pytest.approx(numeric, rel=1e-4)


@pytest.mark.parametrize("h", [-0.3, -2.0, -50.0])
def test_air_entry_version(universe, h):
    p = {"alpha_vg": 1.5, "n_vg": 1.2, "m_vg": 1 - 1 / 1.2, "h_s": 0.05}
    retention = lambda x: universe.evaluate("vg_air_entry_retention", h=x, **p).value    # noqa: E731
    numeric = mualem_over_head(retention, h, p["h_s"])
    assert universe.evaluate("vg_air_entry_mualem", Se=retention(h), K_s=1.0, l_p=0.5, **p).value == pytest.approx(numeric, rel=1e-4)


def test_s_index_is_the_slope_at_the_inflection_point(universe):
    """Maximum of |d theta / d ln h|."""
    x = np.linspace(-6, 10, 200001)
    se = universe.evaluate("vg_retention", h=-np.exp(x), **VG).value
    steepest = np.max(np.abs(np.gradient(se, x)))
    got = universe.evaluate("s_index", n_vg=VG["n_vg"], m_vg=VG["m_vg"], theta_gs=1.0, theta_gr=0.0).value
    assert got == pytest.approx(steepest, rel=1e-6)


def test_gravity_length_is_the_tangent_at_the_inflection_point(universe):
    h = np.linspace(0.001, 10, 400001)
    se = universe.evaluate("vg_retention", h=-h, **VG).value
    steepest = np.max(np.abs(np.gradient(se, h)))
    got = universe.evaluate("evaporation_gravity_length", alpha_vg=VG["alpha_vg"], n_vg=VG["n_vg"]).value
    assert got == pytest.approx(1 / steepest, rel=1e-5)


def test_gardner_profile_solves_the_steady_equation(universe):
    p = {"K_s": 1e-6, "alpha_G": 2.0, "q": 1e-9}
    f = lambda x: universe.evaluate("gardner_steady_profile", z_w=x, **p).value    # noqa: E731
    for zw in (0.2, 1.0, 2.0):
        K = universe.evaluate("gardner_exponential", h=f(zw), K_s=p["K_s"], alpha_G=p["alpha_G"]).value
        assert slope(f, zw) == pytest.approx(-1 - p["q"] / K, rel=1e-6)


def test_gardner_evaporation_limit(universe):
    """The depth that a given steady flux can reach, by integration to an infinitely dry surface."""
    p = {"K_s": 1e-6, "h_G": 0.3, "n_G": 3.0}
    depth = 2.0
    E = universe.evaluate("gardner_evaporation", D_wt=depth, **p).value
    f = lambda s: 1 / (1 + E / universe.evaluate("gardner_power", h=-s, **p).value)    # noqa: E731
    reached = quad(f, 0, 10, limit=400)[0] + quad(f, 10, np.inf, limit=400)[0]
    assert reached == pytest.approx(depth, rel=5e-3)


def test_linear_infiltration_solves_richards(universe):
    """Finite differences of the exact solution satisfy the equation in the interior."""
    Ks, a, ts, tr = 3e-6, 4.0, 0.45, 0.05
    Se = lambda z, t: universe.evaluate("linear_infiltration", z=z, t=t, K_s=Ks, alpha_G=a, theta_s=ts, theta_r=tr).value  # noqa: E731
    for z, t in ((-0.1, 4e3), (-0.3, 2e4), (-0.5, 5e4)):
        dz, dt = 1e-3, t * 1e-3
        dSdt = (Se(z, t + dt) - Se(z, t - dt)) / (2 * dt)
        dSdz = (Se(z + dz, t) - Se(z - dz, t)) / (2 * dz)
        d2 = (Se(z + dz, t) - 2 * Se(z, t) + Se(z - dz, t)) / dz ** 2
        assert (ts - tr) * dSdt == pytest.approx(Ks / a * d2 + Ks * dSdz, rel=1e-3)


def test_infiltration_limits(universe):
    """Every ponded model starts as S sqrt(t) and ends with a rate of Ks."""
    S, Ks = 1e-3, 1e-6
    front = {"h_0": 0.0, "h_f": S ** 2 / (2 * Ks * 0.3), "theta_s": 0.4, "theta_i": 0.1, "K_s": Ks}
    models = [lambda I: universe.evaluate("green_ampt_time", I_c=I, **front).value,                       # noqa: E741
              lambda I: universe.evaluate("talsma_parlange", I_c=I, S_p=S, K_s=Ks).value,                 # noqa: E741
              lambda I: universe.evaluate("haverkamp_infiltration", I_c=I, S_p=S, K_s=Ks, beta_i=0.6).value]  # noqa: E741
    for time in models:
        assert time(1e-3) == pytest.approx((1e-3 / S) ** 2, rel=0.01)
        rate = 1e-3 / (time(60.0) - time(60.0 - 1e-3))
        assert rate == pytest.approx(Ks, rel=0.02)
    green, talsma, middle = (f(0.5) for f in models)
    assert green < middle < talsma


def test_published_anchors(universe):
    """Values that any soil physicist would recognize."""
    u = universe
    fluid = u.compute("h_c", T="20 degC", r_p="10 um", rho_w="998.2 kg m-3")
    assert fluid.to("cm").value == pytest.approx(149, rel=0.005)
    ks = u.compute("K_s", T="20 degC", k="1 um2", rho_w="998.2 kg m-3")
    assert ks.value == pytest.approx(9.8e-6, rel=0.005)
    per_degree = u.evaluate("freezing_head", T="272.15 K").value * 9.80665e-3
    assert per_degree == pytest.approx(-1.22, rel=0.005)            # MPa per degree
    slope_es = slope(lambda T: u.evaluate("saturation_vapor_pressure", T=T).value, 293.15)
    es = u.evaluate("saturation_vapor_pressure", T=293.15).value
    assert u.evaluate("vapor_pressure_slope", T=293.15, e_s=es).value == pytest.approx(slope_es, rel=1e-6)

    def rho(T):
        return u.evaluate("saturated_vapor_density", T=T, e_s=u.evaluate("saturation_vapor_pressure", T=T).value).value
    assert u.evaluate("vapor_density_slope", T=293.15, rho_vs=rho(293.15)).value == pytest.approx(slope(rho, 293.15), rel=1e-5)


def test_dry_end_is_accurate(universe):
    """1 - (1 - x)^m must not cancel to zero in dry sand."""
    Se = 1e-9
    m = 1 - 1 / 2.68
    got = universe.evaluate("vg_mualem", Se=Se, m_vg=m, K_s=1.0, l_p=0.5).value
    assert got == pytest.approx(Se ** 0.5 * (m * Se ** (1 / m)) ** 2, rel=1e-6)


def test_surface_fluxes_agree_with_penman_monteith(universe):
    """Vapor and sensible heat flux that close the energy balance give Penman-Monteith when the surface is nearly as warm as the air."""
    air, surface, r_a, r_s = 293.15, 293.65, 80.0, 40.0
    value = lambda name, **given: universe.evaluate(name, **given).value
    density = lambda t: value("saturated_vapor_density", e_s=value("saturation_vapor_pressure", T=t), T=t)
    latent_heat = value("latent_heat_vaporization", T=air)
    rate = value("surface_vapor_flux", rho_v0=density(surface), rho_va=0.6 * density(air), rho_w=1000.0, r_a=r_a, r_s=r_s)
    latent = value("evaporation_from_latent_heat", want="LE", E_r=rate, rho_w=1000.0, L_v=latent_heat)
    rho_a = 101325 * 0.02897 / (8.314 * air)
    sensible = value("sensible_heat_flux", rho_a=rho_a, c_p=1005.0, T_sf=surface, T_air=air, r_a=r_a)
    e_s = value("saturation_vapor_pressure", T=air)
    slope = (value("saturation_vapor_pressure", T=surface) - e_s) / (surface - air)
    both = value("penman_monteith", s_e=slope, R_n=latent + sensible, G_0=0.0, rho_a=rho_a, c_p=1005.0, e_s=e_s, e_a=0.6 * e_s,
                 r_a=r_a, r_s=r_s, gamma_p=1005 * 101325 / (0.622 * latent_heat))
    assert both == pytest.approx(latent, rel=0.005)


def test_flow_to_a_root(universe):
    """The profile dries at the rate S_r, delivers S_r to the root, and gives the uptake equation at the distance a_rt*r_c."""
    r_c, r_rt, s = 4e-3, 2e-4, 1e-7
    profile = lambda r: universe.evaluate("root_flux_potential_profile", Phi_rt=0.0, S_r=s, r_c=r_c, r_rt=r_rt, r=r).value
    r, d = np.linspace(5e-4, 3.5e-3, 7), 1e-5
    flow = lambda x: x * (profile(x + d / 2) - profile(x - d / 2)) / d
    assert np.allclose((flow(r + d) - flow(r - d)) / (2 * d * r), -s, rtol=1e-3)
    assert 2 * np.pi * flow(r_rt + d) == pytest.approx(np.pi * r_c**2 * s, rel=1e-2)
    uptake = universe.evaluate("root_uptake_flux_potential", Phi_b=profile(0.53 * r_c), Phi_rt=0.0, r_c=r_c, r_rt=r_rt)
    assert uptake.value == pytest.approx(s, rel=1e-9)


def test_rossi_nimmo_never_rises_as_the_soil_dries(universe):
    from soiluniverse import UniverseError
    record, refused = universe["rossi_nimmo_retention"], 0
    for lam in (0.1, 0.4, 1.0, 2.0):
        for ratio in (1.05, 1.25, 1.65, 2.5):
            p = dict(h_rn=0.2, h_rj=0.2 * ratio, h_rd=1e5, lambda_rn=lam)
            se = record.function()(h=-np.geomspace(0.01, 9.9e4, 4000), **p)
            falls = bool(np.all(np.diff(se) <= 1e-12))
            try:
                universe.evaluate("rossi_nimmo_retention", h=-0.1, **p)
                accepted = True
            except UniverseError:
                accepted, refused = False, refused + 1
            assert accepted == falls
    assert refused                                                              # the limit does refuse some parameters
