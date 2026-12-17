"""Soil evaporation efficiency, against an independent energy balance and Darcy's law in water films."""
import numpy as np
import pytest
from scipy.integrate import trapezoid
from scipy.optimize import brentq

SIGMA, RHO, CP, GAMMA = 5.670374419e-8, 1.2, 1005.0, 66.0


def value(universe, *args, **given):
    return float(universe.evaluate(*args, **given).value)


def e_sat(t):
    return 611*np.exp(17.27*(t - 273.2)/(t - 35.9))


def slope(t):
    return (e_sat(t + 1e-3) - e_sat(t - 1e-3))/2e-3


WEATHER = dict(sun=700.0, sky=330.0, air=298.0, e_a=1200.0, r_a=70.0, c_g=0.3, eps=0.97)


def surface(r_s, w=WEATHER):
    """Temperature of the surface (K) and latent heat flux (W/m2) that close the energy balance."""
    def latent(t):
        return RHO*CP/GAMMA*(e_sat(t) - w["e_a"])/(r_s + w["r_a"])

    def error(t):
        net = 0.8*w["sun"] + w["eps"]*(w["sky"] - SIGMA*t**4)
        return (1 - w["c_g"])*net - RHO*CP*(t - w["air"])/w["r_a"] - latent(t)

    t = brentq(error, 250, 380, xtol=1e-10)
    return t, latent(t)


def test_parameters_give_the_requested_half_point_and_slope(universe):
    w, half, m = WEATHER, 0.2, 8.0
    t_wet, le_wet = surface(0)
    r_half = brentq(lambda r: surface(r)[1]/le_wet - 0.5, 1, 1e5, xtol=1e-9)
    t_half = surface(r_half)[0]
    known = dict(e_50=e_sat(t_half), e_a=w["e_a"], r_a50=w["r_a"])
    r_s50 = value(universe, "soil_resistance_half", e_wt=e_sat(t_wet), r_awt=w["r_a"], **known)
    assert r_s50 == pytest.approx(r_half, rel=1e-6)
    f = value(universe, "surface_cooling_by_wetting", r_s50=r_s50, gamma_p=GAMMA, s_e50=slope(t_half), rho_a=RHO, c_p=CP,
              eps_sf=w["eps"], C_Gr=w["c_g"], T_50=t_half, **known)
    scale = value(universe, "soil_resistance_efolding", r_s50=r_s50, f_T50=f, s_e50=slope(t_half), m_50=m, e_wt=e_sat(t_wet), r_awt=w["r_a"], **known)
    dry = value(universe, "soil_resistance_dry", r_s50=r_s50, theta_50=half, theta_ef=scale)

    def efficiency(theta):
        return surface(value(universe, "soil_resistance_exponential", r_0ss=dry, theta=theta, theta_ef=scale))[1]/le_wet

    assert efficiency(half) == pytest.approx(0.5, rel=1e-6)
    assert (efficiency(half + 1e-4) - efficiency(half - 1e-4))/2e-4 == pytest.approx(m, rel=1e-4)
    # The curve without the energy balance stays close to the full model.
    for theta in np.linspace(0.02, 0.4, 20):
        assert value(universe, "evaporation_efficiency_logistic", theta=theta, theta_50=half, m_50=m) == pytest.approx(efficiency(theta), abs=0.05)


def test_mean_temperature_is_a_fair_first_guess():
    t_wet, le_wet = surface(0)
    t_dry = surface(1e12)[0]
    r_half = brentq(lambda r: surface(r)[1]/le_wet - 0.5, 1, 1e5)
    assert surface(r_half)[0] == pytest.approx((t_wet + t_dry)/2, abs=1.5)


def test_logistic_is_the_exponential_resistance(universe):
    """With theta_ef = 1/(4 m) and the surface resistance equal to r_a at half of the potential rate."""
    for theta in (0.05, 0.15, 0.22, 0.30):
        r_s = value(universe, "soil_resistance_exponential", r_0ss=60*np.exp(0.18*32), theta=theta, theta_ef=1/32)
        expected = value(universe, "evaporation_efficiency_resistance", r_a=60, r_s=r_s)
        assert value(universe, "evaporation_efficiency_logistic", theta=theta, theta_50=0.18, m_50=8) == pytest.approx(expected)


