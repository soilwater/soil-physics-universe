"""Stress below wheels, compaction, and limits for roots and tillage."""
import numpy as np
import pytest


@pytest.mark.parametrize("nu", [3, 4, 5, 6])
def test_wheel_stress_is_the_sum_of_point_loads(universe, nu):
    """Both circular solutions against point loads over the contact area. A point load causes only a radial principal stress, sigma_z/cos^2."""
    p, area, z = 120e3, 0.35, -0.4
    edges = np.linspace(0, np.sqrt(area / np.pi), 2001)
    r, dr = (edges[1:] + edges[:-1]) / 2, np.diff(edges)
    point = universe.evaluate("point_load_stress", F_wh=p * 2 * np.pi * r * dr, z=z, r=r, nu_F=nu).value
    given = dict(sigma_0=p, A_wh=area, z=z, nu_F=nu)
    assert universe.evaluate("circular_load_stress", **given).value == pytest.approx(point.sum(), rel=1e-5)
    assert universe.evaluate("circular_load_mean_stress", **given).value == pytest.approx((point * (r**2 + z**2) / z**2).sum() / 3, rel=1e-5)


def test_point_load_is_carried_at_every_depth(universe):
    """The vertical stress over a horizontal plane adds up to the load, for every concentration factor."""
    edges = np.linspace(0, 200, 400001)
    r, dr = (edges[1:] + edges[:-1]) / 2, np.diff(edges)
    for nu in (3, 5):
        s = universe.evaluate("point_load_stress", F_wh=1e4, z=-0.5, r=r, nu_F=nu).value
        assert (s * 2 * np.pi * r * dr).sum() == pytest.approx(1e4, rel=1e-4)


def test_deep_stress_depends_on_the_load(universe):
    """The same wheel load on twice the area: half the stress at the surface, almost no difference in the subsoil."""
    s = lambda area, z: universe.evaluate("circular_load_stress", sigma_0=4e4 / area, A_wh=area, z=z).value
    assert s(0.5, 0) == pytest.approx(s(0.25, 0) / 2)
    assert s(0.5, -1.5) / s(0.25, -1.5) > 0.9


def test_compaction_follows_the_lines_of_osullivan(universe):
    """Continuous, never looser than before, and equal to the lines built one by one (the order in the R package soilphysics)."""
    N, lam, kap, kap2, m, v0 = 1.9392, 0.06037, 0.00608, 0.01916, 1.3, 2.67 / 1.55
    x = np.linspace(0, 7, 701)
    x1 = (N - lam * m - v0) / (lam - kap)
    n2 = v0 - kap * x1 + kap2 * x1
    x2 = (N - n2) / (lam - kap2)
    v = np.where(x <= x1, v0, np.where(x <= x2, n2 - kap2 * x + kap * x, N - lam * x + kap * x))
    ours = universe.evaluate("critical_state_compaction", sigma_m=1e3 * np.exp(x), rho_s="2.67 g cm-3", rho_b0="1.55 g cm-3",
                             N_cl=N, lambda_cl=lam, kappa_cl=kap, kappa_y=kap2, m_y=m).value
    assert np.allclose(ours, 2670 / v) and np.all(np.diff(ours) >= -1e-9) and 0 < x1 < x2 < 7


def test_inflection_point_of_the_retention_curve(universe):
    """Position and slope of the curve against ln suction, found numerically."""
    p = dict(alpha_vg="0.03 cm-1", n_vg=1.5, m_vg=1 / 3)
    u = np.linspace(np.log(0.01), np.log(100), 40001)
    theta = 0.05 + 0.43 * universe.evaluate("vg_retention", h=-np.exp(u), **p).value
    slope = np.gradient(theta, u)
    k = slope.argmin()
    h = universe.evaluate("inflection_head", alpha_vg=p["alpha_vg"], n_vg=1.5, m_vg=1 / 3).value
    assert h == pytest.approx(-np.exp(u[k]), rel=1e-3)
    assert universe.evaluate("inflection_water_content", theta_r=0.05, theta_s=0.48, m_vg=1 / 3).value == pytest.approx(theta[k], abs=1e-4)
    assert universe.evaluate("s_index", n_vg=1.5, m_vg=1 / 3, theta_gs=0.48, theta_gr=0.05).value == pytest.approx(-slope[k], rel=1e-5)


