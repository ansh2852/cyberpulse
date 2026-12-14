"""
Collecting data from the two free sources. Neither needs an account or key.

1. GDELT     worldwide news, updated every 15 minutes. We ask for English
             headlines about cyber attacks and tag each with the countries it names.
2. ransomware.live
             organisations that criminal groups claim to have hit, with the
             victim's country code. These are the criminals' own claims.

Each fetch_* function returns a list of incidents (plain dicts) ready for the database.
The parse_* functions do the actual work and take raw data, so tests can feed
them saved examples without going online.
"""
import hashlib
import re
import time
from datetime import datetime, timezone

import httpx

from .countries import find_countries, iso2_from_name

USER_AGENT = "CyberPulse student project (local demo)"
TIMEOUT = 30

GDELT_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
GDELT_QUERY = '(ransomware OR "data breach" OR cyberattack OR "cyber attack" OR hackers OR phishing OR ddos) sourcelang:english'

RANSOMWARE_URL = "https://api.ransomware.live/v2/recentvictims"

# A headline must contain one of these to count as a cyber story.
# This stops "attack" in sport or war headlines from sneaking in.
CYBER_WORDS = re.compile(
    r"ransomware|breach|hack|cyber|phishing|ddos|malware|data leak|leaked data|"
    r"stolen data|data theft|spyware|scam|exploit|vulnerabilit|zero-day|botnet|"
    r"infostealer|extortion|credential",
    re.IGNORECASE,
)


def is_cyber_story(title: str) -> bool:
    return bool(CYBER_WORDS.search(title or ""))


def make_id(*parts: str) -> str:
    """Same inputs always give the same id, so duplicates are ignored by the database."""
    return hashlib.sha1("|".join(p.strip().lower() for p in parts).encode()).hexdigest()[:16]


def clean_title(title: str) -> str:
    return re.sub(r"\s+", " ", title or "").strip()


# ---------------------------------------------------------------- GDELT news

def title_key(title: str) -> str:
    """Headline reduced to its letters, so 'Hackers hit X!' and 'hackers hit x' match."""
    return re.sub(r"[^a-z0-9 ]", "", title.lower())


def parse_gdelt(data: dict) -> list[dict]:
    # Step 1: keep only cyber stories, and group copies of the same headline.
    # The same story is often run by many sites with the same headline; we keep
    # one copy and remember how many different sites ran it.
    stories: dict[str, dict] = {}
    for article in data.get("articles", []):
        title = clean_title(article.get("title", ""))
        if not is_cyber_story(title):
            continue
        key = title_key(title)
        if key not in stories:
            stories[key] = {"article": article, "title": title, "sites": set()}
        stories[key]["sites"].add(article.get("domain", ""))

    # Step 2: turn each story into one incident per country it is about.
    incidents = []
    for story in stories.values():
        article, title = story["article"], story["title"]

        # Which country is this about? First the countries in the headline,
        # otherwise the country of the newspaper that published it.
        countries = find_countries(title)
        if not countries:
            fallback = iso2_from_name(article.get("sourcecountry", ""))
            countries = {fallback} if fallback else set()

        published = datetime.strptime(article["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        for country in countries:
            incidents.append({
                "id": make_id(title_key(title), country),
                "kind": "news",
                "country": country,
                "title": title,
                "url": article["url"],
                "source": article.get("domain", ""),
                "published_at": published.isoformat(),
                "details": "",
                "source_count": len(story["sites"]),
            })
    return incidents


def get_politely(url: str, params: dict, tries: int = 3) -> httpx.Response:
    """GET a page, and if the site says "too many requests" (429), wait and try again.

    GDELT is free and busy, so it sometimes turns us away even on the first call.
    We wait 10 seconds, then 20, before giving up until the next refresh.
    """
    for attempt in range(tries):
        response = httpx.get(url, params=params, timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})
        if response.status_code != 429 or attempt == tries - 1:
            break
        time.sleep(10 * (attempt + 1))
    response.raise_for_status()
    return response


def fetch_gdelt(timespan: str = "30min", start: datetime | None = None, end: datetime | None = None) -> list[dict]:
    """Ask GDELT for the latest cyber headlines (up to 250 per call)."""
    params = {"query": GDELT_QUERY, "mode": "artlist", "format": "json",
              "maxrecords": 250, "sort": "datedesc"}
    if start and end:
        params["startdatetime"] = start.strftime("%Y%m%d%H%M%S")
        params["enddatetime"] = end.strftime("%Y%m%d%H%M%S")
    else:
        params["timespan"] = timespan
    response = get_politely(GDELT_URL, params)
    if not response.text.strip():
        return []  # GDELT sends an empty reply when nothing matched
    return parse_gdelt(response.json())


# ---------------------------------------------------------- ransomware.live

def _parse_time(value: str) -> datetime:
    """ransomware.live dates look like '2026-12-13T05:12:33+00:00', '2026-12-13 05:12:33.123456' or '2026-12-13'."""
    value = (value or "").strip()
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    value = value.replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value[:26], fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return datetime.now(timezone.utc)


def parse_ransomware(victims: list[dict]) -> list[dict]:
    incidents = []
    for v in victims:
        country = (v.get("country") or "").upper()
        victim = clean_title(v.get("victim") or v.get("post_title") or "")
        if len(country) != 2 or not victim:
            continue  # no country means we can't place it on the globe
        group = v.get("group") or v.get("group_name") or "unknown group"
        incidents.append({
            "id": make_id("ransomware", victim, group),
            "kind": "ransomware",
            "country": country,
            "title": victim,
            "url": v.get("url") or v.get("claim_url") or None,
            "source": "ransomware.live",
            "published_at": _parse_time(v.get("discovered") or v.get("attackdate") or "").isoformat(),
            # Kept for the rating and the "details" fold, never shown as the headline.
            "details": f"group: {group}. {v.get('description') or ''}".strip(),
        })
    return incidents


def fetch_ransomware() -> list[dict]:
    response = httpx.get(RANSOMWARE_URL, timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})
    response.raise_for_status()
    return parse_ransomware(response.json())
