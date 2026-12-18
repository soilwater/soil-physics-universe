"""Generated files are current, and the skill for Claude is one that Claude accepts."""
import json
import re
import zipfile

from soiluniverse.export import ROOT, SKILL_DIR, SKILL_NAME, SKILL_ZIP, build


def test_generated_files_are_current(universe):
    for name, text in build(universe).items():
        assert (ROOT / name).read_text(encoding="utf-8") == text, f"{name} is out of date: python -m soiluniverse export"


def test_the_skill_archive_holds_the_current_files(universe):
    files = build(universe)
    with zipfile.ZipFile(ROOT / SKILL_ZIP) as z:
        names = z.namelist()
        assert all(n.startswith(f"{SKILL_NAME}/") for n in names), "claude.ai wants the skill folder at the top of the archive"
        for n in names:
            assert z.read(n).decode("utf-8") == files[f"plugin/skills/{n}"], f"{SKILL_ZIP} is out of date: python -m soiluniverse export"


def test_the_skill_follows_the_rules_of_claude():
    head = (ROOT / SKILL_DIR / "SKILL.md").read_text(encoding="utf-8").split("---")[1]
    fields = dict(line.split(": ", 1) for line in head.strip().splitlines())
    assert set(fields) <= {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}, "any other field fails the upload"
    assert fields["name"] == SKILL_NAME and re.fullmatch(r"[a-z0-9-]{1,64}", SKILL_NAME)
    assert len(fields["description"]) <= 1024
    for name in ("SKILL.md", "references/llms.txt", "references/references.txt"):           # the directory holds a larger file for a person to review first
        assert (ROOT / SKILL_DIR / name).stat().st_size < 262_144, f"{name} is over 256 KiB: split it in the skill"


def test_the_plugin_and_its_marketplace_agree():
    plugin = json.loads((ROOT / "plugin/.claude-plugin/plugin.json").read_text(encoding="utf-8"))
    market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
    entry = next(p for p in market["plugins"] if p["name"] == plugin["name"])
    assert entry["source"] == "./plugin" and (ROOT / "plugin/README.md").exists()
    assert len((ROOT / "plugin/README.md").read_text(encoding="utf-8").split()) >= 40
    version = re.search(r'^version = "(.+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)[1]
    assert plugin["version"] == version
