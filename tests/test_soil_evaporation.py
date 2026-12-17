"""Soil evaporation efficiency, against an independent energy balance and Darcy's law in water films."""
import numpy as np
import pytest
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
