"""Find and run chains of equations: given what is known, reach what is wanted.

Rules: an equation is used only in directions its record allows; each variable has one
producer; no cycles; one model family per route (unless mixed=True); no conflicting
assumptions; field equations are never used. An equation with `conditions` describes a
particular situation (ponded infiltration, frozen soil), so it may give the wanted variable
but is never slipped in as an intermediate step, unless `using` names it. Nor is it chosen
as the last step when it ignores a state that the user gave (soil temperature from the
freezing equation when the air temperature is known), unless `using` names it.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .core import Result, UniverseError

MAX_ROUTES, MAX_STEPS = 10, 16
MAX_VISITS = 20000
COMPARE_UP_TO, COMPARE_BEYOND = 6, 2    # rival routes are compared up to 6 steps, or up to 2 more than the shortest has
_COST = {"definition": 0, "law": 0, "theory": 0, "semi_empirical": 1, "regression": 3}


@dataclass(frozen=True)
class Route:
    """Ordered steps, each (equation id, variable it gives)."""
    steps: tuple
    cost: int

    def __repr__(self):
        return " -> ".join(f"{eq}[{out}]" for eq, out in self.steps)


def _given_or_constant(universe, known):
    free = {v.id for v in universe.variables.values()
            if v.value is not None or (v.default is not None and not set(v.unless) & set(known))}
    return set(known) | free


def _ids(using):
    return {using} if isinstance(using, str) else set(using)


def _uses(universe, want, model, using=()):
    """All permitted uses: (equation, output, inputs)."""
    chosen = _ids(using)
    return [(eq, out, [v for v in eq.variables if v != out]) for eq in universe.equations.values()
            if not (model and eq.model and eq.model != model)
            for out in eq.directions() if out == want or not eq.conditions or eq.id in chosen]


def _conflict(universe, equations, mixed):
    if not mixed and len({e.model for e in equations if e.model}) > 1:
        return True
    tags = {a for e in equations for a in e.assumptions}
    return any(c in tags for a in tags for c in universe.assumptions[a].get("conflicts_with", []))


def _reachable(have, uses):
    """What can be computed at all, ignoring the rules on models and assumptions."""
    reachable, grew = set(have), True
    while grew:
        grew = False
        for _, out, inputs in uses:
            if out not in reachable and all(i in reachable for i in inputs):
                reachable.add(out)
                grew = True
    return reachable


def find(universe, want, known, model=None, max_steps=MAX_STEPS, mixed=False, using=()):
    """Up to ten routes from `known` to `want`, the least empirical and shortest first.

    `using` names equations that must be part of the route, to choose among rival models or to
    allow an equation with conditions as an intermediate step.
    """
    using = [universe.get(e) for e in _ids(using)]
    universe.variable(want)
    for k in known:
        universe.variable(k)
    have = _given_or_constant(universe, known) - {want}
    uses = _uses(universe, want, model, [e.id for e in using])
    reachable, producers = _reachable(have, uses), {}
    for eq, out, inputs in uses:
        if out not in have and all(i in reachable for i in inputs):
            producers.setdefault(out, []).append((eq, inputs))
    for chosen_eq in using:
        gives = want if want in chosen_eq.directions() else chosen_eq.output      # an inverse, such as T from freezing_head
        if gives in producers:
            producers[gives] = [p for p in producers[gives] if p[0] in using]

    found, visits = {}, 0

    def order(chosen):
        """Steps in computing order, or None if there is a cycle."""
        steps, done, left = [], set(have), dict(chosen)
        while left:
            ready = [v for v, (_, inputs) in left.items() if all(i in done for i in inputs)]
            if not ready:
                return None
            for v in ready:
                steps.append((left.pop(v)[0].id, v))
                done.add(v)
        return tuple(steps)

    def extend(chosen, pending, limit):
        nonlocal visits
        visits += 1
        if visits > MAX_VISITS:
            return
        if not pending:
            steps = order(chosen)
            if steps and {e.id for e in using} <= {e for e, _ in steps}:
                cost = sum(_COST[eq.basis] + 1 for eq, _ in chosen.values())
                found[frozenset(steps)] = Route(steps, cost)
            return
        if len(chosen) + len(pending) > limit:
            return
        target, rest = pending[0], pending[1:]
        for eq, inputs in producers.get(target, []):
            used = [e for e, _ in chosen.values()]
            if eq in used or _conflict(universe, [*used, eq], mixed):
                continue
            new = [i for i in inputs if i not in have and i not in chosen and i not in rest and i != target]
            extend({**chosen, target: (eq, inputs)}, rest + new, limit)

    last = max_steps
    for limit in range(1, max_steps + 1):       # shortest first
        if limit > last:
            break
        extend({}, [want], limit)
        if len(found) >= MAX_ROUTES:
            break
        if found and last == max_steps:
            last = min(max_steps, max(COMPARE_UP_TO, limit + COMPARE_BEYOND))
    return sorted(found.values(), key=lambda r: (r.cost, r.steps))[:MAX_ROUTES]


def missing(universe, want, known, model=None, using=()):
    """For each equation that gives `want`: the inputs that are neither known nor computable from what is known."""
    uses = _uses(universe, want, model, using)
    have = _reachable(_given_or_constant(universe, known) - {want}, uses)
    return {eq.id: [i for i in inputs if i not in have] for eq, out, inputs in uses if out == want}


def _explain(universe, name, known, model):
    """The missing variable, with the last input that would give it if only that is lacking."""
    near = [(e, v[0]) for e, v in missing(universe, name, known, model).items() if len(v) == 1
            and any(i in known for i in universe[e].variables)]
    return f"{name} ({near[0][0]} would give it from {near[0][1]})" if near else name


def held_back(universe, want, known, model=None, using=()):
    """Equations that would open a route but apply only in a particular situation."""
    uses, have = _uses(universe, want, model, using), _given_or_constant(universe, known) - {want}
    reachable, found = _reachable(have, uses), []
    for eq in universe.equations.values():
        for out in eq.directions() if eq.conditions and not eq.is_field else []:
            if out != want and out not in reachable and all(v in reachable for v in eq.variables if v != out) \
                    and want in _reachable(have | {out}, uses):
                found.append(f"{eq.id} gives {out} ({eq.conditions})")
    return found


def run(universe, route, given, strict=False, using=()) -> Result:
    """Evaluate one route and collect its warnings, assumptions, and references."""
    values, result = dict(given), None
    total = {"warnings": [], "defaults": {}, "assumptions": [], "conditions": [], "steps": [], "references": []}
    used = {v for e, _ in route.steps for v in universe[e].variables}
    # parameters of an equation that gives the wanted variable and could have been used instead (an air-entry value, a dispersivity)
    want, known = route.steps[-1][1], _given_or_constant(universe, given) | {out for _, out in route.steps}
    near = {v for e in universe.equations.values() if e.output == want and not e.is_field and set(e.inputs) <= known for v in e.inputs}
    made = {universe.get(e).output for e in ([using] if isinstance(using, str) else using)}
    rivals = {v for e in universe.equations.values() if e.output in made for v in e.variables}
    for name in given:          # states, and parameters that only a rival of the chosen equation would use
        if name not in used and (universe.variables[name].kind == "state" or name in rivals or name in near):
            total["warnings"].append(f"{name} was given, but no equation in this chain uses it")
    for equation_id, out in route.steps:
        eq = universe.get(equation_id)
        inputs = {v: values[v] for v in eq.variables if v != out and v in values}
        result = eq.evaluate(out, strict and all(v in given for v in inputs), **inputs)
        values[out] = result.value
        for key, store in total.items():
            new = getattr(result, key)
            if isinstance(store, dict):
                store.update(new)
            else:
                store += [x for x in new if x not in store]
    return Result(result.variable, result.value, result.unit, **total, difference=result.difference)


def _given_used(universe, route, given):
    used = {v for e, _ in route.steps for v in universe[e].variables}
    return {k for k in given if k in used}


def _ignored(universe, route, given, using):
    """States the user gave that a last step with conditions, not chosen with `using`, leaves out."""
    last = universe[route.steps[-1][0]]
    if not last.conditions or last.id in _ids(using):
        return []
    return [k for k in given if universe.variables[k].kind == "state" and k not in _given_used(universe, route, given)]


def _only_some(universe, options, given):
    """Inputs the user gave that only some of the disagreeing routes use, with the equations that use them."""
    chains = [{e for e, _ in o.steps} for o in options]
    shared, hints = set.intersection(*chains), []
    for name in given:
        users = sorted({e for chain in chains for e in chain - shared if name in universe[e].variables})
        if users and any(not any(name in universe[e].variables for e in chain) for chain in chains):
            hints.append(f"{name} is used only by {', '.join(users)}. ")
    return "".join(hints)


def compute(universe, want, given, route=None, model=None, strict=False, mixed=False, using=()) -> Result:
    """Find the routes to `want` and run them. If they disagree, say so instead of choosing."""
    values = {k: universe.quantity(k, v, strict) for k, v in given.items()}
    if route is not None:
        if not isinstance(route, Route):
            route = Route(tuple(tuple(s) for s in route), 0)
        return run(universe, route, values)
    options = find(universe, want, values, model, mixed=mixed, using=using)
    kept = [o for o in options if not _ignored(universe, o, values, using)]
    if options and not kept:
        last = universe[options[0].steps[-1][0]]
        raise UniverseError("NO_ROUTE", f"{want} can be reached only through {last.id}, which applies only if: {last.conditions} "
                            f"It does not use {', '.join(_ignored(universe, options[0], values, using))}.",
                            f"If that situation applies, pass using=\"{last.id}\".")
    options = kept
    if not options:
        gaps = missing(universe, want, values, model, using)
        for e in [using] if isinstance(using, str) else using:      # the chosen equation is what the user wants to know about
            chosen = universe.get(e)
            gaps = {e: missing(universe, chosen.output, values, model).get(e, [])} if chosen.output in (want, *values) or e in gaps else gaps
        gaps = sorted(gaps.items(), key=lambda g: len(g[1]))[:5]
        if not gaps:
            fix = "No evaluable equation gives this variable."
        elif not gaps[0][1]:
            fix = (f"All inputs of {gaps[0][0]} can be computed, but not within one model and {MAX_STEPS} steps. "
                   "Compute some of them first and pass them in, or allow mixed=True.")
        else:
            fix = "Missing inputs: " + "; ".join(f"{k} needs {', '.join(_explain(universe, i, values, model) for i in v)}" for k, v in gaps) + "."
        held = held_back(universe, want, values, model, using)
        if held:
            fix += (" These equations would help but apply only in a particular situation: " + " ".join(held[:4])
                    + " If one applies, name it with using=\"equation_id\".")
        raise UniverseError("NO_ROUTE", f"{want} cannot be reached from {', '.join(given) or 'nothing'}.", fix)
    results, failures = [], []
    for option in options:
        try:
            results.append((option, run(universe, option, values, using=using)))
        except UniverseError as err:
            failures.append((option, err))
    if not results:
        raise failures[0][1]
    first = results[0][1]
    if any(not np.allclose(r.value, first.value, rtol=1e-6, atol=0) for _, r in results[1:]):
        listed = "; ".join(f"{o} gives {r.value if np.ndim(r.value) else format(r.value, '.5g')}" for o, r in results)
        more = f" Only the {MAX_ROUTES} simplest are shown; there may be others." if len(options) == MAX_ROUTES else ""
        raise UniverseError("AMBIGUOUS", f"Several routes to {want} disagree: {listed}.{more}",
                            _only_some(universe, [o for o, _ in results], values)
                            + "Choose a model with using=\"equation_id\" or model=, or a chain with route=universe.routes(...)[i].")
    first.warnings += [f"another route failed: {o} ({e.code})" for o, e in failures]
    return first
