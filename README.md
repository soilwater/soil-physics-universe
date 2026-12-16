# Soil Physics Universe

A machine-readable collection of soil physics equations and soil data for the storage and transport of water, heat, gases, and solutes, built for
researchers and AI models.

The collection has 363 equations, 261 of which involve water and 100 heat, 80 gases, and 58 solutes. Each equation is a record with its units,
assumptions, limits, source, and tests, and is linked to the others through shared variables. Together with published soil properties, the
records are building blocks that can be combined to solve problems in soil physics and vadose zone hydrology.

**[Browse the equations, the map, and the soil data](https://soilwater.github.io/soil-physics-universe/)**

> **Review status.** The records were written with AI assistance and pass automated tests, but no record has been signed off by a person yet.
> [Help review them](CONTRIBUTING.md#review-a-record).

## Use it with an AI model

Give the model [`llms.txt`](llms.txt). That one file holds the instructions, every equation, and every variable. A model that can run Python can
also compute with them.

## Use it in Python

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

The [guide](docs/GUIDE.md) has more examples, the tests, and the known limits.

## What is in it

| File or folder | Content |
|---|---|
| [`llms.txt`](llms.txt) | Instructions, equations, and variables in one file for AI models |
| [`universe.json`](universe.json) | The full records, for any programming language |
| `universe/` | The records in YAML, the parameter tables, and measured soils |
| `soiluniverse/` | The Python package that evaluates and combines the equations |
| `explorer/` | The website |
| [`docs/`](docs/GUIDE.md) | The guide and the [design](docs/DESIGN.md) |

## Cite and reuse

By Andres Patrignani ([ORCID](https://orcid.org/0000-0001-5955-5877)), Soil Water Processes, Department of Agronomy, Kansas State University.

Cite this collection with [`CITATION.cff`](CITATION.cff), and the original publication of each equation and soil table you use, which is listed in
its record. This work is dedicated to the public domain ([CC0 1.0](LICENSE)). The data of others in `universe/data/` keep their own terms: GSHP is
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) (Gupta et al., 2022) and requires attribution; UNSODA is in the public domain.
