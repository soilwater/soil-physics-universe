# Contributing

You can help in three ways: report or fix an error, review a record, or add an equation.

## Report or fix an error

Open an issue, or email [andrespatrignani@ksu.edu](mailto:andrespatrignani@ksu.edu), with the ID of the record, what is wrong, and the page or equation number of the source.
If you know the fix, edit the record in `universe/equations/` and open a pull request.

## Review a record

Open the original publication, compare it with the record, and check

1. the form, signs, exponents, and units;
2. the assumptions, the conditions, and the recommended range;
3. the note, which should name the mistake people usually make.

If the record is right, add yourself to it and open a pull request:

```yaml
  reviewed_by: [Your Name (ORCID 0000-0000-0000-0000)]
```

Please start with these. They agree with theory or with secondary sources, but could not be compared with the original
paper:

| Record | What to confirm |
|---|---|
| `single_ring` | The constants 0.316π and 0.184π and their limits (Reynolds and Elrick, 1990) |
| `capillary_length_sorptivity` | The range of the shape factor, 1/2 to π/4, and the value 0.55 (White and Sully, 1987) |
| `swartzendruber` | The cumulative form (Swartzendruber, 1987) |
| `campbell_conductivity` | How the exponent 2b + 3 was derived (Campbell, 1974) |
| `frozen_conductivity` | The definition of the ice ratio (Lundin, 1990; Hansson et al., 2004); it was confirmed in secondary sources only |
| `johansen_conductivity`, `lu2007_conductivity`, `lu2014_conductivity`, `cote_konrad_conductivity`, `campbell_thermal_conductivity` | The coefficients. They were read in later papers that print them, not in the originals |
| `frozen_saturated_conductivity` | The form for partly frozen soil (Johansen, 1975), and the limit of 40% sand in the note of `lu2007_conductivity` |
| `heat_pulse_water_flux`, `soil_energy_balance_evaporation` | Derived or read in later papers, not compared with Wang et al. (2002) and Heitman et al. (2008) |
| `devries_conductivity`, `clear_sky_emissivity` | The shape factors and weights (de Vries, 1963); the coefficient 1.24 (Brutsaert, 1975) |
| `freezing_head` | The surface tension ratio of 2.2 in the note (Koopmans and Miller, 1966) |
| `moisture_wave_diffusivity`, `moisture_wave_velocity` | Derived here. Whether they were published before, and whether they work in the field |
| `moldrup_campbell_gas`, `swlr_gas`, `jin1996` in `millington_quirk_1960_gas` | The coefficients 2, 0.04 and 2 + 3/b; the factor 2.1; which model did better |
| `gas_diffusivity_air` and the diffusivities in the set `gases` | The values and the exponent 1.81 (Massman, 1998). They agree within a few percent with handbook values for CO2, O2, and CH4; handbook values of NH3 vary between 0.20 and 0.24 cm² s⁻¹ at 0 °C |
| `lloyd_taylor_factor`, `koc_from_kow`, `gus_index`, `exchangeable_sodium` | The coefficients, which could not be read in the original |
| `chamber_flux_hutchinson_mosier`, `convective_lognormal` | The published form; both were derived again and tested |
| `solute_step_first_type`, `solute_step_third_type` | Agreement with van Genuchten and Alves (1982). They satisfy the equation and the mass balance in the tests |
| `surface_vapor_flux`, `soil_surface_resistance` | The published forms (Saito et al., 2006; van de Griend and Owe, 1994). They were read in later papers; one prints 0.3565 instead of 0.3563 |
| `root_uptake_flux_potential` | The form in De Jong van Lier et al. (2008). It was derived here and agrees within 5% with a simulation of a loam that dries around a root; a later paper prints squares inside the logarithm |
| `drainage_characteristic` | The attribution to Sisson et al. (1980) |
| `leaf_drip_energy_height`, `rain_kinetic_energy`, `splash_parameter`, `ventilation_factor` | The coefficients and limits (Brandt, 1990; van Dijk et al., 2002; Mundo et al., 1995; Ranz and Marshall, 1952), read in later papers |
| `crop_interception`, `canopy_saturation_rain`, `gash_interception` | The published forms, read in later papers and in the manual of SWAP. The equations of Gash were also derived again from the water balance of the canopy |
| `evaporation_efficiency_cosine` with the values of Lee and Pielke, `surface_humidity_moisture`, `evaporation_efficiency_thin_layer`, `thin_layer_moisture_scale`, `evaporation_efficiency_weather` | The published forms (Lee and Pielke, 1992; Noilhan and Planton, 1989; Komatsu, 2003; Fisher et al., 2008), read in Merlin et al. (2011, 2016) and Wang et al. (2019) |
| `evaporation_efficiency_logistic`, `evaporation_reduction_moisture` | Derived here. The logistic curve stays within 0.05 of the full model of Merlin et al. (2016) in one test; whether it works in the field |
| `capillary_limited_evaporation`, `evaporation_effective_conductivity`, `capacitor_leakage`, `jensen_haise` | The published forms and coefficients (Lehmann et al., 2018; Assouline and Or, 2014; Jensen and Haise, 1963), read in Or and Lehmann (2019) |
| `ritchie_daily_evaporation`, `two_stage_evaporation`, `stage2_coefficient_conductivity` | The equations of Ritchie (1972), read in Ritchie (1998), the source code of DSSAT, and the manual of REMM, which reprints the table of soils |
| `power_calibration` | Where the intercept sits in the fit of Patrignani et al. (2022), who print a + (b√ε)^c. The record has it inside the power, (a + b√ε)^c, as in Eq. 14 of Schaap et al. (1997), because the printed coefficients give no water at the permittivity of air-dry soil only in that form |
| `field_capacity_nachabe` | The units of K_s in Table 1 of Nachabe (1998). Its values for sand and loam follow with K_s of 21 and 0.68 mm/h; the tables of Rawls et al. have these numbers in cm/h. The drainage rate of 0.05 mm per day is quoted by Assouline and Or (2014) |
| `ritchie_soil_evaporation_below_canopy` | The form printed in Ritchie (1998). The record follows subroutine PSE in the source code of DSSAT, which divides the potential evapotranspiration by 1.1 above a leaf area index of 1 |
| `tanner_sinclair`, `transpiration_efficiency_coefficient`, `daytime_vapor_pressure_deficit` | The original derivation of Tanner and Sinclair (1983), read in Sinclair and Ghanem (2020) and Stöckle et al. (2003) |
| `rain_kinetic_energy_brown_foster`, `fall_cone_strength`, `pressure_sinkage`, `frost_index`, `aerodynamic_resistance_stability` | The coefficients (Brown and Foster, 1987; Hansbo, 1957; Bekker, 1960; Nelson and Outcalt, 1987; Choudhury et al., 1986), read in later papers |
| `gardner_russo_retention`, `hutson_cass_retention`, `farrell_larson_retention`, `zhang_van_genuchten_retention`, `haverkamp_log_retention`, `kosugi_air_entry_retention` | The published forms, read in Leij et al. (1997) |
| `ring_infiltration_transient`, `ring_infiltration_steady`, `ring_transient_time` | The published forms (Haverkamp et al., 1994; Lassabatere et al., 2006), read in Fernández-Gálvez et al. (2019). They agree with `haverkamp_infiltration` |
| `field_capacity_clay`, `residual_water_content_clay`, `soil_resistance_power` | The coefficients (Noilhan and Mahfouf, 1996; Brisson and Perrier, 1991; Sun, 1982), read in later papers |
| `midplane_concentration`, `cation_ratio_stability`, `exchangeable_dispersive`, `soil_moisture_index`, `conductivity_ec_temperature` | The published forms (Yong and Warkentin; Rengasamy and Marchuk, 2011; Bennett et al., 2016; Hunt et al., 2009; Stogryn, 1971), read in later papers |

