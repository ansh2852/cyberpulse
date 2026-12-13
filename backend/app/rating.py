"""
How bad is one attack? A rating from 1 to 5.

Every attack starts at 1 and gains points from three questions. The total is capped at 5.

  How many people are affected?   over 1 million: +2     10,000 to 1 million: +1
  What was taken?                 health, ID, bank or passwords: +2
                                  home addresses or birth dates: +1
                                  only names, emails or phones: 0
  Is it still happening?          services down or a ransom demand: +1

Anything we can't find in the text counts as 0, and the card says the rating
may change as we learn more. Anyone can check a rating by hand.
"""
import re

LABELS = {1: "Minor", 2: "Low", 3: "Moderate", 4: "Serious", 5: "Severe"}

# "14 million records", "70,000 customers", "5m users", "335,000 staff"
PEOPLE_PATTERN = re.compile(
    r"(\d[\d,]*(?:\.\d+)?)\s*(million|m|billion|bn|thousand|k)?\s+"
    r"(?:\w+\s){0,2}?"  # allow a word or two in between: "14 million customer records"
    r"(?:customers|records|people|users|patients|accounts|members|staff|employees|"
    r"clients|students|individuals|australians|americans|citizens|practitioners)",
    re.IGNORECASE,
)
MULTIPLIERS = {"million": 1e6, "m": 1e6, "billion": 1e9, "bn": 1e9, "thousand": 1e3, "k": 1e3}

SERIOUS_DATA = {
    "health records": r"health|medical|patient|hospital|fertility|ivf|clinic",
    "ID documents": r"passport|driver'?s? licen[cs]e|licen[cs]e number|identity document|\bid documents?\b|medicare number|tax file",
    "bank details": r"bank|credit card|card details|financial details|payment details",
    "passwords": r"password|login details|credentials",
}
PERSONAL_DATA = {
    "home addresses": r"(?<!email )(?<!e-mail )address",  # but not "email address"
    "birth dates": r"birth ?date|date of birth|dates of birth|\bdob\b",
}
STILL_HAPPENING = r"outage|offline|\bdown\b|disrupt|shut down|halt|ransom|extort|ongoing"


def people_affected(text: str) -> int | None:
    """The biggest 'number of people' mentioned in the text, or None if there isn't one."""
    biggest = None
    for number, unit, *_ in PEOPLE_PATTERN.findall(text):
        value = float(number.replace(",", "")) * MULTIPLIERS.get((unit or "").lower(), 1)
        biggest = max(biggest or 0, int(value))
    return biggest


def data_taken(text: str) -> list[str]:
    """Plain names of the kinds of information mentioned, most serious first."""
    found = [name for name, pattern in {**SERIOUS_DATA, **PERSONAL_DATA}.items()
             if re.search(pattern, text, re.IGNORECASE)]
    return found


def people_in_words(n: int) -> str:
    """14000000 -> '14 million', 70000 -> '70,000'"""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".") + " million"
    return f"{n:,}"


def rate_attack(text: str, is_ransomware_claim: bool = False) -> dict:
    """Score one attack. Returns the rating, its label and the reasons in plain words."""
    points = 1
    reasons = []
    unknowns = []

    people = people_affected(text)
    if people is None:
        unknowns.append("how many people are affected")
    elif people >= 1_000_000:
        points += 2
        reasons.append(f"About {people_in_words(people)} people affected")
    elif people >= 10_000:
        points += 1
        reasons.append(f"About {people_in_words(people)} people affected")

    taken = data_taken(text)
    serious = [d for d in taken if d in SERIOUS_DATA]
    personal = [d for d in taken if d in PERSONAL_DATA]
    if serious:
        points += 2
        reasons.append("Sensitive information involved: " + ", ".join(serious))
    elif personal:
        points += 1
        reasons.append("Personal details involved: " + ", ".join(personal))
    else:
        unknowns.append("what information was taken")

    if is_ransomware_claim or re.search(STILL_HAPPENING, text, re.IGNORECASE):
        points += 1
        reasons.append("Still happening: services down or a ransom demand")

    rating = min(points, 5)
    return {
        "rating": rating,
        "label": LABELS[rating],
        "reasons": reasons,
        "may_change": bool(unknowns),  # the card then says "rating may change as we learn more"
        "unknown": unknowns,
        "data_taken": taken,
    }
