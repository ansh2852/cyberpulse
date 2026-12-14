"""
How bad is one attack for ordinary people? A rating from 1 to 5.

Every attack starts at 1 and gains points from five questions. The total is capped at 5.

  Who was hit?                    a health, power, water or transport service
                                  that is disrupted (hospital systems down,
                                  ambulances diverted, power cut): +2
                                  any other essential service (government,
                                  bank, telecoms, school, or one of those
                                  above with no disruption): +1
  How many people?                over 1 million: +2     10,000 to 1 million: +1
  What was taken?                 health, ID, bank details or passwords: +2
                                  home addresses, birth dates or identities: +1
  Is it hurting people right now? services down, systems shut, people locked out: +1
  How big is the story?           reported by 5 or more news sites: +1

Two kinds of story are handled differently:
  - Claims posted by criminal groups aren't confirmed, so they stop at 3. For a claim
    we use the victim's industry and how much data the criminals say they took,
    instead of the number of people.
  - Stories that aren't an attack on anyone (police arrests, reports, advice) stay at 1.
  - Security holes get +2 when attackers are already using them, +1 if called critical.

Anything we can't find in the text counts as 0, and the card says the rating
may change as we learn more. Anyone can check a rating by hand.
"""
import re

LABELS = {1: "Minor", 2: "Low", 3: "Moderate", 4: "Serious", 5: "Severe"}
CLAIM_LIMIT = 3          # an unconfirmed claim never goes above this
WIDELY_REPORTED = 5      # this many different news sites makes it a big story


def has(pattern: str, text: str) -> bool:
    return bool(re.search(pattern, text, re.IGNORECASE))


# ---- 1. Who was hit?
ESSENTIAL_SERVICES = (
    r"hospital|clinic|pharmac|healthcare|medical cent|health ?(service|system|board|department)|\bnhs\b|government|ministry|parliament|council|"
    r"city of|county|state of|federal|\bagenc(y|ies)\b|department|pentagon|military|army|navy|defen[cs]e|"
    r"cyber command|police|court|\benergy\b|electricity|power (grid|company|plant)|utility|utilities|water (supply|utility|company)|"
    r"\bgas\b|airport|airline|\brail|railway|\bport of|\bbank\b|credit union|insurer|insurance|pension|"
    r"retirement|telecom|telco|mobile network|school|universit|college|supermarket"
)
# The services people need to stay safe and healthy. When one of these stops working it counts
# double, because the outage can put lives at risk. A data leak at an energy company doesn't:
# the lights stay on.
LIFE_CRITICAL = (
    r"hospital|clinic|pharmac|healthcare|medical cent|health ?(service|system|board|department)|\bnhs\b|"
    r"ambulance|emergency services|\benergy\b|electricity|power (grid|company|plant)|"
    r"water (supply|utility|company)|\bgas\b|airport|airline|\brail|railway|\bport of"
)
# ransomware.live gives each victim an industry. These are the essential ones.
ESSENTIAL_SECTORS = {"healthcare", "government & defense", "financial services", "energy", "transportation",
                     "education", "telecommunication", "public sector"}

# ---- 2. How many people?
# "14 million records", "70,000 customers", "500,000 passengers"
PEOPLE_PATTERN = re.compile(
    r"(\d[\d,]*(?:\.\d+)?)\s*(million|m|billion|bn|thousand|k)?\s+"
    r"(?:\w+\s){0,2}?"  # allow a word or two in between: "14 million customer records"
    r"(?:customers|records|people|users|patients|accounts|members|staff|employees|clients|students|"
    r"individuals|australians|americans|citizens|residents|passengers|players|subscribers|policyholders|"
    r"guests|shoppers|workers|households|families|children|pupils|voters|practitioners)",
    re.IGNORECASE,
)
MULTIPLIERS = {"million": 1e6, "m": 1e6, "billion": 1e9, "bn": 1e9, "thousand": 1e3, "k": 1e3}