def test_compaction_narrows_the_limiting_water_range(universe):
    """From soil properties to the limiting water range. It falls to zero in dense soil."""
    soil = dict(f_clay=0.25, f_oc=0.02)
    resistance = universe["dasilva_kay_resistance"]
    result = []
    for rho in (1100, 1300, 1500, 1700):
        at = lambda psi: universe.evaluate("dasilva_kay_retention", rho_b=rho, psi_p=psi, **soil).value
        theta = np.linspace(0.05, 0.6, 5501)
        q = universe.evaluate("dasilva_kay_resistance", rho_b=rho, theta=theta, **soil).value
        result.append(universe.evaluate("least_limiting_water_range", theta_fc=at("-10 kPa"), theta_1500=at("-1500 kPa"),
                                        phi=1 - rho / 2650, theta_pr=theta[q <= 2e6][0]).value)
    assert resistance.inverse and 0.1 < result[0] < 0.25 and result == sorted(result, reverse=True) and result[-1] == 0


def test_limiting_water_range_of_da_silva_and_kay(universe):
    """Figure 7 of da Silva and Kay (1997): 36% clay, 2.3% carbon. Aeration limits above 1.25 g cm-3, resistance above 1.29, and the range closes near 1.5."""
    soil = dict(f_clay=0.36, f_oc=0.023)
    rho = np.linspace(1150, 1600, 4501)
    fc = universe.evaluate("dasilva_kay_retention", rho_b=rho, psi_p="-0.01 MPa", **soil).value
    wp = universe.evaluate("dasilva_kay_retention", rho_b=rho, psi_p="-1.5 MPa", **soil).value
    sr = universe["dasilva_kay_resistance"].function("theta")(Q_pr=2e6, rho_b=rho, **soil)
    afp = 1 - rho / 2650 - 0.1
    first = lambda wanted: rho[wanted][0]
    assert first(afp < fc) == pytest.approx(1250, abs=15)
    assert first(sr > wp) == pytest.approx(1290, abs=15)
    assert first(sr > afp) == pytest.approx(1500, abs=15)


def test_tire_model_carries_the_wheel_load(universe):
    """The example of Keller (2005): tire 800/60-38 with 81.6 kN at 90 kPa. The exponent of 1.4 reproduces the load, and the stress in the soil is that of Figure 10a.
    The text gives 1.4 for 220 kPa and 1.0 for 90 kPa; the load shows that they are interchanged."""
    tire, step = dict(w_tr=0.8, d_tr=1.9252), 0.01
    x, y = np.meshgrid(np.arange(-0.6, 0.6, step) + step / 2, np.arange(-0.4, 0.4, step) + step / 2)
    given = dict(P_rec="200 kPa", P_tr="90 kPa")
    l = universe.evaluate("tire_contact_length", d_tr=tire["d_tr"], **given).value
    top = universe.evaluate("tire_maximum_stress", F_wh="81.6 kN", **given).value
    assert l == pytest.approx(1.01, abs=0.006)
    stress = universe.evaluate("tire_stress_distribution", sigma_mx=top, x=x, y=y, l_wh=l, a_st=1.4, **tire).value
    assert stress.max() <= top and stress.max() == pytest.approx(top, rel=0.03)
    assert stress.sum() * step**2 == pytest.approx(81.6e3, rel=0.01)
    area = universe.evaluate("tire_contact_area", l_wh=l, **tire).value
    assert (stress > 0).sum() * step**2 == pytest.approx(area, rel=0.01)
    assert area == pytest.approx(universe.evaluate("tire_contact_area_diserens", P_tr="90 kPa", F_wh="81.6 kN", **tire).value, rel=0.12)
    for depth, tire_model, uniform in ((0.5, 120e3, 85e3), (1.0, 52e3, 44e3)):     # read from Figure 10a
        below = universe.evaluate("point_load_stress", F_wh=stress * step**2, z=-depth, r=np.hypot(x, y)).value.sum()
        circle = universe.evaluate("circular_load_stress", sigma_0="90 kPa", A_wh=81.6 / 90, z=-depth).value
        print(depth, below, circle)
        assert below == pytest.approx(tire_model, rel=0.1) and circle == pytest.approx(uniform, rel=0.1)