def test_fao_on_the_axis_of_water_content(universe):
    for depletion in (2, 9, 15, 26):
        layer = {"TEW": 0.026, "REW": 0.009}
        old = value(universe, "evaporation_reduction", D_ev=depletion/1000, **layer)
        new = value(universe, "evaporation_reduction_moisture", theta=0.32 - depletion/100, theta_fc=0.32, Z_e=0.1, **layer)
        assert new == pytest.approx(old, abs=1e-9)


def test_film_flow_from_darcy(universe):
    """K*dh/dz with a film thickness of (h)**(-1/3) and K proportional to the water content times the thickness squared."""
    h_c, h_0, h_m, depth = -1000.0, -63000.0, -20000.0, 5e-3

    def water(h):
        return 0.05*(1 - np.log(h/h_c)/np.log(h_0/h_c))

    def flux(h):
        film = (-h)**(-1/3)
        dh_dtheta = 1e-3*abs(h)/(abs(water(h*(1 + 5e-4)) - water(h*(1 - 5e-4))))
        return water(h)*film**2*dh_dtheta*(water(h) - water(h_m))/depth

    dry = value(universe, "film_saturation", h=h_m, h_s2=h_c, h_oz=h_0)
    for h in (-1200.0, -3000.0, -9000.0, -18000.0):
        wet = value(universe, "film_saturation", h=h, h_s2=h_c, h_oz=h_0)
        efficiency = value(universe, "evaporation_efficiency_film", h=h, h_s2=h_c, S_fw=wet, S_fa=dry)
        assert efficiency == pytest.approx(flux(h)/flux(h_c), rel=1e-5)
        humid = {k: float(np.exp(0.01801528*9.80665*x/8.314462618/293.15)) for k, x in dict(h_r=h, h_rs2=h_c, h_rad=h_m, h_roz=h_0).items()}
        assert value(universe, "evaporation_efficiency_humidity", **humid) == pytest.approx(efficiency, rel=1e-6)


@pytest.mark.parametrize("n", [1.2, 1.56, 2.68])
def test_capacitor_from_the_tangent_of_the_retention_curve(universe, n):
    """Draw the tangent numerically; its ends give the critical head, the air entry, and the gravity length."""
    alpha, m, limits = 2.0, 1 - 1/n, dict(theta_r=0.05, theta_s=0.45)

    def se(h):
        return value(universe, "vg_retention", h=h, alpha_vg=alpha, n_vg=n, m_vg=m)

    def steepness(x):
        return (se(-np.exp(x)*(1 - 1e-4)) - se(-np.exp(x)*(1 + 1e-4)))/(2e-4*np.exp(x))

    grid = np.linspace(np.log(1e-3), np.log(50), 4001)
    x = grid[np.argmax([steepness(g) for g in grid])]
    end = -np.exp(x) - se(-np.exp(x))/steepness(x)
    start = -np.exp(x) + (1 - se(-np.exp(x)))/steepness(x)
    h_crt = value(universe, "critical_evaporation_head", alpha_vg=alpha, m_vg=m)
    h_tan = value(universe, "tangent_air_entry_head", alpha_vg=alpha, m_vg=m)
    assert (h_crt, h_tan) == (pytest.approx(end, rel=1e-3), pytest.approx(start, abs=1e-3*abs(end)))
    assert h_tan - h_crt == pytest.approx(value(universe, "evaporation_gravity_length", n_vg=n, alpha_vg=alpha))
    theta = value(universe, "critical_evaporation_moisture", m_vg=m, **limits)
    assert theta == pytest.approx(0.05 + 0.4*se(h_crt))
    conductivity = value(universe, "vg_mualem", K_s=1.0, Se=se(h_crt), m_vg=m, l_vg=0.5) if "l_vg" in universe["vg_mualem"].inputs else float(
        universe.compute("K", h=h_crt, K_s=1.0, alpha_vg=alpha, n_vg=n, **limits).value)
    assert value(universe, "evaporation_effective_conductivity", K_s=1.0, theta_cr=theta, m_vg=m, **limits) == pytest.approx(4*conductivity)