# ---- 3. What was taken? Words must be about data, so "Regional Australia Bank"
# alone doesn't count as stolen bank details.
SERIOUS_DATA = {
    "health records": r"(health|medical|patient|clinical)(-linked)? (records|data|information|details|files|rows)|patients'? data",
    "ID documents": r"passport|driver'?s? licen[cs]e|licen[cs]e numbers?|identity documents?|\bid documents?\b|"
                    r"medicare (card|number)|tax file|social security|\bssns?\b|national insurance number|aadhaar",
    "bank details": r"bank (account|details|card)s?|routing numbers?|credit cards?|card (details|numbers?)|"
                    r"(payment|financial) (details|data|information)",
    "passwords": r"passwords?|login details|credentials",
}
PERSONAL_DATA = {
    "home addresses": r"(home|postal|street|residential|physical) address(es)?|(?<!email )(?<!e-mail )\baddresses\b",
    "birth dates": r"birth ?dates?|dates? of birth|\bdob\b",
    "identity details": r"real(-world)? identit|personal (data|details|information)|customer (data|details|information)",
}

# ---- 4. Is it hurting people right now?
HARM_NOW = (r"outage|offline|shut(s|ting)? down|\bhalt|locked out|\bbars?\b .{0,40}\bfrom|unable to|can'?t access|"
            r"cannot access|(services?|systems?|sites?|websites?|apps?|shopping|banking|online|network) (are |is |was |went |goes )?down|shelves|cancel(s|led|ling)? "
            r"(flights|surgeries|appointments|operations)|grounded|disruption to|disrupting|disrupts|delays|"
            r"diverted|divert(s|ing)? (patients|ambulances)|without (power|electricity|water|heating)|blackout")

# ---- Stories that aren't an attack on anyone
NOT_AN_ATTACK = (r"\barrest|\bseize|\bseized|takedown|taken down|charged|sentenced|extradit|dismantl|convicted|jailed|"
                 r"\burged\b|watchdog|report says|think tank|survey|\btips\b|how to|sponsored")
EXPLOITED = r"exploited|zero-days?|actively|in the wild|under attack"
SECURITY_HOLE = r"vulnerabilit|zero-day|\bflaws?\b|\bbugs?\b|patch"


def people_affected(text: str) -> int | None:
    """The biggest 'number of people' mentioned in the text, or None if there isn't one."""
    biggest = None
    for number, unit, *_ in PEOPLE_PATTERN.findall(text):
        value = float(number.replace(",", "")) * MULTIPLIERS.get((unit or "").lower(), 1)
        biggest = max(biggest or 0, int(value))
    if biggest is None and has(r"\bmillions\b", text):
        return 1_000_000  # "bars millions from their accounts"
    if biggest is None and has(r"\bthousands\b", text):
        return 10_000
    return biggest


def people_mentioned(text: str) -> bool:
    """True when the text gives an actual number of people, not just "millions"."""
    return bool(PEOPLE_PATTERN.search(text))


def data_taken(text: str) -> list[str]:
    """Plain names of the kinds of information mentioned, most serious first."""
    return [name for name, pattern in {**SERIOUS_DATA, **PERSONAL_DATA}.items() if has(pattern, text)]


def people_in_words(n: int) -> str:
    """14000000 -> '14 million', 70000 -> '70,000'"""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".") + " million"
    return f"{n:,}"


def claimed_gigabytes(text: str) -> float | None:
    """'data size: 1.8 TB' -> 1800. ransomware.live passes on the criminals' own figure."""
    match = re.search(r"data size: ?([\d.]+)\s*(TB|GB|MB)", text, re.IGNORECASE)
    if not match:
        return None
    return float(match.group(1)) * {"tb": 1000, "gb": 1, "mb": 0.001}[match.group(2).lower()]


def claimed_sector(text: str) -> str:
    match = re.search(r"sector: ([^.]+)\.", text)
    return match.group(1).strip().lower() if match else ""


