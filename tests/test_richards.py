"""The Richards solver against exact solutions and published benchmarks."""
import numpy as np
import pytest

from soiluniverse import UniverseError
from soiluniverse.richards import SoilModel, solve, sorptivity

LINEAR = {"alpha_G": 4.0, "theta_r": 0.05, "theta_s": 0.45, "K_s": 3e-6}


@pytest.fixture
def linear(universe):
    return SoilModel(universe, "gardner_retention", "gardner_exponential", LINEAR)


@pytest.fixture
def loam(universe):
    return SoilModel(universe, "vg_retention", "vg_mualem", universe.soil("carsel_parrish_1988", "loam"))


def test_hydrostatic_profile_does_not_move(loam):
    z = np.linspace(-1, 0, 51)
    run = solve(loam, 1.0, 51, -1.0 - z, 5 * 86400, top=("flux", 0.0), bottom=("head", 0.0))
    assert np.allclose(run.h[-1], -1.0 - z, atol=1e-5)
    assert abs(run.drainage[-1]) < 1e-7


def test_unit_gradient(loam):
    """Uniform head drains at K(h): the cheapest test of the sign of gravity."""
    rate = float(loam.K(-0.5))
    run = solve(loam, 1.0, 51, -0.5, 86400, top=("flux", rate), bottom="free_drainage")
    assert np.allclose(run.h[-1], -0.5, atol=1e-6)
    assert run.drainage[-1] == pytest.approx(rate * 86400, rel=1e-6)


def test_exact_transient_solution(universe, linear):
    times = np.array([0.5, 1, 2]) * 86400
    run = solve(linear, 6.0, 1201, -6.0, times[-1], top=("head", 0.0), times=times, dt_max=120)
    for t, theta in zip(times, run.theta):
        exact = universe.evaluate("linear_infiltration", z=run.z, t=t, **LINEAR).value
        assert np.max(np.abs((theta - 0.05) / 0.4 - exact)) < 4e-3
    assert run.balance_error < 1e-5


def test_convergence(universe, linear):
    """Halving the grid spacing and time step reduces the error."""
    errors = []
    for nodes, dt in ((101, 1200), (201, 600), (401, 300)):
        run = solve(linear, 4.0, nodes, -6.0, 86400, top=("head", 0.0), dt_max=dt)
        exact = universe.evaluate("linear_infiltration", z=run.z, t=86400.0, **LINEAR).value
        errors.append(np.sqrt(np.mean(((run.theta[-1] - 0.05) / 0.4 - exact) ** 2)))
    assert errors[0] > 1.6 * errors[1] > 1.6 ** 2 * errors[2]


def test_steady_evaporation_profile(universe, linear):
    q = 2e-9                                                    # upward
    z = np.linspace(-1, 0, 101)
    run = solve(linear, 1.0, 101, -1.0 - z, 400 * 86400, top=("flux", -q), bottom=("head", 0.0))
    exact = universe.evaluate("gardner_steady_profile", z_w=z + 1.0, q=q, K_s=3e-6, alpha_G=4.0).value
    assert np.allclose(run.h[-1], exact, atol=2e-3)


def test_celia_haverkamp_sand(universe):
    """Celia et al. (1990), first problem: 40 cm of sand, 360 s, theta from 0.10 to 0.267."""
    sand = SoilModel(universe, "haverkamp_retention", "haverkamp_conductivity", {
        "theta_s": 0.287, "theta_r": 0.075, "h_A": (1.611e6 ** (1 / 3.96), "cm"), "beta_h": 3.96,
        "K_s": "0.00944 cm s-1", "h_B": (1.175e6 ** (1 / 4.74), "cm"), "gamma_h": 4.74})
    coarse = solve(sand, 0.4, 41, -0.615, 360, top=("head", -0.207), bottom=("head", -0.615), dt_max=1)
    fine = solve(sand, 0.4, 321, -0.615, 360, top=("head", -0.207), bottom=("head", -0.615), dt_max=0.5)
    assert coarse.theta[0][0] == pytest.approx(0.10, abs=0.001)
    assert coarse.theta[0][-1] == pytest.approx(0.267, abs=0.001)
    assert coarse.balance_error < 1e-4
    middle = lambda run: np.interp(-0.4, run.h[0], run.z)       # noqa: E731  depth of the front
    assert middle(coarse) == pytest.approx(middle(fine), abs=0.005)


