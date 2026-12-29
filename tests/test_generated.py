"""The data of the website are current."""
from soiluniverse.export import ROOT, build


def test_generated_files_are_current(universe):
    for name, text in build(universe).items():
        assert (ROOT / name).read_text(encoding="utf-8") == text, f"{name} is out of date: python -m soiluniverse export"
