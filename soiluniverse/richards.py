"""Mass-conservative solution of Richards' equation in one dimension.

The mixed form is solved with the modified Picard iteration of Celia et al. (1990) on a
vertical grid, with any retention and conductivity records of the universe as closures.
z is positive upward with z = 0 at the surface; fluxes into the soil are given as positive.

    soil = SoilModel(universe, "vg_retention", "vg_mualem", params)
    run = solve(soil, depth=1.0, nodes=101, initial=-10.0, duration=86400,
                top=("head", 0.0), bottom="free_drainage")
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.integrate import quad
from scipy.linalg import solve_banded

from .core import UniverseError


HOLD_K = 5                 # iterations before K is held, see solve()
MAX_STEPS = 50000


class SoilModel:
    """theta(h), C(h), and K(h) built from two records and one parameter set."""

    def __init__(self, universe, retention, conductivity, parameters):
        self.retention, self.conductivity = universe.get(retention), universe.get(conductivity)
        a, b = self.retention.model, self.conductivity.model
        if a and b and a != b:
            raise UniverseError("MIXED_MODELS", f"{retention} and {conductivity} belong to different models.",
                                "Use a retention and a conductivity record of the same model.")
        values = {k: universe.quantity(k, v) for k, v in parameters.items()}
        if "n_vg" in values:                    # the closed forms of K hold only for one m
            rule = "vg_burdine_constraint" if "burdine_pores" in self.conductivity.assumptions else "vg_mualem_constraint"
            m = universe.evaluate(rule, n_vg=values["n_vg"]).value
            if abs(values.setdefault("m_vg", m) - m) > 1e-3 and "m_vg" in self.conductivity.inputs:
                raise UniverseError("OUT_OF_DOMAIN", f"{conductivity} needs m_vg = {m:.4g} for n_vg = {values['n_vg']:g}; got {values['m_vg']:g}.",
                                    "Leave m_vg out, or fit the curve again with that constraint.")
        for eq in (self.retention, self.conductivity):
            for name in eq.inputs:
                var = universe.variables[name]
                if name not in values and (var.value is not None or var.default is not None):
                    values[name] = var.value if var.value is not None else var.default
        needed = {n for eq in (self.retention, self.conductivity) for n in eq.inputs} | {"theta_s"}
        if self.retention.output == "Se":
            needed |= {"theta_r"}
        missing = sorted(needed - set(values) - {"h", "Se", "theta"})
        if missing:
            raise UniverseError("MISSING_INPUT", f"The soil model needs {', '.join(missing)}.")
        for name, value in values.items():
            universe.check_range(name, value)
        for eq in (self.retention, self.conductivity, universe["effective_saturation"]):
            eq._check_conditions(values, [])
        self.parameters = values
        self._ret, self._con = self.retention.function(), self.conductivity.function()

    def _call(self, function, eq, **state):
        with np.errstate(all="ignore"):
            out = function(**{n: np.asarray(state.get(n, self.parameters.get(n))) for n in eq.inputs})
        return np.asarray(out, dtype=float)

    def _state(self, h):
        """(theta, Se) at pressure head h."""
        p, out = self.parameters, self._call(self._ret, self.retention, h=h)
        if self.retention.output == "theta":
            return out, (out - p.get("theta_r", 0.0)) / (p["theta_s"] - p.get("theta_r", 0.0))
        return p["theta_r"] + out * (p["theta_s"] - p["theta_r"]), out

    def theta(self, h):
        return self._state(np.asarray(h, dtype=float))[0]

    def K(self, h):
        h = np.asarray(h, dtype=float)
        theta, se = self._state(h)
        return self._call(self._con, self.conductivity, h=h, Se=se, theta=theta)

    def C(self, h):
        """Water capacity from a centered difference; it only steers the iteration."""
        h = np.asarray(h, dtype=float)
        step = 1e-5 * np.maximum(np.abs(h), 1e-3)
        return np.maximum((self.theta(h + step) - self.theta(h - step)) / (2 * step), 0.0)


@dataclass
class Solution:
    """Profiles at the requested times; lengths in m, times in s."""
    z: np.ndarray              # elevation of the nodes, from the bottom up to 0
    times: np.ndarray
    h: np.ndarray              # [time, node]
    theta: np.ndarray          # [time, node]
    infiltration: np.ndarray   # cumulative inflow through the top
    drainage: np.ndarray       # cumulative outflow through the bottom
    uptake: np.ndarray         # cumulative sink
    balance_error: float       # |storage change - net flow| over total flow
    steps: int


def _boundary(spec, soil, side):
    if spec == "free_drainage" and side == "bottom":
        return "free", 0.0
    if isinstance(spec, (tuple, list)) and len(spec) == 2 and spec[0] in ("head", "flux"):
        return spec[0], float(spec[1])
    raise UniverseError("BAD_BOUNDARY", f"Unknown {side} boundary {spec!r}.",
                        "Use ('head', m), ('flux', m/s, positive downward), or for the bottom 'free_drainage'.")


def solve(soil, depth, nodes, initial, duration, top, bottom="free_drainage", times=None, sink=None,
          specific_storage=0.0, dt_first=1e-2, dt_max=None, tolerance=1e-9, mean="arithmetic"):
    """Integrate Richards' equation from t = 0 to `duration`.

    initial          pressure head [m], one number or one value per node (bottom to top)
    top, bottom      ("head", h) or ("flux", q) with q positive downward; bottom also "free_drainage"
    sink             optional function (z, h, t) -> uptake [1/s]
    specific_storage elastic storage [1/m] in saturated soil
    mean             conductivity between nodes: "arithmetic" or "geometric"

    In soils whose K(h) is infinitely steep at saturation (van Genuchten-Mualem with n < 2), K may flip between
    iterations. It is then held at the mean of two iterates for that step. Mass is still conserved, but infiltration
    can be off by about 1% (silt loam) to 10% (clay, n = 1.09) at the default dt_max. Repeat the run with a smaller dt_max
    to see the error, or use the air-entry records.

    Refine the grid until the result stops changing. The half cell under a ponded or suddenly wetted surface fills at once, so
    infiltration is too high at early times: in an initially dry loam with cells of 1 cm by 37% after 5 minutes and 3% after
    6 hours. The mass balance error is tiny all the same. Never fit S or K_s to early infiltration from a coarse grid.

    A flux boundary is imposed as given: the solver does not switch to a fixed head when the
    soil can no longer accept or deliver it.
    """
    top_kind, top_value = _boundary(top, soil, "top")
    low_kind, low_value = _boundary(bottom, soil, "bottom")
    if mean not in ("arithmetic", "geometric"):
        raise UniverseError("BAD_OPTION", f"mean={mean!r}.", "Use 'arithmetic' or 'geometric'.")
    n, dz = int(nodes), depth / (int(nodes) - 1)
    z = np.linspace(-depth, 0.0, n)
    size = np.full(n, dz)                         # control volumes; half cells at the ends
    size[[0, -1]] = dz / 2
    times = np.atleast_1d(np.asarray(duration if times is None else times, dtype=float))
    if np.any(np.diff(times) <= 0) or times[0] < 0 or times[-1] > duration * (1 + 1e-12):
        raise UniverseError("BAD_OPTION", "`times` must increase and end no later than `duration`.", "Sort the times, or extend the duration.")
    h = np.broadcast_to(np.asarray(initial, dtype=float), (n,)).copy()
    theta = soil.theta(h)                          # water present before the boundary is applied
    if top_kind == "head":
        h[-1] = top_value
    if low_kind == "head":
        h[0] = low_value
    t, dt, steps = 0.0, dt_first, 0
    dt_max = dt_max or duration / 50
    inflow = outflow = uptake = turnover = 0.0
    start, storage_elastic = float(size @ theta), 0.0
    out = {"h": [], "theta": [], "in": [], "out": [], "up": []}
    p_s = soil.parameters["theta_s"]

    for target in times:
        while t < target * (1 - 1e-12):
            if steps >= MAX_STEPS:
                raise UniverseError("TOO_SLOW", f"{MAX_STEPS} steps only reached t = {t:g} s.",
                                    "Use a coarser grid, a larger tolerance, or a conductivity model with an air-entry value.")
            dt = min(dt, target - t, dt_max)
            trial, converged = h.copy(), False
            for iteration in range(30):
                if iteration < HOLD_K:
                    k = soil.K(trial)
                elif iteration == HOLD_K:                  # K flips around saturation: settle on the mean
                    k = 0.5 * (k + soil.K(trial))
                between = np.sqrt(k[1:] * k[:-1]) if mean == "geometric" else 0.5 * (k[1:] + k[:-1])
                cond = between / dz
                new_theta, cap = soil.theta(trial), soil.C(trial)
                elastic = specific_storage * new_theta / p_s
                taken = np.zeros(n) if sink is None else np.asarray(sink(z, trial, t + dt)) * np.ones(n)
                q = -cond * np.diff(trial) - between                     # upward flux between nodes
                net = np.zeros(n)                                         # inflow to each control volume
                net[1:] += q
                net[:-1] -= q
                diagonal = (cap + elastic) * size / dt
                if low_kind == "free":
                    net[0] -= k[0]
                elif low_kind == "flux":
                    net[0] -= low_value
                if top_kind == "flux":
                    net[-1] += top_value
                residual = net - (new_theta - theta) * size / dt - elastic * (trial - h) * size / dt - taken * size
                band = np.zeros((3, n))
                band[1] = diagonal
                band[1, 1:] += cond
                band[1, :-1] += cond
                band[0, 1:] = band[2, :-1] = -cond
                free_residual = residual.copy()
                if top_kind == "head":
                    band[1, -1], band[2, -2], residual[-1] = 1.0, 0.0, 0.0
                if low_kind == "head":
                    band[1, 0], band[0, 1], residual[0] = 1.0, 0.0, 0.0
                if np.max(np.abs(residual)) * dt < tolerance and iteration > 0:
                    converged = True
                    break
                try:
                    change = solve_banded((1, 1), band, residual)
                except (np.linalg.LinAlgError, ValueError):      # the iteration ran away; retry with a smaller step
                    break
                trial = trial + change
            if not converged:
                dt /= 4
                if dt < 1e-9:
                    raise UniverseError("NOT_CONVERGED", f"Richards' equation did not converge at t = {t:g} s.",
                                        "Use a finer grid, a smaller dt_first, or mean='geometric'. If a flux boundary "
                                        "exceeds what the soil can carry, use a head boundary.")
                continue
            # a fixed-head node closes its own balance: what is missing came through the boundary
            into = top_value if top_kind == "flux" else -free_residual[-1]
            lost = {"free": k[0], "flux": low_value, "head": free_residual[0]}[low_kind]
            inflow, outflow = inflow + into * dt, outflow + lost * dt
            uptake += float(size @ taken) * dt
            turnover += (abs(into) + abs(lost) + float(size @ np.abs(taken))) * dt
            storage_elastic += float(size @ (elastic * (trial - h)))
            h, theta, t, steps = trial, new_theta, t + dt, steps + 1
            if iteration <= 5:
                dt *= 1.3
            elif iteration >= 12:
                dt *= 0.7
        out["h"].append(h.copy())
        out["theta"].append(theta.copy())
        out["in"].append(inflow)
        out["out"].append(outflow)
        out["up"].append(uptake)

    stored = float(size @ theta) - start + storage_elastic
    error = abs(stored - (inflow - outflow - uptake)) / max(turnover, 1e-12)
    if error > 1e-3:
        raise UniverseError("MASS_BALANCE", f"Mass balance error of {error:.1e}.", "Reduce `tolerance` or dt_max.")
    return Solution(z, times, np.array(out["h"]), np.array(out["theta"]), np.array(out["in"]), np.array(out["out"]),
                    np.array(out["up"]), error, steps)


def sorptivity(soil, h_initial, h_surface=0.0):
    """Sorptivity [m s^-0.5] from the conductivity and retention curves (Parlange, 1975).

    The record `sorptivity_parlange` integrates D(theta); here the integral is taken over head,
    where D dtheta = K dh, so it stays finite at saturation.
    """
    first, last = float(soil.theta(h_initial)), float(soil.theta(h_surface))

    def part(u):                                   # u = ln(-h)
        h = -np.exp(u)
        return float((soil.theta(h) + last - 2 * first) * soil.K(h)) * np.exp(u)

    low = np.log(max(-h_surface, 1e-9))
    value, _ = quad(part, low, np.log(-h_initial), limit=500, epsrel=1e-10)
    if h_surface > 0:
        value += 2 * (last - first) * float(soil.K(0.0)) * h_surface
    return float(np.sqrt(value))