def test_celia_van_genuchten(universe):
    """Celia et al. (1990), second problem: New Mexico soil, 1 day, front near 0.5 m on a fine grid."""
    soil = SoilModel(universe, "vg_retention", "vg_mualem", {
        "alpha_vg": "0.0335 cm-1", "n_vg": 2, "theta_s": 0.368, "theta_r": 0.102, "K_s": "0.00922 cm s-1"})
    run = solve(soil, 1.0, 401, -10.0, 86400, top=("head", -0.75), bottom=("head", -10.0), dt_max=120)
    assert run.balance_error < 1e-4
    front = -np.interp(-5.0, run.h[0], run.z)
    assert 0.4 < front < 0.6


def test_early_infiltration_gives_the_sorptivity(loam):
    S = sorptivity(loam, -10.0)
    t = 20.0
    run = solve(loam, 0.1, 2001, -10.0, t, top=("head", 0.0), dt_first=1e-4, dt_max=0.05)
    assert run.infiltration[-1] / np.sqrt(t) == pytest.approx(S, rel=0.03)


def test_sorptivity_of_a_linear_soil(linear):
    """For constant diffusivity Parlange's integral is exactly dtheta sqrt(3D/2)."""
    D = 3e-6 / 4.0 / 0.4
    assert sorptivity(linear, -10.0) == pytest.approx(0.4 * np.sqrt(1.5 * D), rel=1e-6)


def test_partly_saturated_column(loam):
    """A water table inside the column: hydrostatic at rest, with positive heads below it."""
    z = np.linspace(-1, 0, 51)
    start = -0.5 - z
    run = solve(loam, 1.0, 51, start, 86400, top=("flux", 0.0), bottom=("head", 0.5))
    assert np.allclose(run.h[-1], start, atol=1e-5)
    assert np.allclose(run.theta[-1][z < -0.5], 0.43)


def test_root_uptake_closes_the_balance(loam):
    run = solve(loam, 1.0, 51, -1.0, 86400, top=("flux", 0.0), sink=lambda z, h, t: 5e-8 * np.exp(z / 0.25))
    assert run.uptake[-1] > 0 and run.balance_error < 1e-4


def test_models_are_not_mixed(universe):
    with pytest.raises(UniverseError, match="MIXED_MODELS"):
        SoilModel(universe, "vg_retention", "bc_mualem", {})


@pytest.mark.parametrize("texture, wetting", [("silt loam", 0.0339), ("clay loam", 0.0185), ("clay", None)])
def test_steep_conductivity_at_saturation(universe, texture, wetting):
    """Ponding on soils with n < 2 used to stall. Reference depths come from runs with time steps of at most 10 s."""
    soil = SoilModel(universe, "vg_retention", "vg_mualem", universe.soil("carsel_parrish_1988", texture))
    run = solve(soil, depth=1.0, nodes=101, initial=-1.0, duration=6 * 3600, top=("head", 0.0))
    assert run.steps < 3000 and run.balance_error < 1e-3
    if wetting:
        assert run.infiltration[-1] == pytest.approx(wetting, rel=0.03)


def test_wrong_use_is_refused(universe):
    soil = universe.soil("carsel_parrish_1988", "loam")
    for wrong, records in ((soil, ("vg_retention", "vg_burdine")), ({**soil, "m_vg": 0.9}, ("vg_retention", "vg_mualem")),
                           ({**soil, "theta_r": 0.5}, ("vg_retention", "vg_mualem"))):
        with pytest.raises(UniverseError):
            SoilModel(universe, *records, wrong)
    model = SoilModel(universe, "vg_retention", "vg_mualem", soil)
    for times in ([7200, 3600], [3600, 90000]):
        with pytest.raises(UniverseError):
            solve(model, 1.0, 51, -1.0, 7200, ("head", 0.0), times=times)


def test_grid_error_is_as_documented(universe):
    """The help text of solve() gives the size of the error of a coarse grid."""
    model = SoilModel(universe, "vg_retention", "vg_mualem", universe.soil("carsel_parrish_1988", "loam"))
    coarse, fine = (solve(model, 1.0, n, -10.0, 21600, ("head", 0.0), times=[300, 21600]).infiltration for n in (101, 801))
    assert coarse[0] / fine[0] == pytest.approx(1.37, abs=0.03) and coarse[1] / fine[1] == pytest.approx(1.03, abs=0.01)
