# Soil Physics Universe for Claude

A skill that gives Claude the Soil Physics Universe: a tested, connected collection of soil physics equations and soil data for the storage,
transport, and fate of water, heat, gases, and solutes, built so that researchers and AI models can combine them.

Once it is added, ask Claude your soil physics question as usual, for example how long a loam profile takes to drain, or how warm the soil
is at 10 cm at noon. Claude reads the collection by itself, names the equations it uses with their conditions and sources, and links
each one so you can check it.

The skill holds one file, `skills/soil-physics-universe/references/llms.txt`, the same file that the site offers for AI models. Do not edit
it here: it is generated from the records with `python -m soiluniverse export`, and the tests fail if it falls behind.

- Site: https://soilwater.github.io/soil-physics-universe
- Code, records, and the Python package: https://github.com/soilwater/soil-physics-universe
- License: CC0 1.0 (public domain). Cite the original publication of each equation you use.

The skill sends nothing anywhere and collects no data.