Also unconfirmed: the conductivity of soil constituents in `soils.yaml` and the default specific heats, which are common handbook values;
the recommended temperature ranges in `water_density`, `latent_heat_vaporization`, and
`saturation_vapor_pressure`, and the permittivity range in `topp`.

## Add an equation

1. Add a record to the file of its topic in `universe/equations/`. Copy a similar record and edit it.
2. Use the IDs in `universe/variables.yaml`. Add a variable only if the quantity is new. A parameter that
   belongs to one model gets its own ID, even if papers print the same symbol.
3. Write the expression with `+ - * / **`, the functions `exp log log10 sqrt abs sin cos tan acos erfc E1 K0 K1 max min`,
   `sum(x)`, `rank(x)`, and `count(x)` for the classes of an input given as a list, and
   `Piecewise((value, condition), ..., (value, True))`. Derivatives are `D(y, x)`, integrals
   `Integral(f, x, a, b)`, and unspecified functions `K(h)`.
4. Give at least one test whose expected value does not come from this code. `kind` is `published`, `exact`
   (a limit or identity), or `hand`.
5. Add the source to `universe/references.yaml` and run `python tools/check_references.py your_id`.
6. Run `python -m soiluniverse export`, then `python -m pytest`. If a test says that the equation has no place in the
   soil profile, add its topic or its ID to `explorer/stops.js`.

Rules that keep the universe consistent:

- If coefficients have units that depend on an exponent, normalize them, and give the published form in the note.
- If a regression holds only in fixed units, declare them in `units`.
- `requires` is for limits outside which the equation is meaningless. `valid` is for the recommended range.
- Write descriptions and notes in your own words.
- Name a variable by the quantity alone: no source, no model that uses it, and not how it was obtained (fitted,
  measured). A parameter that belongs to one model has `model:` and starts with the name of that model in
  `universe/models.yaml`, as in "van Genuchten n".
- Name an equation by what it gives, and if needed what from, as in "Reference evapotranspiration from temperature".
  No parentheses. The name the field uses for the method, such as Green-Ampt or FAO-56 Penman-Monteith, goes in
  `known_as`; the source goes in `source`. Two equations may share a name only if `known_as` tells them apart.
- Reuse a variable only for the same quantity: the same meaning and surface (reference grass, crop, bare soil),
  per the same thing (area of ground, area of leaf), the same kind (rate, total, amount in one step), and the
  same sign. Only the method may differ. A modified form of a quantity, such as transpiration limited by nitrogen,
  is a new variable with `state_of`. A constant that differs between models is a parameter with a default.
- Never change the ID of a published record.

Records are worth adding when they help to solve a research problem. What stays out is listed in
[docs/DESIGN.md](docs/DESIGN.md#what-stays-out).

All fields are described in [docs/DESIGN.md](docs/DESIGN.md#4-the-record).
