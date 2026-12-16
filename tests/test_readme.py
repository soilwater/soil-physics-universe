"""The README and the guide must stay true: their Python examples run, and the counts are right."""
import re

import pytest

from soiluniverse.export import ROOT


def test_examples_run(capsys):
    readme, guide = (re.findall(r"```python\n(.*?)```", (ROOT / f).read_text(encoding="utf-8"), re.S) for f in ("README.md", "docs/GUIDE.md"))
    assert len(readme) == 1 and len(guide) == 4
    exec(compile(readme[0], "README.md", "exec"), {})
    blocks = guide
    code = "\n".join(blocks)
    try:
        import torch  # noqa: F401
    except ImportError:
        code = re.sub(r".*backend=\"torch\".*\n", "", code)
    exec(compile(code, "docs/GUIDE.md", "exec"), {})
    printed = capsys.readouterr().out
    assert "11 equations:" in printed and "isothermal_vapor_conductivity" in printed


def test_counts(universe):
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    water = sum("water" in e.domains for e in universe.equations.values())
    heat = sum("heat" in e.domains for e in universe.equations.values())
    assert f"{len(universe.equations)} equations, {water} of which involve water and {heat}" in text


@pytest.mark.parametrize("name", ["README.md", "CONTRIBUTING.md", "docs/DESIGN.md", "docs/GUIDE.md"])
def test_links(name):
    """Relative links point to files that exist."""
    path = ROOT / name
    for target in re.findall(r"\]\(([^)#]+)", path.read_text(encoding="utf-8")):
        if not target.startswith("http"):
            assert (path.parent / target).exists(), target
