"""Rebuild the tables in universe/data from the original downloads. Needed only to change what they contain.

    python tools/build_datasets.py gshp   WRC_dataset_surya_et_al_2021_final.csv    (doi 10.5281/zenodo.6640246)
    python tools/build_datasets.py unsoda unsoda.mdb                                (doi 10.15482/USDA.ADC/1173246)

Needs pandas, and for UNSODA also pyodbc with the Microsoft Access driver (Windows).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent.parent / "universe" / "data"


def write(table, name):
    for column in table.select_dtypes("number"):
        table[column] = table[column].map(lambda x: "" if pd.isna(x) else f"{x:.5g}")
    table.to_csv(OUT / name, index=False, lineterminator="\n", encoding="utf-8")
    print(f"{name}: {len(table)} rows, {(OUT / name).stat().st_size / 1e6:.2f} MB")


def texture_or_blank(table, sand, silt, clay):
    """Fractions that do not add up to 100% within 2% are errors in the source."""
    bad = ~(table[sand] + table[silt] + table[clay]).between(98, 102) | (table[[sand, silt, clay]] < 0).any(axis=1)
    table.loc[bad, [sand, silt, clay]] = np.nan


def gshp(path):
    soils = pd.read_csv(path, low_memory=False, encoding="latin1").groupby("layer_id").first()
    soils = soils[(soils.data_flag == "good quality estimate") & (soils.thetar < soils.thetas)].copy()
    texture_or_blank(soils, "sand_tot_psa", "silt_tot_psa", "clay_tot_psa")
    soils.loc[soils.source_db == "Florida_database", "ksat_lab"] *= 24     # stored in cm/h, see the Zenodo page
    write(pd.DataFrame({
        "id": soils.index, "texture": soils.tex_psda.where(soils.sand_tot_psa.notna()).str.lower(),
        "climate": soils.climate_classes.str.lower(), "database": soils.source_db, "reference": soils.reference,
        "latitude": soils.latitude_decimal_degrees, "longitude": soils.longitude_decimal_degrees,
        "top_cm": soils.hzn_top, "bottom_cm": soils.hzn_bot,
        "f_sand": soils.sand_tot_psa, "f_silt": soils.silt_tot_psa, "f_clay": soils.clay_tot_psa, "f_oc": soils.oc,
        "rho_b": soils.db_od, "K_s": soils.ksat_lab, "theta_r": soils.thetar, "theta_s": soils.thetas,
        "alpha_vg": soils.alpha, "n_vg": soils.n}), "gshp.csv")


def unsoda(path):
    import pyodbc
    cursor = pyodbc.connect(f"Driver={{Microsoft Access Driver (*.mdb, *.accdb)}};DBQ={path};ReadOnly=1").cursor()

    def table(name):
        cursor.execute(f"select * from [{name}]")
        return pd.DataFrame.from_records(cursor.fetchall(), columns=[c[0] for c in cursor.description])

    sizes = table("particle_size").dropna()

    def finer_than(size, code):
        """Mass fraction finer than `size` (um); interpolated on the logarithm of size, never extrapolated."""
        s = sizes[(sizes.code == code) & (sizes.particle_size > 0)].sort_values("particle_size")
        if s.empty or not s.particle_size.min() <= size <= s.particle_size.max():
            return np.nan
        return 100 * np.interp(np.log(size), np.log(s.particle_size), s.particle_fraction)

    soils = table("general").merge(table("soil_properties"), on="code").sort_values("code")
    clay = soils.code.map(lambda c: finer_than(2, c))
    fine = soils.code.map(lambda c: finer_than(50, c))
    texture = soils.texture.str.lower().replace({"silty loam": "silt loam", "sandy": "sand", "sandy laom": "sandy loam"})
    out = pd.DataFrame({
        "id": soils.code, "texture": texture, "series": soils.series, "location": soils.location,
        "top_cm": soils.depth_upper, "bottom_cm": soils.depth_lower,
        "f_sand": 100 - fine, "f_silt": fine - clay, "f_clay": clay, "f_om": soils.OM_content,
        "rho_b": soils.bulk_density, "rho_s": soils.particle_density, "phi": soils.porosity,
        "K_s": soils.k_sat, "theta_s": soils.theta_sat})
    texture_or_blank(out, "f_sand", "f_silt", "f_clay")
    out[["series", "location"]] = out[["series", "location"]].replace(r"\s+", " ", regex=True)
    write(out, "unsoda.csv")

    points = []
    for place in ("lab", "field"):
        for branch in ("drying", "wetting"):
            for pair, x, y in (("h-t", "preshead", "theta"), ("h-k", "preshead", "conductivity"), ("t-k", "theta", "conductivity")):
                t = table(f"{place}_{branch}_{pair}").dropna(subset=[x, y])
                points.append(pd.DataFrame({
                    "id": t.code, "place": place, "branch": branch,
                    "h": 0.0 - t.preshead if x == "preshead" else np.nan,
                    "theta": t.theta if "theta" in (x, y) else np.nan, "K": t.conductivity if y == "conductivity" else np.nan}))
    points = pd.concat(points, ignore_index=True)
    points = points[~(points.h < -1e7) & ~(points.K <= 0) & ~(points.theta > 1)].copy()      # impossible or unusable values
    write(points.drop_duplicates(), "unsoda_points.csv")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    {"gshp": gshp, "unsoda": unsoda}[sys.argv[1]](sys.argv[2])
