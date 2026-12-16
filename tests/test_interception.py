"""Raindrops, droplets on leaves, and canopy interception, against independent numerical solutions."""
import numpy as np
import pytest
from scipy.integrate import quad, solve_ivp

G = 9.80665


def value(universe, *args, **given):
    return float(universe.evaluate(*args, **given).value)


def test_half_of_the_rain_water_is_in_larger_drops(universe):
    slope = value(universe, "raindrop_slope", r_r="25 mm h-1")
    median = value(universe, "raindrop_median_diameter", Lambda_dp=slope)

    def water(x):                                                   # x = slope*D
        return x**3*value(universe, "raindrop_size_distribution", D_dp=x/slope, Lambda_dp=slope)

    assert quad(water, 0, median*slope)[0]/quad(water, 0, 60)[0] == pytest.approx(0.5, abs=0.001)


@pytest.mark.parametrize("height", [0.1, 1, 5, 20])
def test_fall_with_drag(universe, height):
    v_t = value(universe, "raindrop_terminal_velocity", D_dp="5 mm")
    hit = lambda t, y: y[0] - height
    hit.terminal = True
    fall = solve_ivp(lambda t, y: [y[1], G*(1 - (y[1]/v_t)**2)], (0, 60), [0, 0], events=hit, rtol=1e-9, atol=1e-12)
    assert value(universe, "drop_fall_velocity", v_t=v_t, h_fl=height) == pytest.approx(fall.y[1, -1], rel=1e-6)


def test_largest_droplet_is_about_to_slide(universe):
    """The force on the largest droplet, from its own contact radius, gives back the inclination of the leaf."""
    water = {"sigma_w": 0.0728, "rho_w": 998.2}
    for advancing, receding, slope in [(110, 85, 80), (80, 40, 45), (150, 120, 20)]:
        angles = {"gamma_ad": np.radians(advancing), "gamma_re": np.radians(receding)}
        volume = value(universe, "largest_retained_droplet", alpha_lf=np.radians(slope), **angles, **water)
        radius = value(universe, "droplet_volume_angle", "a_dp", V_dp=volume, gamma_d=np.radians((advancing + receding)/2))
        force = value(universe, "droplet_retention_force", sigma_w=0.0728, w_dp=2*radius, **angles)
        assert np.degrees(value(universe, "droplet_sliding_angle", F_dp=force, rho_w=998.2, V_dp=volume)) == pytest.approx(slope)


def test_spherical_cap(universe):
    """Both volumes against the sum of thin disks, below and above 90 degrees."""
    for angle in np.radians([20, 60, 120, 160]):
        a = 1e-3
        h = value(universe, "contact_angle_from_height", "h_dp", a_dp=a, gamma_d=angle)
        r = a/np.sin(angle)                                         # radius of the sphere, whose center is at h - r
        disks = quad(lambda y: np.pi*(r**2 - (y - h + r)**2), 0, h, epsabs=0)[0]
        assert value(universe, "droplet_volume_angle", a_dp=a, gamma_d=angle) == pytest.approx(disks)
        assert value(universe, "droplet_volume_height", a_dp=a, h_dp=h) == pytest.approx(disks)


def test_flat_droplet_evaporates_like_a_wet_patch(universe):
    a, angle = 1e-3, np.radians(0.5)
    capacitance = value(universe, "droplet_capacitance", gamma_d=angle)
    droplet = value(universe, "droplet_vapor_conductance", D_va=2.5e-5, a_dp=a, gamma_d=angle, C_lr=capacitance, f_vt=1)
    patch = value(universe, "wet_patch_conductance", D_va=2.5e-5, A_wp=np.pi*a**2, f_vt=1)
    assert droplet == pytest.approx(patch, rel=0.003)


@pytest.mark.parametrize("rain", [0.5e-3, 2e-3, 15e-3])
def test_gash_is_the_integral_of_the_canopy_water_balance(universe, rain):
    """Fill the canopy step by step. All water that is not drained evaporates, during the storm or after it."""
    rate, evaporation, storage, cover = 3e-3, 0.4e-3, 1e-3, 0.7       # m/h and m, per area of cover
    step = rain/rate/200000
    water = lost = 0.0
    for _ in range(200000):
        out = evaporation*min(1, water/storage)*step
        lost += out
        water = min(storage, water + rate*step - out)                # the excess drips
    saturation = value(universe, "canopy_saturation_rain", r_r=rate/3600, S_cv=storage, E_cs=evaporation/3600)
    gash = value(universe, "gash_interception", f_cv=cover, P_r=rain, P_cs=saturation, E_cs=evaporation/3600, r_r=rate/3600)
    assert gash == pytest.approx(cover*(lost + water), rel=1e-4)
