"""
The list of countries, and a helper that finds which countries a headline mentions.

Example:
    find_countries("Australian retailer hit by ransomware")  ->  {"AU"}
"""
import json
import re
from functools import lru_cache
from pathlib import Path

DATA_FILE = Path(__file__).parent / "data" / "countries.json"

# Names that cause too many wrong matches in headlines, so we only match them
# when they are part of a longer, clearer name.
#   "Georgia" is also a US state, "Jordan" and "Chad" are first names.
AMBIGUOUS = {"Georgia", "Jordan", "Chad", "Guinea", "Niger", "Turkey"}


@lru_cache
def all_countries() -> list[dict]:
    """Every country on the map: iso2, name, lat, lng, aliases."""
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


@lru_cache
def by_iso2() -> dict[str, dict]:
    return {c["iso2"]: c for c in all_countries()}


@lru_cache
def _patterns() -> list[tuple[str, re.Pattern]]:
    """One regular expression per country, e.g. r"\b(Australia|Australian|Aussie)\b"."""
    patterns = []
    for c in all_countries():
        names = [n for n in [c["name"], *c["aliases"]] if n not in AMBIGUOUS]
        if not names:
            continue
        # Longest names first, so "South Africa" wins over "Africa"-like short forms.
        names.sort(key=len, reverse=True)
        joined = "|".join(re.escape(n) for n in names)
        # Short all-caps aliases like "UK" or "US" must match exactly in capitals,
        # otherwise the word "us" in "contact us" would count as America.
        patterns.append((c["iso2"], re.compile(rf"(?<![\w.])(?:{joined})(?![\w])", re.IGNORECASE)))
    return patterns


def find_countries(text: str) -> set[str]:
    """Return the codes of every country named in the text."""
    found = set()
    for iso2, pattern in _patterns():
        for match in pattern.finditer(text):
            word = match.group(0)
            # Reject lower-case "us" / "uk" etc: real abbreviations are written in capitals.
            if len(word.replace(".", "")) <= 3 and not word.isupper():
                continue
            found.add(iso2)
            break
    return found


def remove_countries(text: str) -> str:
    """The text with every country name blanked out (used by the AI summary check,
    so "New Zealand" isn't also counted as an unknown name "Zealand")."""
    for _, pattern in _patterns():
        text = pattern.sub(" ", text)
    return text


def iso2_from_name(name: str) -> str | None:
    """Turn a country name (as GDELT writes it, e.g. 'Australia') into its code."""
    name = (name or "").strip().lower()
    for c in all_countries():
        if name == c["name"].lower() or name in (a.lower() for a in c["aliases"]):
            return c["iso2"]
    return None
