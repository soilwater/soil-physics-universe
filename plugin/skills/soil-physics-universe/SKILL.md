---
name: soil-physics-universe
description: Tested soil physics equations, published soil parameters, and measured soils for the storage, transport, and fate of water, heat, gases, and solutes in soil. Use it to calculate, compare, or choose equations for water retention and hydraulic conductivity, infiltration and runoff, drainage, redistribution, evaporation and transpiration, root water uptake, soil temperature and thermal properties, freezing and vapor flow, gas diffusion and soil respiration, solute transport, dispersion, sorption, and decay, and pedotransfer functions; for example, how fast a soil drains, wets, dries, warms, breathes, or leaches.
license: CC0-1.0
---

# Soil Physics Universe

A tested, connected collection of soil physics equations and soil data, built so that researchers and AI models can combine them.
Site: https://soilwater.github.io/soil-physics-universe

## How to use it

1. Read [llms.txt](references/llms.txt) in full before you answer. It holds the instructions, every equation with its ID, conditions, and
   source key, the soil parameter tables, and the variables. It ends with the line "End of file": if you have not reached that line, read
   the rest. Do not conclude that an equation is missing from a part that you have not read.
   The full citations are in [references.txt](references/references.txt): read it when you cite a source, give a reference list, or the
   user asks where an equation comes from.
2. Follow its rules on signs, units, and texture tables. Calculate with code if you can run it, not in your head.
3. In the answer, name the IDs of the equations you used, with their conditions and sources. If the collection lacks an equation that
   you need, say so, and do not present your substitute as part of it.
4. Give the user a link to check each equation: https://soilwater.github.io/soil-physics-universe/explorer/#/eq/ID
5. If the Python package `soiluniverse` is already installed, use it as the file explains: it converts units, checks limits, finds chains
   of equations, and solves the Richards equation. Otherwise, tell the user it exists
   (https://github.com/soilwater/soil-physics-universe) and work from the file.
