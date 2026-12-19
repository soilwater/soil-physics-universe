# Guide

Examples in Python, how the collection is tested, and its limits. Start with the [README](../README.md).

## Examples

At what suction does vapor flow overtake liquid flow? The answer needs retention, conductivity, vapor
pressure, humidity, and gas diffusion. The universe finds the equations that connect them:

```python
import numpy as np
import soiluniverse

universe = soiluniverse.load()
h = -np.logspace(-1, 4, 500)                                             # pressure head, m
for name in ("sand", "loam", "clay"):
    soil = universe.soil("carsel_parrish_1988", name)
    liquid = universe.compute("K", h=h, **soil)
    vapor = universe.compute("K_vh", h=h, T="20 degC", phi=soil["theta_s"], **soil)   # assumes porosity = theta_s
    print(f"{name}: {-h[np.argmax(vapor.value > liquid.value)]:.3g} m")

print(len(vapor.steps), "equations:", [step["equation"] for step in vapor.steps])
print(vapor.warnings, vapor.assumptions, vapor.references)
```

How deep does the daily temperature wave reach at a suction of 1 m, and how much does that vary among real soils? Measured soils
load as arrays that go straight into the equations:

```python
soils = universe.dataset("gshp", need=["rho_b", "f_sand", "f_clay"])     # 9,957 samples with texture and density
keep = soils["rho_b"] > 1000                                             # mineral soils
inputs = {v: soils[v][keep] for v in ("theta_r", "theta_s", "alpha_vg", "n_vg", "rho_b", "f_sand", "f_clay")}
depth = universe.compute("d_T", h="-1 m", P_d="24 h", using="lu2014_conductivity", **inputs)
print(np.quantile(depth.to("cm").value, [0.05, 0.5, 0.95]), "cm")        # damping depth
```

Several models give the thermal conductivity, and `using` picks one. Without it, `compute` lists how far they disagree.

What is the net radiation at a weather station? The equations of FAO-56 lead from its daily measurements to the terms of reference
evapotranspiration:

```python
station = {"T_max": "21.5 degC", "T_min": "12.3 degC", "RH_max": "84 %", "RH_min": "63 %", "R_s": "22.07 MJ m-2 d-1"}
place = {"J_d": 187, "phi_L": "50.8 deg", "z_el": "100 m", "a_sf": 0.23}     # day of the year, latitude, elevation, albedo of grass
radiation = universe.compute("R_n", **station, **place)
print(radiation.to("MJ m-2 d-1"), [step["equation"] for step in radiation.steps])     # FAO-56, example 18, prints 13.28
```

The soil as a bundle of capillaries: a retention curve gives the radii of the pores, and the radii give a conductivity. Some inputs are lists, with one
value per class of pores:

```python
import numpy as np

sand = universe.soil("rosetta_2001", "sand")
Se = (np.arange(100) + 0.5) / 100                                            # the middle of 100 equal classes of pores
h = universe.compute("h", Se=Se, alpha_vg=sand["alpha_vg"], n_vg=sand["n_vg"], model="van_genuchten").value
r = universe.evaluate("capillary_rise", "r_p", h_c=-h, sigma_w="72.8 mN m-1", rho_w=998.2).value
K = universe.evaluate("marshall_conductivity", theta=sand["theta_s"], r_cl=r, rho_w=998.2, mu_w=1.002e-3)
print(K.to("cm d-1"))                                                        # to compare with the measured mean, sand["K_s"]
```

A concept that grows out of basic equations: the surface evaporation capacitor of Or and Lehmann (2019). The tangent of the retention curve gives the suction
at which capillary flow to the surface breaks, and the conductivity gives the viscous losses. Capillary, gravitational, and viscous forces then set the depth from which
water can evaporate, `L_C`. The inputs are only the properties of the soil and the weather:

```python
desert = {"theta_r": 0.07, "theta_s": 0.292, "alpha_vg": "1.57 m-1", "n_vg": 2.57, "K_s": "0.48 m d-1"}     # lysimeter in Nevada
depth = universe.compute("L_C", E_0="5.5 mm d-1", **desert)
print(depth.to("m"), [step["equation"] for step in depth.steps])             # the paper gives 0.57 m
print(universe.compute("P_cp", E_0="5.5 mm d-1", theta_i=0.07, **desert).to("mm"))     # rain that must fall before any water is safe from evaporation
```

The same equations show where the concept fails. The capacitor spreads the rain over its whole depth, so after a small rain on dry soil its mean water content stays below the critical
value. Richards' equation keeps the water near the surface:

```python
from soiluniverse.richards import SoilModel, solve

loam, day, demand, rain = universe.soil("carsel_parrish_1988", "loam"), 86400, 5.5e-3/86400, 0.010           # 10 mm of rain
model = SoilModel(universe, "vg_retention", "vg_mualem", loam)
options = {"depth": 0.3, "nodes": 151, "mean": "geometric", "tolerance": 1e-11}
h, lost, top = solve(model, initial=-20.0, duration=2*3600, top=("flux", rain/7200), **options).h[-1], 0, ("flux", -demand)
for _ in range(48):                                                          # half hours
    if top[0] == "flux" and h[-1] < -10:                                     # the surface is about to dry: hold it at a suction of 150 m
        top = ("head", -150.0)
    run = solve(model, initial=h, duration=1800, top=top, **options)
    h, lost = run.h[-1], lost - run.infiltration[-1]
filled = universe.compute("P_cp", E_0=demand, theta_i=float(model.theta(-20.0)), **loam)
print(f"{1000*lost:.1f} mm evaporate in one day. The capacitor would need {filled.to('mm').value:.0f} mm of rain to leave stage 2, and gives less than 1 mm.")
```