def test_capacitor_of_the_lysimeter_in_nevada(universe):
    """Lehmann et al. (2019): 0.57 m and 0.13, from the soil properties alone."""
    soil = dict(theta_r=0.07, theta_s=0.292, alpha_vg="1.57 m-1", n_vg=2.57, K_s="0.48 m d-1")
    assert universe.compute("L_C", E_0="5.5 mm d-1", **soil).value == pytest.approx(0.57, abs=0.005)
    assert universe.compute("theta_cr", **soil).value == pytest.approx(0.13, abs=0.005)


def test_vaporization_plane_recedes_by_diffusion(universe):
    """Step the front down with a flux that is inverse to its depth."""
    day, change, depth, rate = 86400.0, 0.12, 0.01, 1e-3/86400
    z, lost, step = depth, 0.0, day/2000
    for _ in range(20*2000):
        flux = rate*depth/z
        lost += flux*step
        z += flux*step/change
    assert value(universe, "stage2_evaporation_plane", Dtheta_vp=change, z_vp0=depth, E_20=rate, t=20*day) == pytest.approx(lost, rel=1e-3)


def test_leakage_empties_the_excess_at_a_decreasing_rate(universe):
    known = dict(L_C=0.3, theta_c0=0.30, theta_cr=0.20, K_cp0=1e-2/86400)
    assert value(universe, "capacitor_leakage", t=1.0, **known) == pytest.approx(1e-2/86400, rel=1e-4)
    assert value(universe, "capacitor_leakage", t=1e9, **known) == pytest.approx(0.03)


def test_daily_steps_follow_the_two_stages(universe):
    """Ritchie's daily account, with a constant demand, stays near the continuous curve."""
    day, demand, limit, c = 86400.0, 5e-3/86400, 9e-3, 4.04e-3/np.sqrt(86400)
    first = second = total = 0.0
    for n in range(1, 31):
        loss = value(universe, "ritchie_daily_evaporation", E_0=demand, E_s1=first, E_s2=second, REW=limit, C_E=c)
        assert 0 < loss <= demand*day*(1 + 1e-12)
        if first + demand*day <= limit:
            first += loss
        elif first < limit:
            first, second = limit, 0.6*(first + demand*day - limit)
            assert first + second == pytest.approx(total + loss)
        else:
            second += loss
        total += loss
        assert total == pytest.approx(value(universe, "two_stage_evaporation", E_0=demand, REW=limit, C_E=c, t=n*day), abs=2.5e-3)


@pytest.mark.parametrize("wet, dry, factor, power", [(0.202, 0.031, 0.0951, 27.205), (0.389, 0.058, 0.0684, 15.062)])
def test_mean_diffusivity_gives_the_desorptivity(universe, wet, dry, factor, power):
    """Solve the similarity form of nonlinear diffusion for two soils of Suleiman and Ritchie (2003)."""
    from scipy.integrate import quad, solve_ivp

    def d(theta):
        return factor*np.exp(power*theta)                  # cm2/d

    def far(flux):                                         # phi = x/sqrt(t), y = [theta, D dtheta/dphi]
        run = solve_ivp(lambda phi, y: [y[1]/d(y[0]), -phi/2*y[1]/d(y[0])], (0, 60), [dry, flux], rtol=1e-9, atol=1e-12, method="LSODA")
        return run.y[0, -1] - wet

    flux = brentq(far, 1e-4, 0.35)
    mean = 1.85/(wet - dry)**1.85*quad(lambda x: d(x)*(wet - x)**0.85, dry, wet)[0]
    got = value(universe, "desorptivity_mean_diffusivity", theta_i=wet, theta_dd=dry, D_wb=mean*1e-4/86400)
    assert got*100*np.sqrt(86400) == pytest.approx(2*flux, rel=0.02)
    assert value(universe, "stage2_coefficient_field_capacity", theta_fc=wet) == pytest.approx(got, rel=0.05)


