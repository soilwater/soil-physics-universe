# Soil Physics Universe

An open collection of connected equations that describe the storage, transport, and fate of water, heat, gases, and solutes in soil. It is free for students, teachers, and anyone else to use as they please.

The collection has 764 equations, 578 of which involve water and 185 heat, 140 gases, and 104 solutes. Each equation is a record with its units,
assumptions, limits, source, and tests, and is linked to the others through shared variables. Published soil properties are included.

**[Browse the equations, the soil profile, the map, and the soil data](https://soilwater.github.io/soil-physics-universe/)**

**Found an error in an equation?** Please [open an issue](https://github.com/soilwater/soil-physics-universe/issues), email [andrespatrignani@ksu.edu](mailto:andrespatrignani@ksu.edu), or send a fix as a pull request.
See [how to contribute](CONTRIBUTING.md).

## Known gaps

- The collection is broad, not exhaustive. Missing in water: hysteresis, permeameter analyses, three-dimensional transient infiltration, and
  preferential flow beyond a first-order exchange term. Missing in gases and solutes: diffusion of several gases at high concentration
  (Stefan-Maxwell), ion exchange and chemical equilibrium, carbon and nitrogen turnover, colloids, and density-driven flow.
- Equations with derivatives or integrals are shown with their known solutions. There is no numerical solver.
- Averages by texture class hide most of the variation: within a class, K_s commonly varies by a factor of 4 to 8 (one standard deviation).
- Pedotransfer functions apply to soils like those they were fitted to.

## Python

The website is generated from the records by a small Python package, which also tests them. It can evaluate the equations:

```
pip install git+https://github.com/soilwater/soil-physics-universe.git
```

```python
import soiluniverse

universe = soiluniverse.load()
loam = universe.soil("carsel_parrish_1988", "loam")                          # published parameters
result = universe.compute("K", h="-1 m", **loam)                             # finds and runs the equations that lead to K
print(result.to("cm d-1"), [step["equation"] for step in result.steps])
```

## What is in it

| File or folder | Content |
|---|---|
| `universe/` | The records in YAML and the soil parameter tables |
| `soiluniverse/` | The Python package that reads, checks, and evaluates the records, and writes the data of the website |
| `explorer/` | The website |
| `tests/` | The tests of every record |
| [`docs/DESIGN.md`](docs/DESIGN.md) | How the records are built and why |

## Cite and reuse

By Andres Patrignani ([ORCID](https://orcid.org/0000-0001-5955-5877)), Soil Water Processes, Department of Agronomy, Kansas State University.

Cite this collection with [`CITATION.cff`](CITATION.cff), and the original publication of each equation and soil table you use, which is listed in
its record. This work is dedicated to the public domain ([CC0 1.0](LICENSE)).
