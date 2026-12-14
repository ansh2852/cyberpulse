"""
Turning collected data into words anyone can understand.

Users never see words like "ransomware", "phishing" or "DDoS". Every attack
card answers three questions:
  1. What happened?
  2. Does it affect me?
  3. What should I do?

These come from simple fill-in templates. Written summaries can replace
them later without changing anything else in the app.
"""
import re

# (pattern in the headline, what users see). The first match wins.
ATTACK_TYPES = [
    (r"ransom|extort", "Data held for ransom"),
    (r"ddos|denial of service|flooded", "Website flooded offline"),
    (r"vishing|phone call|it support call|help ?desk", "Fake phone calls"),
    (r"phishing|smishing|fake (email|text|sms)", "Fake emails or texts"),
    (r"vulnerabilit|zero-day|exploit|patch|flaw|bug", "Security hole attackers are using"),
    (r"breach|leak|stolen|exposed|accessed|data theft", "Data breach"),
    (r"scam|fraud", "Scam"),
    (r"spyware|malware|virus|trojan|botnet|infostealer", "Harmful software"),
]


def attack_type(text: str) -> str:
    for pattern, label in ATTACK_TYPES:
        if re.search(pattern, text, re.IGNORECASE):
            return label
    return "Hacking incident"


def what_happened(incident: dict) -> str:
    if incident["kind"] == "ransomware":
        return (f"A criminal group says it stole data from {incident['title']} and wants payment. "
                "This is the criminals' claim and hasn't been confirmed.")
    return incident["title"]


def does_it_affect_me(incident: dict, rating: dict) -> str:
    who = incident["title"] if incident["kind"] == "ransomware" else "the organisation in this story"
    taken = rating["data_taken"]
    if taken:
        return f"If you are a customer of {who}, your {join_words(taken)} may be exposed."
    return f"If you are a customer of {who}, some of your details may be exposed. It isn't known yet what was taken."


def what_to_do(incident: dict, rating: dict) -> list[str]:
    """Up to four short steps, the most useful first."""
    who = incident["title"] if incident["kind"] == "ransomware" else "this company"
    kind = attack_type(incident["title"] + " " + (incident.get("details") or ""))
    taken = rating["data_taken"]
    steps = []

    if kind == "Security hole attackers are using":
        steps.append("Install the latest updates on your phone, computer and apps.")
    if "passwords" in taken:
        steps.append("Change your password for this service, and anywhere you use the same one.")
    if "bank details" in taken:
        steps.append("Check your bank statements and tell your bank about anything you don't recognise.")
    if "health records" in taken:
        steps.append("Be wary of anyone who mentions your health details to pressure you or ask for money.")
    if "ID documents" in taken:
        steps.append("Ask the agency that issued your ID whether you should replace it.")

    steps.append(f"Be careful with calls, texts or emails that mention {who}. "
                 "Real companies won't ask for your password.")
    steps.append("Turn on two-step sign-in (a code sent to your phone) for your email and bank.")
    steps.append("If you lost money or think you were tricked, report it to your local police "
                 "or your country's official cyber help line.")
    return steps[:4]


def join_words(words: list[str]) -> str:
    """['a', 'b', 'c'] -> 'a, b and c'"""
    words = [w.lower() if w != "ID documents" else w for w in words]
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def score_in_words(score: int | None, enough_data: bool) -> str:
    """The sentence shown under a country's score."""
    if not enough_data:
        return "Not enough attack news this week to give a fair score. A quiet week isn't proof of safety."
    if score >= 75:
        return "Far more serious attack news than usual for this country this week."
    if score >= 50:
        return "Much more serious attack news than usual for this country this week."
    if score >= 25:
        return "A bit more serious attack news than usual for this country this week."
    return "About the usual amount of attack news for this country, or less."


# Shown on every country card so the number is never read the wrong way.
CAVEATS = [
    "This score measures how much attack activity is being reported, not how safe people are.",
    "Countries that make companies report breaches publicly can look worse, because more attacks come to light.",
    "Claims by criminal groups are their own claims and may be false or recycled.",
]