def test_layers_dry_with_the_square_root_of_time(universe):
    """The capacity model of Suleiman and Ritchie returns its own coefficient after some weeks, and less on the first day."""
    wet, depth = 0.263, np.arange(1, 101)/100
    a, b = (value(universe, i, theta_fc=wet) for i in ("stage2_layer_factor", "stage2_layer_exponent"))
    c = value(universe, "stage2_coefficient_field_capacity", theta_fc=wet)
    share, theta, lost = universe.evaluate("stage2_layer_fraction", a_sc=a, b_sc=b, z_lm=depth).value, np.full(100, wet), []
    for _ in range(36):
        change = universe.evaluate("stage2_layer_drying", C_sc=share, theta_i=theta, theta_dd=0.0).value
        theta = theta - change
        lost.append(0.01*change.sum())
    assert sum(lost) == pytest.approx(c*np.sqrt(36*86400), rel=0.05)
    assert 0.7 < lost[0]/(c*np.sqrt(86400)) < 0.85


def test_transpiration_from_radiation_without_a_crop_coefficient(universe):
    """Sinclair and Ghanem (2020): a closed turf canopy, C4, RUE 2 g/MJ, gives about 3.3 mm/d at a deficit of 1.5 kPa."""
    got = universe.compute("T_a", I_par="10 MJ m-2 d-1", LAI=8, k_cn=0.7, e_ru="2 g MJ-1", k_wd="9 Pa", D_vd="1.5 kPa", rho_w=1000)
    assert got.to("mm d-1").value == pytest.approx(10*(1 - np.exp(-5.6))*2*1500/9/1000)
    assert [s["equation"] for s in got.steps] == ["canopy_intercepted_par", "crop_growth_radiation", "tanner_sinclair"]


def test_efficiency_coefficient_from_leaf_exchange(universe):
    """The canopy coefficient is the leaf water use efficiency in mass, times the deficit, the conversion to biomass, and the share of sunlit leaves."""
    leaf = value(universe, "leaf_water_use_efficiency", c_dr=0.3, p_CO2=40, e_l=2500, e_a=1000)
    crop = value(universe, "transpiration_efficiency_coefficient", b_cv=0.75, c_dr=0.3, p_CO2=40, L_sun=1.4, L_tr=2.2)
    assert crop == pytest.approx(leaf*44.01/18.015*1500*1.6/1.5*0.68*0.75*1.4/2.2)


def test_wilcox_rate_drains_along_the_power_law(universe):
    """Step the Wilcox rate through time; the water follows W = a T^b of Richards et al. (1956)."""
    a, b, day = 0.729, -0.05857, 86400.0                  # Ulysses silt loam, 1.83 m
    water, t, step = a, day, day/200
    for _ in range(200*30):
        rate = value(universe, "wilcox_drainage", a_Wd=a, b_Wd=b, W=water)
        half = water - rate*step/2
        water -= value(universe, "wilcox_drainage", a_Wd=a, b_Wd=b, W=half)*step
        t += step
    assert water == pytest.approx(value(universe, "profile_drainage_curve", a_Wd=a, b_Wd=b, t=t), rel=1e-5)


def test_unit_gradient_drainage_gives_the_wilcox_power_law(universe):
    """Water of a profile drained by campbell_drainage falls as t**(-1/(2 b_c + 2)), the straight log-log line of Richards et al. (1956)."""
    b_c, theta_s, K_s, depth = 5.0, 0.45, 1e-6, 1.8
    z = -depth*np.linspace(1, 0, 4001)[:-1]**1
    def water(t):
        theta = universe.evaluate("campbell_drainage", z=z, t=t, b_c=b_c, theta_s=theta_s, K_s=K_s).value
        return trapezoid(np.broadcast_to(theta, z.shape), z)
    t1, t2 = 5*86400.0, 40*86400.0
    slope = np.log(water(t2)/water(t1))/np.log(t2/t1)
    assert slope == pytest.approx(-1/(2*b_c + 2), rel=1e-3)