Comparing models: should a sensor calibration include electrical conductivity as it is (Kargas and Soulis) or its square root (Evett)? Theory gives what
the sensor would read in soils that conduct, and a fit to those readings shows which form comes closer at each frequency:

```python
import numpy as np

theta, EC_sat = (x.ravel() for x in np.meshgrid(np.linspace(0.02, 0.45, 20), np.linspace(0, 2, 9)))     # EC_sat: conductivity when saturated, dS/m
EC = EC_sat * (theta / 0.45) ** 1.5                                          # an assumption: conductivity rises with water content
real = universe.evaluate("dielectric_mixing", "eps_b", theta=theta, phi=0.45, eps_s=4).value
for frequency in (10, 100):
    reading = universe.evaluate("apparent_permittivity_lossy", eps_r=real, EC_b=0.1 * EC, f_em=f"{frequency} MHz").value
    for name, term in (("linear", EC), ("square root", EC ** 0.5)):
        X = np.column_stack([np.ones_like(theta), np.sqrt(reading), term])
        error = theta - X @ np.linalg.lstsq(X, theta, rcond=None)[0]
        print(frequency, "MHz,", name, round(float(np.sqrt(np.mean(error ** 2))), 4))
```

Every result carries the equations used, their conditions and assumptions, the warnings, and the references. If several valid
chains disagree, `compute` raises an error that lists them instead of choosing one.

Solve Richards' equation with any matching pair of retention and conductivity records:

```python
from soiluniverse.richards import SoilModel, solve

model = SoilModel(universe, "vg_retention", "vg_mualem", universe.soil("carsel_parrish_1988", "loam"))
run = solve(model, depth=1.0, nodes=401, initial=-10.0, duration=6 * 3600, top=("head", 0.0))
print(run.infiltration[-1], run.balance_error)     # m of water, relative mass balance error
```

Refine the grid until the result stops changing. The mass balance error does not show a grid that is too coarse.

Take any equation into other tools:

```python
equation = universe["vg_retention"]
equation.sympy()                        # symbolic work
equation.function()                     # plain NumPy function
equation.function(backend="torch")      # differentiable, for physics-informed learning (needs PyTorch)
equation.latex()
```

## How it is tested

- Every equation is dimensionally homogeneous, or declares the fixed units of its regression.
- Every evaluable equation reproduces at least one published, exact, or independently calculated value.
- Closed-form conductivity models agree with numerical integration of the Mualem and Burdine models.
- The Richards solver converges to an exact transient solution and reproduces the boundary water contents and
  grid-converged fronts of the Celia et al. (1990) problems.
- Solutions of the heat, gas, and solute equations satisfy those equations and conserve mass. On nine measured soils, the mean error of the thermal
  conductivity models is 10 to 15%.

Run the tests with `pip install -e ".[test]"` and `python -m pytest`.

## Limits

- The collection is broad, not exhaustive. Known gaps in water: hysteresis, permeameter analyses,
  three-dimensional transient infiltration, and preferential flow beyond a first-order exchange term.
- The Richards solver is one dimensional, for one uniform soil, without hysteresis, and does not switch
  boundary conditions by itself. Under ponding on clays (van Genuchten n near 1.1) infiltration can be 10% off at
  the default time step; see `help(solve)`.
- There is no numerical solver for heat, gases, or solutes, only their equations and exact solutions. Freezing and coupled heat and water flow need one. The surface energy balance has no stability correction.
- No open dataset of measured thermal conductivity with a licence that allows reuse was found. Thermal properties of the soils in the
  datasets are therefore estimates from texture and bulk density. Measured values are in two parameter tables only: the curves of nine soils
  (`sepaskhah_2024`) and 38 undisturbed samples from Kansas (`kansas_mesonet_thermal`).
- Known gaps in gases and solutes: diffusion of several gases at high concentration (Stefan-Maxwell), ion exchange and chemical
  equilibrium, carbon and nitrogen turnover, colloids, and density-driven flow. There are no measured datasets of gas diffusivity or sorption.
- Averages by texture class hide most of the variation: within a class, K_s commonly varies by a factor of 4 to 8 (one standard deviation).
- Half of the soils in GSHP come from Florida. Do not read its statistics as those of the world.
- Pedotransfer functions apply to soils like those they were fitted to.

## Two and three dimensions

The universe gives the field equations, the closures, and exact solutions, not a 2D or 3D solver. Good ones exist; write or choose one, and
test it first with the problems in `universe/benchmarks.yaml` (`universe.benchmarks`). They have exact solutions for water, heat, and solutes in
one, two, and three dimensions, and for gases in one and three.
