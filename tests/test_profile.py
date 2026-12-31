"""The soil profile of the website has a place for every equation."""
import json
import re

from soiluniverse.export import ROOT

STOPS = (ROOT / "explorer" / "stops.js").read_text(encoding="utf-8")
DATA = (ROOT / "explorer" / "data.js").read_text(encoding="utf-8")
EQUATIONS = json.loads(DATA[DATA.index("{"):DATA.rindex("}") + 1])["equations"]


def listed(key):
    """The names in all the lists of stops.js with this key."""
    return [name for block in re.findall(rf"\b{key}: \[([^\]]*)\]", STOPS) for name in re.findall(r'"([^"]+)"', block)]


def test_every_equation_has_a_place_in_the_profile():
    ids, topics, areas = listed("equations"), listed("topics"), listed("areas")
    lost = [e["id"] for e in EQUATIONS if not (e["id"] in ids or e["topic"] in topics or e["area"] in areas)]
    assert not lost, f"No place in explorer/stops.js for {lost}: add the topic or the ID to a process or a property"


def test_every_name_in_the_profile_exists_once():
    for key, field in (("equations", "id"), ("topics", "topic"), ("areas", "area"), ("also", "id")):
        names, known = listed(key), {e[field] for e in EQUATIONS}
        assert names and not set(names) - known, f"stops.js, {key}: {set(names) - known} match nothing"
        assert len(names) == len(set(names)), f"stops.js, {key}: a name is listed twice"
