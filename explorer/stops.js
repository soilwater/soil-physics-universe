// What the soil profile shows, and which equations belong to each part. This is the only file to edit when equations or processes are added.
//
// An equation goes to the first of these that names it: a stop that lists its ID under `equations`, its topic under `topics`, or its subject
// area under `areas`. So a new equation with a topic or an area listed here appears by itself. tests/test_profile.py fails if one has no
// place, or if a name here matches nothing.
//
// An equation that matters in a second place can be listed there under `also`.
//
// Processes are arrows, in the order of the walk that follows a raindrop; those with walk: false stand apart from it. Properties are dots.
// at: the name, in percent of the picture (left: it stands left of that point). see: the middle of the part that stays lit, and reach: its
// half-width and half-height. lines: of a property that is everywhere in the soil, all of which lights up when it is chosen. arrows: points along each arrow, tail first, in percent. width: of the arrows. tail: how strong the tail of an arrow is, for those whose start matters (faint without it). color: water, heat, gas, or solute.
const STOPS = [
  { name: "Precipitation", text: "Rain falls on the crop and the soil. The size and speed of its drops decide how hard they hit.", color: "water",
    at: [18.6, 6], see: [17.4, 10], reach: [7, 14], width: 0.8, arrows: [[[15.6, 0.5], [15.2, 11]], [[17.4, 0.5], [17, 14]], [[19.2, 10], [18.9, 18]]],
    topics: ["Raindrops", "Snow"], equations: ["rain_from_rate"] },
  { name: "Interception", text: "Leaves and residue hold part of the rain. It evaporates from there, or drips and runs down to the soil.", color: "water",
    at: [28.4, 11.5], see: [25.2, 15], reach: [7, 16], width: 0.8, arrows: [[[24.2, 0.5], [24.4, 8.5]], [[26.2, 11], [28.6, 14.5], [29.4, 23]]],
    areas: ["Interception"] },
  { name: "Splash", text: "Drops that hit bare soil break up its aggregates and throw particles and water into the air.", color: "water",
    at: [34.8, 21], see: [32.8, 26], reach: [6, 9], width: 0.55, arrows: [[[32.6, 27], [31.8, 22.4], [30.6, 24.6]], [[33, 27], [33.8, 21.8], [35.2, 24.8]]],
    topics: ["Impact of drops", "Energy of rain and drip"] },
  { name: "Runoff and erosion", text: "Water that arrives faster than the soil can take it runs off along the surface and carries soil away.", color: "water",
    at: [48.9, 24.8], see: [50, 28], reach: [6, 8], width: 1, arrows: [[[46.6, 28.6], [49, 27.9], [51, 28.8], [53.6, 28.6]]],
    areas: ["Erosion"], topics: ["Surface flow"],
    equations: ["curve_number_runoff", "curve_number_dry", "curve_number_wet", "curve_number_average", "curve_number_impervious", "saturation_excess_runoff", "antecedent_precipitation_index"] },
  { name: "Infiltration", text: "The rest enters along the whole surface, fast at first and then more slowly as the soil wets.", color: "water",
    at: [27.6, 35.4], see: [32, 36], reach: [21, 11], width: 1, tail: 0.4, arrows: [[[13.4, 30.5], [13.4, 40]], [[26, 30.5], [26, 41]], [[34.6, 30.5], [34.6, 41]], [[46.4, 30.5], [46.4, 41]], [[51, 30.5], [51, 40]]],
    areas: ["Infiltration"], equations: ["infiltration_from_rain", "infiltration_from_rate", "flux_from_infiltration_rate"] },
  { name: "Macropore flow", text: "Worm channels, old root channels, and cracks are empty most of the time. They conduct water only when the soil around them is at or near saturation, or when free water ponds above them. Then a few wide channels can carry most of the flow and bypass the soil between them.", color: "water",
    at: [54.6, 46.5], left: true, see: [55.4, 50], reach: [7, 19], width: 0.8, tail: 0.4, arrows: [[[55.15, 38], [55.55, 43.5], [55.3, 47.6], [55.75, 54.5]]],
    topics: ["Preferential flow"], equations: ["poiseuille", "tube_velocity"] },
  { name: "Redistribution", text: "Inside the soil, water keeps moving from high to low total potential: down, sideways, and back up as the soil above dries.", color: "water",
    at: [29.6, 59], see: [28, 62], reach: [9, 16], width: 1.1, arrows: [[[27, 60], [26.6, 74]], [[28.4, 71], [28.8, 55.5]], [[25.4, 65], [21, 66.4], [18.6, 65.4]]],
    areas: ["Water flow"], equations: ["drainage_characteristic"] },
  { name: "Drainage and leaching", text: "Water that passes below the roots drains to the water table and carries dissolved salts and nitrate with it.", color: "water",
    at: [32.8, 89.4], see: [30.8, 89], reach: [9, 12], width: 1.2, arrows: [[[28.8, 79], [28.8, 97]], [[31.6, 81], [31.6, 98.5]]],
    topics: ["Drainage", "Solute leaching"], equations: ["drainage_from_rate", "flux_from_drainage_rate", "hooghoudt", "leaching_fraction"] },
  { name: "Root uptake and transpiration", text: "Roots take up water, and leaves lose it as vapor while they take in carbon dioxide. Dry air speeds the loss.", color: "water",
    at: [41.4, 4.6], see: [39.6, 25], reach: [7, 30], width: 0.95, arrows: [[[35.6, 50], [38.2, 41], [39.4, 31], [39.6, 16], [39.8, 1.5]], [[43.4, 48], [40.8, 40], [39.8, 33]]],
    topics: ["Root water uptake", "Crop growth and transpiration", "Dual crop coefficient", "Crop evapotranspiration"],
    equations: ["water_stress_coefficient", "depletion_fraction", "available_water_from_depletion", "root_zone_depletion", "yield_response", "crop_evapotranspiration"] },
  { name: "Evaporation", text: "The bare surface loses water as vapor, at first as fast as the weather allows, then more slowly as the soil dries.", color: "water",
    at: [48.8, 15.5], see: [46, 20], reach: [6, 17], width: 0.85, tail: 0.6, arrows: [[[43.4, 29.8], [43.9, 25], [43.2, 19.5], [44, 13]], [[45.8, 29.8], [46.4, 24], [45.9, 17], [47, 10]]],
    areas: ["Evaporation, drainage, uptake", "Soil evaporation"],
    equations: ["total_evaporable_water", "readily_evaporable_water", "evaporation_reduction", "soil_evaporation_coefficient", "evaporation_depletion", "dual_evaporation",
      "exposed_wetted_fraction", "initial_crop_coefficient", "ritchie_soil_evaporation_below_canopy", "soil_moisture_drydown"] },
  { name: "Energy balance", text: "Radiation from the sun supplies the energy that evaporates water, warms the air, and warms the soil.", color: "heat",
    at: [5.2, 5], see: [4, 14], reach: [8, 18], width: 1.1, arrows: [[[1.4, 2], [3.4, 26]], [[5.4, 25], [5, 11]]],
    topics: ["Surface energy balance", "Weather data"],
    equations: ["daytime_temperature", "crop_albedo", "crop_albedo_maturity", "equilibrium_evaporation_ritchie", "ritchie_potential_evapotranspiration"] },
  { name: "Heat and temperature", text: "Heat moves down by day and back up at night. The daily change of temperature fades and lags with depth.", color: "heat",
    at: [5, 46.5], see: [4, 40], reach: [8, 17], width: 1.1, arrows: [[[3.2, 31.5], [3.8, 36], [2.8, 41], [3.4, 51]]],
    areas: ["Heat", "Temperature, vapor, ice"] },
  { name: "Gases", text: "Roots and microbes use oxygen and release carbon dioxide, which move between the soil and the air.", color: "gas", walk: false,
    at: [20.9, 34.6], see: [18.8, 30], reach: [5, 12], width: 0.8, arrows: [[[19.7, 39], [19.5, 31], [19.9, 21]], [[17.7, 22.5], [17.9, 30], [17.5, 38.5]]],
    areas: ["Gases"] },
  { name: "Solutes", text: "Salts and nutrients move with water along the whole profile, stick to the solids, and can build up at the surface.", color: "solute", walk: false,
    at: [63.2, 60], see: [61, 60], reach: [9, 20], width: 0.9, arrows: [[[59.6, 52], [60.3, 58], [59.3, 64], [59.8, 71]], [[61.6, 63], [62, 56], [61.4, 47]]],
    areas: ["Solutes"] },

  { name: "Basic properties", text: "How much of the soil is solid, water, and air.", at: [18.4, 42.6], see: [16.4, 42.6], reach: [6, 11], areas: ["Basic properties"] },
  { name: "Water content sensing", text: "How sensors turn an electrical or neutron signal into water content.", at: [30.4, 48.8], see: [26.4, 48.8], reach: [8, 11], areas: ["Water content sensing"] },
  { name: "Soil mechanics", text: "Stress below wheels, compaction, and the limits for roots and tillage.", at: [59.6, 36], see: [62.3, 31], reach: [9, 20], areas: ["Soil mechanics"] },
  { name: "Pedotransfer functions", text: "Hydraulic properties estimated from texture, bulk density, and organic matter.", at: [9, 57.5], reach: [9, 13], areas: ["Pedotransfer functions"] },
  { name: "Water retention", text: "How much water the pores hold at each matric potential.", at: [39, 67], left: true, see: [44.6, 70.5], reach: [10, 19], areas: ["Water retention"] },
  { name: "Hydraulic conductivity", text: "How easily the water-filled pores let water through. Many of its models treat the pores as tubes that follow Poiseuille's law.", at: [54.3, 74], see: [48.6, 70.5], reach: [10, 19], areas: ["Hydraulic conductivity"], also: ["poiseuille"] },
  { name: "Water potential", text: "Soil water has a potential at every point. Each isoline joins points of equal total potential, and water moves across them from high to low: down after rain, as here, and up when the surface dries.",
    at: [6, 72.4], see: [12, 70], reach: [9, 13], areas: ["Water potential"],
    lines: [[[0, 38.5], [18, 38.8], [24, 40], [45, 39], [72, 39.5]], [[0, 50.8], [17, 51.4], [25, 54.6], [45, 54], [60, 53.4], [72, 54]],
      [[0, 61.4], [17, 61.4], [20.6, 62.6], [22, 66], [23.4, 71], [27, 75.4], [36, 76.6], [57, 69.6], [72, 68.6]], [[0, 72.2], [6, 72.4], [17, 74], [24, 82.4], [31, 86], [45, 86.6], [72, 83]]] },
];
