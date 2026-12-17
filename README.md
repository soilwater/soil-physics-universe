# Soil Physics Universe

A tested, connected collection of soil physics equations and soil data for the storage, transport, and fate of water, heat, gases, and solutes, built so that researchers and AI models can combine them.

The collection has 579 equations, 444 of which involve water and 145 heat, 127 gases, and 61 solutes. Each equation is a record with its units,
assumptions, limits, source, and tests, and is linked to the others through shared variables. Together with published soil properties, the
records are building blocks that can be combined to solve problems in soil physics and vadose zone hydrology.

**[Browse the equations, the map, and the soil data](https://soilwater.github.io/soil-physics-universe/)**

> **Review status.** The records were written with AI assistance and pass automated tests, but no record has been signed off by a person yet.
> [Help review them](CONTRIBUTING.md#review-a-record).

## Use it with an AI model

**Claude:** add the skill once, then ask your soil physics questions as usual. Claude reads the collection by itself when a question needs it.
On the web or in the desktop app, [download the skill](https://soilwater.github.io/soil-physics-universe/soil-physics-universe-skill.zip) and upload it
under Customize, Skills (code execution must be on). In Claude Code, type `/plugin marketplace add soilwater/soil-physics-universe`, then
`/plugin install soil-physics-universe@soilwater`.

**ChatGPT or another chat:** [download `llms.txt`](https://soilwater.github.io/soil-physics-universe/llms.txt), attach it to a chat, and ask your question. That one file holds the
instructions, every equation, and the soil parameter tables. Attach it rather than pasting its address, because some chats read only the first
part of a long page.

**Claude Code, Codex, or another AI tool on your computer:** ask it to install the Python package below and to read the whole `llms.txt`. It can
then compute with the equations.

[Prompts to copy](https://soilwater.github.io/soil-physics-universe/explorer/#/use)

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
| [`llms.txt`](llms.txt) | Instructions, equations, parameter tables, and variables in one file for AI models |
| [`universe.json`](universe.json) | The full records, for any programming language |
| `universe/` | The records in YAML, the parameter tables, and measured soils |
| `soiluniverse/` | The Python package that evaluates and combines the equations |
| `explorer/` | The website |
| `plugin/` | The skill for Claude, as a plugin; `soil-physics-universe-skill.zip` is the same skill for upload |
| [`docs/`](docs/GUIDE.md) | The guide and the [design](docs/DESIGN.md) |

## Cite and reuse

By Andres Patrignani ([ORCID](https://orcid.org/0000-0001-5955-5877)), Soil Water Processes, Department of Agronomy, Kansas State University.

Cite this collection with [`CITATION.cff`](CITATION.cff), and the original publication of each equation and soil table you use, which is listed in
its record. This work is dedicated to the public domain ([CC0 1.0](LICENSE)). The data of others in `universe/data/` keep their own terms: GSHP is
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) (Gupta et al., 2022) and requires attribution; UNSODA is in the public domain.
