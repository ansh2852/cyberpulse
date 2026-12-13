"""
Sample data, so the app can be shown without internet access.

Turn it on with DEMO_DATA=true. Every organisation here is made up, and the app
shows a "Sample data" label on every screen while it is on, so it can never be
mistaken for real news.
"""
import random
from datetime import datetime, timedelta, timezone

from . import database
from .sources import make_id

ORGS = ["Northwind Health", "Contoso Bank", "Fabrikam Retail", "Litware Insurance", "Tailspin Airlines",
        "Wingtip Telecom", "Adventure Works University", "Proseware Energy", "Lucerne Logistics",
        "Coho Hospital", "Margie's Travel", "Alpine Water", "Fourth Coffee", "Graphic Design Institute",
        "Humongous Payroll", "Blue Yonder Airlines", "Trey Research", "Woodgrove Bank", "Relecloud",
        "City Power & Light", "Southridge Video", "Wide World Importers", "VanArsdel Foods"]

HEALTH_ORGS = ["Northwind Health", "Coho Hospital", "Litware Insurance", "Lakeside Medical Group"]

HEADLINES = [
    "{org} says hackers accessed {n} customer records",
    "{org} confirms data breach, home addresses and birth dates exposed",
    "{org} hit by cyber attack, online services down for a second day",
    "Medical details of {n} people stolen in {org} data breach",
    "{org} warns customers of fake text messages after data leak",
    "Passwords of {n} users leaked in {org} hack",
    "{org} website knocked offline by DDoS attack",
    "Security flaw being exploited against {org} systems, patch released",
    "Scam calls follow {org} breach of bank details",
    "{org} investigating cyber incident, says no payment data taken",
    "Ransomware attack forces {org} to cancel appointments",
    "{org} customers told to reset passwords after phishing attack",
    "Hackers post {org} staff emails online",
    "{org} restores systems a week after cyber attack",
    "Regulator looking into {org} breach that exposed {n} records",
]
SIZES = ["1,200", "2,500", "8,000", "15,000", "40,000", "60,000", "120,000", "300,000", "800,000", "3 million"]

# How busy each sample country is: (normal stories per week, this week's multiplier)
BUSY = {"US": (90, 1.1), "GB": (45, 2.0), "AU": (35, 3.2), "IN": (40, 1.0), "DE": (30, 1.4),
        "FR": (28, 0.8), "CA": (24, 1.6), "JP": (22, 0.9), "BR": (20, 3.5), "KR": (18, 1.0),
        "ZA": (16, 2.2), "SG": (15, 1.2), "NZ": (14, 3.0), "IT": (18, 0.9), "ES": (17, 1.1),
        "NL": (15, 1.8), "UA": (20, 1.3), "IL": (18, 2.6), "MX": (16, 1.0), "ID": (15, 2.6),
        "PH": (14, 1.0), "SE": (14, 0.7), "PL": (14, 1.5), "TR": (14, 1.0), "AE": (15, 1.9),
        "CN": (18, 1.0), "RU": (16, 0.8), "TW": (16, 2.4), "NG": (14, 1.4), "AR": (14, 1.2),
        "CH": (14, 1.1), "BE": (14, 1.3), "MY": (14, 2.0), "TH": (14, 1.0), "VN": (14, 1.7),
        "SA": (14, 1.2), "EG": (14, 1.0), "KE": (14, 1.6), "CL": (14, 1.1), "CO": (14, 1.0),
        "IE": (14, 2.8), "NO": (14, 0.9), "DK": (14, 1.0), "PT": (14, 1.2), "PK": (14, 1.5)}


def build_sample(now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    rng = random.Random(7)  # fixed seed: the same sample every time
    incidents = []
    for country, (per_week, this_week_multiplier) in BUSY.items():
        for week in range(6):  # this week plus 5 earlier weeks
            count = round(per_week * (this_week_multiplier if week == 0 else rng.uniform(0.8, 1.2)))
            for _ in range(count):
                when = now - timedelta(weeks=week, hours=rng.uniform(0, 167))
                template = rng.choice(HEADLINES)
                # Medical stories only make sense for health organisations.
                org = rng.choice(HEALTH_ORGS if "Medical" in template else ORGS)
                title = template.format(org=org, n=rng.choice(SIZES))
                incidents.append({
                    "id": make_id("sample", title, country, when.isoformat()),
                    "kind": "news", "country": country, "title": title, "url": None,
                    "source": "sample", "published_at": when.isoformat(),
                    "source_count": rng.choice([1, 1, 2, 3, 5]), "is_sample": 1,
                })
            # A few ransomware claims per week in the busier countries
            for _ in range(round(rng.randint(0, max(1, per_week // 10)) * (this_week_multiplier if week == 0 else 1))):
                when = now - timedelta(weeks=week, hours=rng.uniform(0, 167))
                victim = rng.choice(ORGS)
                incidents.append({
                    "id": make_id("sample-ransom", victim, country, when.isoformat()),
                    "kind": "ransomware", "country": country, "title": victim, "url": None,
                    "source": "sample", "published_at": when.isoformat(),
                    "details": "group: sample group. Claims to have stolen internal files.", "is_sample": 1,
                })
    return incidents


def load_sample():
    database.clear_sample_data()
    database.save_incidents(build_sample())
    database.mark_source("sample", success_time=datetime.now(timezone.utc).isoformat())