def rate_attack(text: str, is_ransomware_claim: bool = False, reported_by: int = 1) -> dict:
    """Score one attack. Returns the rating, its label and the reasons in plain words."""
    points = 1
    reasons, unknowns = [], []

    def add(n: int, reason: str):
        nonlocal points
        points += n
        reasons.append(reason)

    # Police action, reports and advice: news worth reading, but nobody was harmed.
    if not is_ransomware_claim and has(NOT_AN_ATTACK, text) and not has(HARM_NOW, text):
        return result(1, ["Not a new attack: police action, a report or advice"], [], [])

    # 1. Who was hit?
    if is_ransomware_claim:
        if claimed_sector(text) in ESSENTIAL_SECTORS:
            add(1, f"An essential service was hit: {claimed_sector(text)}")
    elif has(LIFE_CRITICAL, text) and has(HARM_NOW, text):
        add(2, "A health, power, water or transport service was disrupted")
    elif has(ESSENTIAL_SERVICES, text):
        add(1, "An essential service was hit")

    # 2. How many people? (for claims: how much data the criminals say they took)
    if is_ransomware_claim:
        size = claimed_gigabytes(text)
        if size is not None and size >= 1000:
            add(2, "Criminals say they took over 1 TB of files")
        elif size is not None and size >= 100:
            add(1, "Criminals say they took over 100 GB of files")
        elif size is None:
            unknowns.append("how much was taken")
    else:
        people = people_affected(text)
        if people is None:
            unknowns.append("how many people are affected")
        elif people >= 1_000_000:
            add(2, f"About {people_in_words(people)} people affected" if people_mentioned(text) else "Millions of people affected")
        elif people >= 10_000:
            add(1, f"About {people_in_words(people)} people affected" if people_mentioned(text) else "Thousands of people affected")

    # 3. What was taken?
    taken = data_taken(text)
    serious = [d for d in taken if d in SERIOUS_DATA]
    personal = [d for d in taken if d in PERSONAL_DATA]
    if serious:
        add(2, "Sensitive information involved: " + ", ".join(serious))
    elif personal:
        add(1, "Personal details involved: " + ", ".join(personal))
    elif has(SECURITY_HOLE, text) and not is_ransomware_claim:
        # A security hole: how bad depends on whether attackers are already using it.
        if has(EXPLOITED, text):
            add(2, "Attackers are already using this security hole")
        elif has(r"critical", text):
            add(1, "Described as a critical security hole")
    else:
        unknowns.append("what information was taken")

    # 4. Is it hurting people right now?
    if not is_ransomware_claim and has(HARM_NOW, text):
        add(1, "Causing problems right now: services down or people locked out")

    # 5. How big is the story?
    if reported_by >= WIDELY_REPORTED:
        add(1, f"Reported by {reported_by} news sites")

    rating = min(points, 5)
    if is_ransomware_claim and rating > CLAIM_LIMIT:
        rating = CLAIM_LIMIT
        reasons.append("Kept at 3 because the criminals' claim isn't confirmed")
    return result(rating, reasons, unknowns, taken)


def result(rating: int, reasons: list[str], unknowns: list[str], taken: list[str]) -> dict:
    return {
        "rating": rating,
        "label": LABELS[rating],
        "reasons": reasons,
        "may_change": bool(unknowns),  # the card then says "rating may change as we learn more"
        "unknown": unknowns,
        "data_taken": taken,
    }


def rate_story(incident: dict) -> dict:
    """rate_attack for a saved story, the same way the story card does it."""
    text = f"{incident.get('title') or ''} {incident.get('details') or ''}"
    return rate_attack(text, is_ransomware_claim=incident.get("kind") == "ransomware",
                       reported_by=incident.get("source_count") or 1)


# How much one story adds to its country's score. Each level up counts three times as much,
# so one Severe attack (81) outweighs dozens of Minor stories (1 each).
POINTS = {1: 1, 2: 3, 3: 9, 4: 27, 5: 81}
