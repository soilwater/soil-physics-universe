"""Check every DOI in universe/references.yaml against Crossref (title and year).

Run it after adding references:  python tools/check_references.py [id ...]
It needs an internet connection, so it is not part of the automated tests.
"""
import difflib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

FILE = Path(__file__).resolve().parent.parent / "universe" / "references.yaml"


def crossref(doi, tries=5):
    for attempt in range(tries):
        try:
            url = "https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="")
            with urllib.request.urlopen(url, timeout=40) as reply:
                return json.load(reply)["message"]
        except urllib.error.HTTPError as err:
            if err.code == 404:
                return None
            time.sleep(5 * (attempt + 1))
        except OSError:
            time.sleep(5 * (attempt + 1))
    raise SystemExit(f"Crossref did not answer for {doi}")


def plain(text):
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"<[^>]+>|[‐‑–—-]", " ", text.lower()))


def main(wanted):
    references = yaml.safe_load(FILE.read_text(encoding="utf-8"))
    problems = 0
    for key, ref in references.items():
        if "doi" not in ref or (wanted and key not in wanted):
            continue
        found = crossref(ref["doi"])
        if found is None:
            problems += 1
            print(f"{key}: DOI not found: {ref['doi']}")
            continue
        title = (found.get("title") or [""])[0]
        year = found.get("issued", {}).get("date-parts", [[None]])[0][0]
        alike = difflib.SequenceMatcher(None, plain(title), plain(ref["title"])).ratio()
        if alike < 0.8 or year != ref["year"]:
            problems += 1
            print(f"{key}: compare  ours: {ref['year']} {ref['title']}\n{' ' * len(key)}      Crossref: {year} {title}")
        time.sleep(1.2)
    print(f"Done. {problems} to look at.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(set(sys.argv[1:]))
