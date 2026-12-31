"""The README must stay true: its Python example runs, and the counts are right."""
import re

import pytest

from soiluniverse.export import ROOT


def test_example_runs(capsys):
    blocks = re.findall(r"```python\n(.*?)```", (ROOT / "README.md").read_text(encoding="utf-8"), re.S)
    assert len(blocks) == 1
    exec(compile(blocks[0], "README.md", "exec"), {})
    assert "vg_mualem" in capsys.readouterr().out


def test_counts(universe):
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    water = sum("water" in e.domains for e in universe.equations.values())
    heat = sum("heat" in e.domains for e in universe.equations.values())
    assert f"{len(universe.equations)} equations, {water} of which involve water and {heat}" in text


@pytest.mark.parametrize("name", ["README.md", "CONTRIBUTING.md", "docs/DESIGN.md"])
def test_links(name):
    """Relative links point to files that exist."""
    path = ROOT / name
    for target in re.findall(r"\]\(([^)#]+)", path.read_text(encoding="utf-8")):
        if not target.startswith(("http", "mailto:")):
            assert (path.parent / target).exists(), target
