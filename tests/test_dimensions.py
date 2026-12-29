"""Benchmarks: the exact solutions satisfy the field equations they are meant to test, in one, two, and three dimensions."""
from pathlib import Path

import numpy as np
import pytest
import yaml

import soiluniverse

U = soiluniverse.load()
BENCHMARKS = yaml.safe_load((Path(__file__).parent / "benchmarks.yaml").read_text(encoding="utf-8"))


def points(box, n=40, seed=1):
    rng = np.random.default_rng(seed)
    return {k: rng.uniform(low + 0.05 * (high - low), high - 0.05 * (high - low), n) for k, (low, high) in box.items()}


def derivative(f, at, axis, step):
    up, down = dict(at), dict(at)
    up[axis], down[axis] = at[axis] + step, at[axis] - step
    return (f(**up) - f(**down)) / (2 * step)


def size(*terms):
    return np.max(np.abs(terms), axis=0)


@pytest.mark.parametrize("name", BENCHMARKS)
def test_benchmark_is_complete(name):
    b = BENCHMARKS[name]
    assert b["exact"] in U[b["solves"]].record["solutions"]
    assert U[b["solves"]].is_field and all(c in U.equations for c in b.get("closures", []))
    assert np.isfinite(U.evaluate(b["exact"], **b["given"], **points(b["box"])).value).all()


@pytest.mark.parametrize("name", ["water_1d_transient", "water_2d_steady", "water_3d_transient"])
def test_water_solutions_satisfy_richards(name):
    b = BENCHMARKS[name]
    given = {k: U.quantity(k, v) for k, v in b["given"].items()}
    exact = U[b["exact"]].function()
    soil = {k: given[k] for k in ("K_s", "alpha_G")}

    def h(**at):
        value = exact(**at, **given)
        return np.log(value) / given["alpha_G"] if U[b["exact"]].output == "Se" else value

    def flux(axis):
        def q(**at):
            K = U.evaluate("gardner_exponential", h=h(**at), **soil).value
            return -K * (derivative(h, at, axis, 1e-4) + (axis == "z"))
        return q

    at = points(b["box"])
    terms = [derivative(flux(axis), at, axis, 1e-3) for axis in b["box"] if axis != "t"]
    if "t" in b["box"]:
        def theta(**at):
            return U.compute("theta", h=h(**at), alpha_G=given["alpha_G"], theta_s=given["theta_s"], theta_r=given["theta_r"],
                             using="gardner_retention").value
        terms.append(derivative(theta, at, "t", 1.0))
        assert np.abs(terms[-1]).max() > 1e-7, "the problem must be transient"
    assert np.max(np.abs(sum(terms))) < 1e-3 * np.median(size(*terms))


@pytest.mark.parametrize("name", ["heat_1d_periodic", "heat_2d_transient", "heat_3d_transient"])
def test_heat_solutions_satisfy_the_heat_equation(name):
    b = BENCHMARKS[name]
    given = {k: U.quantity(k, v) for k, v in b["given"].items()}

    def T(**at):
        return U.evaluate(b["exact"], **at, **given).value

    at = points(b["box"])
    terms = [given["C_T"] * derivative(T, at, "t", 0.1), 1000 * 4182 * given["q"] * derivative(T, at, "z", 1e-4)]
    for axis in b["box"]:
        if axis != "t":
            terms.append(-given["lambda_T"] * derivative(lambda axis=axis, **a: derivative(T, a, axis, 1e-4), at, axis, 1e-4))
    assert np.max(np.abs(sum(terms)) / size(*terms)) < 1e-2


@pytest.mark.parametrize("name", [n for n in BENCHMARKS if n.startswith(("gas", "solute"))])
def test_gas_and_solute_solutions_satisfy_their_equations(name):
    b = BENCHMARKS[name]
    given = {k: U.quantity(k, v) for k, v in b["given"].items()}
    p = {"v": 0.0, "mu_s": 0.0, "k_g1": 0.0, **given}
    gas = name.startswith("gas")
    storage, along, across, loss = ((p["eps_g"], p["D_g"], p["D_g"], p["k_g1"]) if gas else
                                    (p["R_f"], p["D_h"], p.get("D_hT"), p["mu_s"]))
    f = U[b["exact"]].function()

    def c(**at):
        return f(**at, **given)

    at = points(b["box"])
    terms = [storage * derivative(c, at, "t", 10.0), p["v"] * derivative(c, at, "z", 1e-4), loss * c(**at)]
    for axis in b["box"]:
        if axis != "t":
            D = along if axis == "z" else across
            terms.append(-D * derivative(lambda axis=axis, **a: derivative(c, a, axis, 2e-4), at, axis, 2e-4))
    assert np.max(np.abs(sum(terms))) < 1e-4 * np.max(size(*terms))


def test_transient_source_becomes_steady():
    b = BENCHMARKS["water_3d_transient"]
    place = dict(x=0.2, y=0.1, z=-0.2)
    late = U.evaluate(b["exact"], t="1000 d", **place, **b["given"]).value
    steady = {k: v for k, v in b["given"].items() if not k.startswith("theta")}
    assert late == pytest.approx(U.evaluate("buried_point_source", **place, **steady).value, rel=1e-6)


def test_point_source_discharge():
    """The water that crosses a closed surface around the source is what the source delivers."""
    b = BENCHMARKS["water_3d_transient"]
    given = {k: U.quantity(k, v) for k, v in b["given"].items() if not k.startswith("theta")}
    h = U["buried_point_source"].function()
    c, w = np.polynomial.legendre.leggauss(80)
    R, s = 0.15, np.sqrt(1 - c**2)

    def head(R):
        return h(x=R * s, y=0.0, z=R * c, **given)
    K = given["K_s"] * np.exp(given["alpha_G"] * head(R))
    out = -K * ((head(R + 1e-5) - head(R - 1e-5)) / 2e-5 + c)
    assert 2 * np.pi * R**2 * np.sum(w * out) == pytest.approx(given["Q_ps"], rel=1e-6)
