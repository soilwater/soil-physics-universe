# Design

Why the Soil Physics Universe is built the way it is. The first draft was reviewed from three
viewpoints: soil physics, AI learning, and AI inference (the reviewers were AI agents, not people).
This is the revised plan. [Section 7](#7-what-the-review-changed) lists what changed.

## 1. Goal

An open, citable, machine-readable collection of the equations that govern the storage and
transport of water, heat, gases, and solutes in soil. Researchers and AI models should be able to

1. **find** an equation and know exactly what its symbols, units, assumptions, and limits are;
2. **run** it without rewriting it;
3. **connect** it to others: what it derives from, what it feeds, what competes with it;
4. **trust** it: every record is dimensionally checked, tested, and traceable to a publication.

It is machines-first: an AI model should be able to find the pieces of a hard problem and put them together
without guessing. Researchers already know what bulk density is; simple definitions are here because
longer chains need them.

### What stays out

The project has to stay small enough for one person to maintain. These are out of scope:

- calculators, plots, tutorials, and other teaching material;
- a second implementation of the equations in any language other than Python;
- hosted services, and servers or plugins for particular AI apps;
- models with their own communities, such as 2D and 3D simulators. The universe supplies their equations,
  closures, and benchmarks with exact solutions (`universe/benchmarks.yaml`).

Before adding code, ask whether a new record would do instead. Records are data: they cost little to keep, and
the tests check them without a person.

## 2. Principles

- **One source of truth.** An equation is written once, as one expression in one YAML record. The
  typeset formula, the Python function, the SymPy object, and the dimension check are all generated from that expression, so they cannot disagree.
- **One meaning per ID.** All equations draw on one registry (`universe/variables.yaml`).
  Printed symbols collide in soil physics (α, n, λ, S); IDs do not (`alpha_vg`, `alpha_G`).
  The same quantity in two states gets two IDs (`theta`, `theta_i`).
- **SI inside, any unit at the edge.**
- **Domains are tags, not folders.** Water, heat, gas, and solute are labels. A record carries a
  domain when a state variable or flux of that domain appears in it, so a coupled equation never
  needs a home. The "water universe" is every record tagged `water`.
- **Refuse rather than guess.** Outside its mathematical domain an equation raises an error.
  Outside its recommended range it returns a value with a warning. When models disagree, the user
  chooses.
- **Simple before complete.** A record holds one well-defined equation, the domain where it holds, and
  tests inside that domain. When a model fails in some condition, such as frozen soil, first limit the
  record to the conditions where it works (`requires`, `valid`, `conditions`), and extend the equation only
  if the source does. An equation that tries to cover every case is harder to check, and it fails in ways
  that a person or an AI using it will not notice.

## 3. Conventions

| Quantity | Convention |
|---|---|
| `z` | Positive upward, zero at the soil surface unless a record says otherwise |
| `h` | Pressure head [m]; negative when unsaturated, positive when ponded or below a water table |
| Suctions (`h_b`, `h_e`, `h_f`, ...) | Separate IDs, always positive |
| `q` | Darcy flux, positive upward. Infiltration and drainage rates are positive downward |
| `q_H`, `G_0` | Heat flux `q_H` is positive upward. The soil heat flux at the surface `G_0` is positive downward, as in the surface energy balance |
| Temperature | Absolute temperatures may be given in °C. Differences and amplitudes are in K |
| Potentials | Per weight `h` [m], per volume `psi_*` [Pa], and per mass `mu_*` [J/kg] have separate IDs |
| `theta_s` | Fitted saturated water content; not the same as porosity `phi` |
| `S` and `Se` | Degree of saturation θ/φ, and effective saturation (θ−θr)/(θs−θr) |

## 4. The record

`layer` says what role an equation plays. `basis` says what kind of claim it is.

| `layer` | Role |
|---|---|
| `definition` | Definitions, state variables, and equilibrium relations |
| `balance` | Conservation of mass and energy |
| `flux` | Flux laws |
| `constitutive` | Closure relations: retention, conductivity, fluid properties |
| `governing` | Balance, flux, and closure combined |
| `solution` | Analytical or approximate solutions and boundary processes |
| `estimation` | Pedotransfer functions and sensor calibrations |

| `basis` | Claim |
|---|---|
| `definition` | True by definition |
| `law` | Conservation law, or an established physical law |
| `theory` | Derived from laws under the stated assumptions |
| `semi_empirical` | A form chosen on physical or practical grounds, with fitted parameters |
| `regression` | Fitted to a data set; only valid for similar soils |

A complete record:

```yaml
- id: vg_retention
  name: van Genuchten water retention
  layer: constitutive
  basis: semi_empirical
  topic: Water retention
  domains: [water]
  model: van_genuchten
  expr: 'Se = Piecewise(((1 + (-alpha_vg*h)**n_vg)**(-m_vg), h < 0), (1, True))'
  inverse:
    h: '-(Se**(-1/m_vg) - 1)**(1/n_vg)/alpha_vg'
  requires: ['n_vg > 1']                 # outside this: error
  assumptions: [local_equilibrium, no_hysteresis, rigid_matrix]
  source: [vangenuchten1980]
  note: What people get wrong.
  tests:
    - given: {h: -1 m, alpha_vg: 1 m-1, n_vg: 2, m_vg: 0.5}
      expect: 0.70710678
      kind: exact                        # or: published, hand
      why: At alpha|h| = 1, Se = 2^-m
```

Fields used only where needed:

| Field | Use |
|---|---|
| `known_as` | The name the field uses for the method, such as Green-Ampt or Millington-Quirk 1961, shown in small type beside the name and searched by people and AI models. Not for a crop model or manual that only uses the equation |
| `valid` | Recommended range; outside it the result carries a warning |
| `where` | Named intermediate terms |
| `units` | Regressions whose coefficients hold only in fixed units |
| `solve_for` | Variables that may be found numerically, with search limits |
| `conditions` | Initial and boundary conditions of a solution |
| `solver`, `solutions` | For a field equation: how to solve it |
| `derived_from` | Parent records |
| `fitted_to` | The dataset behind a regression, shown in small type beside the name. Keep such names, and abbreviations, out of `name` |
| `reviewed_by` | People who confirmed the record against its source |

**Field equations** (with derivatives or integrals) use the same grammar: `D(theta, t)`,
`Integral(...)`. They are typeset, dimension-checked, and connected like any other record.
Evaluating one gives an error that names its solver and its known solutions.

**Connections.** `derived_from` is written by hand. The rest are computed: shared variables,
alternatives (same output, competing model), and equations of the same mathematical form.

## 5. Software

| Piece | Job |
|---|---|
| `soiluniverse/expression.py` | Parse the grammar; generate LaTeX, MathML, Python, SymPy, dimensions |
| `soiluniverse/units.py` | Units and conversion |
| `soiluniverse/core.py` | Load, validate, search, evaluate, invert |
| `soiluniverse/routes.py` | Find and run chains of equations |
| `soiluniverse/laplace.py` | Numerical inversion of solutions in the Laplace domain |
| `soiluniverse/richards.py` | Mass-conservative 1D Richards solver that takes its closures from the universe |
| `soiluniverse/export.py` | Write `llms.txt`, `universe.json`, and the data of the explorer |
| `explorer/` | Static page to look up records; open `index.html`. It does no calculations |

Expressions are parsed against a whitelist before any code is generated, so a contributed record
cannot run arbitrary code.

**Route finding.** Records are used in their own direction, plus inverses that the record declares.
A route has one producer per variable, no cycles, one model family, and no conflicting assumptions.
Rival routes are evaluated. If they disagree, the result is an error that lists them, never a silent choice,
even when the user gave a parameter that only one of them uses (a Q10, an air-entry suction); the error names
the equation that uses it. Field equations are never part of a route.

An equation that holds only in a particular situation (its record has `conditions`) may give the wanted
variable, but it is never an intermediate step. Otherwise a chain that lacks a temperature could obtain one by
assuming that the soil is frozen. Nor is it the last step when it ignores a state that the user gave: asked for
soil temperature with the air temperature known, the freezing equation would return 273 K. Naming the equation
with `using` allows it in both places.

## 6. Trust

For every record, the tests require: a valid schema; registered symbols; homogeneous dimensions;
resolvable references; at least one numeric test with an independent expected value (published, exact
limit, or hand calculation, never a copy of our own output); inverses that round-trip. Derived closed forms are compared with numerical integration of their parents.
The Richards solver is compared with exact solutions, not only with its own mass balance.

Passing the tests makes a record *checked*. It becomes *reviewed* when a named person confirms it
against the source (`reviewed_by`).

## 7. What the review changed

| Review finding | Decision |
|---|---|
| `Abs(h)` silently desaturates soil at positive pressure head | Retention is piecewise, with the saturated branch explicit |
| One `validity` field that only warns is unsafe | Split into `requires` (error) and `valid` (warning) |
| Records did not say which way they may be used | `expr` gives the output; other directions must be declared |
| Parameters of rival models could be mixed | Model-specific IDs, a `model` tag, and parameter sets tied to a model |
| Same quantity at two places or times | Separate IDs per state |
| Coefficients with exponent-dependent units (Kostiakov, Gardner, Haverkamp) | Stored in normalized form, conversion given in the note |
| Text matching could not prevent LaTeX drift | LaTeX is no longer typed; it is generated |
| `layer` mixed role with kind of claim | Added `basis` |
| Solutions lacked initial and boundary conditions | Added `conditions` |
| `related` links say nothing | Dropped; computed connections instead |
| Text expressions were a code-execution risk | Whitelisted grammar |
| A graph drawing was extra weight | Connections are shown as lists |
| Curve number and Holtan are hydrology | Left out |

Measured soils are tables in `universe/data`, described in `universe/datasets.yaml`. Their columns are registry variables with units, so a
column goes into an equation without renaming. A dataset is added only if its licence allows redistribution. `tools/build_datasets.py` rebuilds
them from the original downloads and records every change that was made.

Two more AI reviewers then checked the finished records: one compared coefficients and tables with published sources, the other
audited the physics. They found no wrong coefficient, sign, or exponent. They did find wrong or unstated limits in several records (for example,
the temperature range of the viscosity equation), which were corrected. What they could not confirm is listed in
[CONTRIBUTING.md](../CONTRIBUTING.md#review-a-record).

Kept against advice: the Richards solver, because the closures should be tested in use.

Calculators and plots were added to the explorer after the review and removed again. They served teaching more than
research, and they needed every equation a second time in JavaScript.

An MCP server (the same calls as tools for AI apps) was also removed. AI agents that can run Python do not need it, hard
problems need loops and root finders around the calls, and it depended on a library that changes quickly.

### Test it with an AI

Before each release, give a hard problem to an AI model that has not seen the project, with only `llms.txt` to start
from, and fix what stops it. The first trial (liquid water, conductivity, and snowmelt infiltration in a saline frozen silt
loam) found what the automated tests had missed: the Richards solver stalled on soils with n < 2, a solute input was
ignored without a warning, and the collection had no equation for ice content or ice impedance.

The trial on gases and solutes (CO2, O2, and a pesticide in several hundred measured loams) found no wrong sign or unit, but there was no
solution for a pulse applied at the surface, the note on the unbounded pulse was too generous, and dispersion, left out of the leached fraction,
changed it by a factor of 40,000.

### Search for solutions that were overlooked

Fields that share an equation do not always share its solutions. A search that works:

1. Find two field equations with the same mathematical form (heat with water flow, solute transport, and small moisture waves all have storage, diffusion,
   and convection terms).
2. Take a solution known in one field, translate its symbols, and solve it for a quantity that is hard to measure in the other.
3. Derive it symbolically, then test it against simulations with the full nonlinear equation, at the limits, and with realistic sensor noise.
   Write down where it fails.
4. Search the literature before claiming that it is new. Often it is not; a forgotten solution is still worth recording.
5. A person decides whether it matters, and an experiment whether it holds.

`moisture_wave_diffusivity` came from this: the inversion used for heat as a tracer (`tracer_diffusivity`) gives the unsaturated conductivity from two water
content sensors.

### Adversarial review of the complete collection (December 2026)

Four AI reviewers, not people, tried to break the records: water, heat and sensing, gases and solutes with the soil data, and mathematics with AI
inference. They found no wrong sign, exponent, or coefficient in an equation. One equation combined two definitions of ice content, and these weaknesses were corrected:

- `function()` took the fixed units of regressions although the instructions said SI. It now takes and gives SI.
- 21 planted errors passed all tests, because tests used zeros and reference values. Every input must now change the result of some test.
- Parameters that were given but not used (such as an air-entry value) were dropped in silence. Now there is a warning if a rival equation could have used them. A dispersivity given without
  all inputs of `leached_fraction_dispersion` is still dropped in silence.
- `SoilModel` used the Mualem constraint for Burdine's model, and the help of `solve` did not say how large the error of a coarse grid is.
- The gradient method gave a false gas flux between depths of different temperature; `flux_gradient_fraction` was added.

## 8. Roadmap

Release 0.1: basic properties, water, heat, gases, and solutes, with the coupled records between them. Next: review by people, then the gaps listed in
[GUIDE.md](GUIDE.md).
