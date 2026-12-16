"""Published tables reproduced from the records."""
import pytest

# Saxton and Rawls (2006), table by texture class at 2.5% organic matter:
# sand %, clay %, theta at 1500 kPa, at 33 kPa, at saturation, Ks in mm/h
SAXTON_RAWLS = {
    "sand": (88, 5, 0.05, 0.10, 0.46, 108.1), "loamy sand": (80, 5, 0.05, 0.12, 0.46, 96.7),
    "sandy loam": (65, 10, 0.08, 0.18, 0.45, 50.3), "loam": (40, 20, 0.14, 0.28, 0.46, 15.5),
    "silt loam": (20, 15, 0.11, 0.31, 0.48, 16.1), "silt": (10, 5, 0.06, 0.30, 0.48, 22.0),
    "sandy clay loam": (60, 25, 0.17, 0.27, 0.43, 11.3), "clay loam": (30, 35, 0.22, 0.36, 0.48, 4.3),
    "silty clay loam": (10, 35, 0.22, 0.38, 0.51, 5.7), "silty clay": (10, 45, 0.27, 0.41, 0.52, 3.7),
    "sandy clay": (50, 40, 0.25, 0.36, 0.44, 1.4), "clay": (25, 50, 0.30, 0.42, 0.50, 1.1),
}


@pytest.mark.parametrize("texture", SAXTON_RAWLS)
def test_saxton_rawls_table(universe, texture):
    sand, clay, dry, wet, full, ks = SAXTON_RAWLS[texture]
    soil = {"f_sand": sand / 100, "f_clay": clay / 100, "f_om": 0.025}
    t1500 = universe.evaluate("saxton_rawls_1500", **soil).value
    t33 = universe.evaluate("saxton_rawls_33", **soil).value
    ts = universe.evaluate("saxton_rawls_theta_s", theta_33=t33, **soil).value
    b = universe.evaluate("saxton_rawls_b", theta_33=t33, theta_1500=t1500).value
    got = universe.evaluate("saxton_rawls_ks", theta_s=ts, theta_33=t33, b_c=b).to("mm h-1").value
    assert (round(t1500, 2), round(t33, 2), round(ts, 2)) == (dry, wet, full)
    assert got == pytest.approx(ks, abs=0.051)


@pytest.mark.parametrize("celsius, viscosity", [(0, 1791.5), (10, 1307.0), (25, 890.2), (30, 797.3), (40, 652.7)])
def test_kestin_table(universe, celsius, viscosity):
    """Kestin et al. (1978), table 7, in micropascal seconds."""
    assert universe.evaluate("water_viscosity", T=(celsius, "degC")).value * 1e6 == pytest.approx(viscosity, rel=5e-4)


@pytest.mark.parametrize("celsius, tension", [(5, 74.95), (10, 74.23), (25, 71.99), (30, 71.20)])
def test_vargaftik_table(universe, celsius, tension):
    """Vargaftik et al. (1983), table 1, in mN/m. The equation is a fit to the table; they differ by 0.014 at 25 °C."""
    assert universe.evaluate("surface_tension", T=(celsius, "degC")).to("mN m-1").value == pytest.approx(tension, abs=0.015)
