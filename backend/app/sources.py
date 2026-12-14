"""
Collecting data from free sources. None of them needs an account or key.

1. News feeds  cyber news sites (BleepingComputer, The Record and others) and
               Google News searches in several countries. Checked every 5 minutes,
               so this is usually where a new attack shows up first.
2. GDELT       worldwide news, updated every 15 minutes. We ask for English
               headlines about cyber attacks and tag each with the countries it names.
3. ransomware.live
               organisations that criminal groups claim to have hit, with the
               victim's country code. These are the criminals' own claims.

Each fetch_* function returns a list of incidents (plain dicts) ready for the database.
The parse_* functions do the actual work and take raw data, so tests can feed
them saved examples without going online.
"""
import hashlib
import html
import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus, urlparse

import httpx

from .countries import by_iso2, find_victim_countries, iso2_from_name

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


# Headlines that mention a cyber attack only to say it wasn't one, like
# "Microsoft outage ... says no evidence of cyberattack".
NOT_AN_ATTACK = re.compile(
    r"no (?:evidence|sign|signs|indication) (?:of|that) (?:an? |any )?(?:cyber|hack|malicious|attack)|"
    r"(?:not|wasn'?t|isn'?t|wasn't) (?:caused by )?(?:an? )?(?:cyber ?-?attack|hack)|"
    r"rules? out (?:an? )?(?:cyber|hack)|ruled out (?:an? )?(?:cyber|hack)",
    re.IGNORECASE,
)

# A local paper's story about "a council" or "a hospital" is almost always about its
# own country. A story about a company (Woolworths, Microsoft) isn't, so for those we
# never guess the country from the newspaper.
LOCAL_PLACES = re.compile(
    r"\b(?:council|councils|hospital|hospitals|school|schools|university|college|police|"
    r"city|county|shire|municipal|municipality|ministry|government|parliament|"
    r"airport|water (?:board|utility)|health (?:board|service|department)|nhs)\b",
    re.IGNORECASE,
)


def is_cyber_story(title: str) -> bool:
    return bool(CYBER_WORDS.search(title or "")) and not NOT_AN_ATTACK.search(title or "")


def still_belongs(incident: dict) -> bool:
    """Would today's rules still put this saved story in this country?
    Used once at start-up to clear out stories older rules placed wrongly."""
    if incident["kind"] != "news":
        return True
    title = incident["title"]
    if not is_cyber_story(title):
        return False
    countries = find_victim_countries(title) or find_victim_countries((incident.get("site_summary") or "")[:400])
    if countries:
        return incident["country"] in countries
    return bool(LOCAL_PLACES.search(title))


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

        # Which country is this about? The countries in the headline (not the attacker's).
        # Only for a local organisation (a council, a hospital) do we fall back to the
        # newspaper's own country.
        countries = find_victim_countries(title)
        if not countries and LOCAL_PLACES.search(title):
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
    if not response.text.lstrip().startswith("{"):
        # When it's overloaded GDELT sometimes answers with a short note instead of news.
        raise RuntimeError("GDELT is busy and sent a note instead of news; trying again next round")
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
            # The rating reads the victim's industry and the criminals' claimed data size from here.
            "details": (f"group: {group}. sector: {v.get('activity') or 'unknown'}. "
                        f"data size: {v.get('data_size') or 'unknown'}. {v.get('description') or ''}").strip(),
        })
    return incidents


def fetch_ransomware() -> list[dict]:
    response = httpx.get(RANSOMWARE_URL, timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})
    response.raise_for_status()
    return parse_ransomware(response.json())


# ----------------------------------------------------------- news site feeds
#
# Most news sites publish a "feed": a small file listing their latest stories
# (called RSS or Atom). Reading it is free and quick, and it's how news apps
# hear about a story minutes after it goes up.

# Sites that only write about cyber security. Each entry is (name shown to users, feed address).
SECURITY_SITES = [
    ("BleepingComputer", "https://www.bleepingcomputer.com/feed/"),
    ("The Record", "https://therecord.media/feed"),
    ("The Hacker News", "https://feeds.feedburner.com/TheHackersNews"),
    ("SecurityWeek", "https://www.securityweek.com/feed/"),
    ("Krebs on Security", "https://krebsonsecurity.com/feed/"),
    ("DataBreaches.net", "https://databreaches.net/feed/"),
    ("Dark Reading", "https://www.darkreading.com/rss.xml"),
    ("CyberScoop", "https://cyberscoop.com/feed/"),
    ("The Register", "https://www.theregister.com/security/headlines.atom"),
    ("Help Net Security", "https://www.helpnetsecurity.com/feed/"),
    ("Infosecurity Magazine", "https://www.infosecurity-magazine.com/rss/news/"),
]

# Google News lets anyone read a search as a feed. Asking in several countries
# picks up local papers the specialist sites miss (a council hack in Ireland,
# a hospital in South Africa). "when:1d" means "from the last day".
# Each edition also carries foreign stories, so the edition alone never decides
# a story's country; see country_from_website below.
GOOGLE_NEWS_SEARCH = 'ransomware OR cyberattack OR "cyber attack" OR "data breach" OR hackers when:1d'
GOOGLE_NEWS_COUNTRIES = ["US", "GB", "AU", "IN", "CA", "NZ", "IE", "ZA", "NG", "KE", "PH"]


def google_news_url(country: str) -> str:
    return (f"https://news.google.com/rss/search?q={quote_plus(GOOGLE_NEWS_SEARCH)}"
            f"&hl=en-{country}&gl={country}&ceid={country}:en")


def all_feeds() -> list[dict]:
    feeds = [{"name": name, "url": url} for name, url in SECURITY_SITES]
    feeds += [{"name": "Google News", "url": google_news_url(c)} for c in GOOGLE_NEWS_COUNTRIES]
    return feeds


# Web address endings that look like a country but are used worldwide (.io, .co, .tv ...).
NOT_REALLY_COUNTRIES = {"io", "co", "tv", "me", "ai", "ly", "fm", "am", "cc", "to", "ws", "sh", "gg", "la", "nu", "tk", "vc", "so", "is"}


def country_from_website(url: str | None) -> str | None:
    """A newspaper at 'www.news.com.au' is Australian, 'www.rte.ie' is Irish.

    Used only when a headline names no country and is about a local organisation:
    a local paper's story about "a council" or "a hospital" is almost always about its
    own country.
    """
    ending = urlparse(url or "").netloc.lower().rsplit(".", 1)[-1]
    if ending == "uk":
        return "GB"
    if len(ending) != 2 or ending in NOT_REALLY_COUNTRIES:
        return None
    return ending.upper() if ending.upper() in by_iso2() else None


ATOM = "{http://www.w3.org/2005/Atom}"


def strip_html(text: str) -> str:
    """Feed summaries often contain HTML tags; keep only the words."""
    return clean_title(html.unescape(re.sub(r"<[^>]+>", " ", text or "")))


def _feed_time(value: str) -> datetime | None:
    """RSS writes 'Mon, 14 Dec 2026 03:04:00 GMT'; Atom writes '2026-12-14T03:04:00Z'."""
    value = (value or "").strip()
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def read_feed_items(xml_text: str) -> list[dict]:
    """Pull title, link, date, summary and publisher out of an RSS or Atom feed."""
    root = ET.fromstring(xml_text)
    items = []
    for item in root.iter("item"):  # RSS
        publisher = item.find("source")
        items.append({
            "title": item.findtext("title", ""),
            "url": item.findtext("link", "").strip(),
            "published": _feed_time(item.findtext("pubDate", "")),
            "summary": item.findtext("description", ""),
            "publisher": publisher.text if publisher is not None else None,
            "publisher_url": publisher.get("url") if publisher is not None else None,
        })
    for entry in root.iter(f"{ATOM}entry"):  # Atom
        link = entry.find(f"{ATOM}link")
        items.append({
            "title": entry.findtext(f"{ATOM}title", ""),
            "url": link.get("href", "") if link is not None else "",
            "published": _feed_time(entry.findtext(f"{ATOM}published") or entry.findtext(f"{ATOM}updated", "")),
            "summary": entry.findtext(f"{ATOM}summary", ""),
            "publisher": None,
            "publisher_url": None,
        })
    return items


def parse_feed(xml_text: str, site_name: str) -> list[dict]:
    """Turn one feed into incidents, one per country each story is about."""
    incidents = []
    for item in read_feed_items(xml_text):
        title = clean_title(html.unescape(item["title"]))
        source = site_name
        if item["publisher"]:
            # Google News adds " - Publisher" to each headline. Take it off and
            # credit the real newspaper instead of Google.
            source = clean_title(item["publisher"])
            suffix = f" - {source}"
            if title.endswith(suffix):
                title = title[: -len(suffix)].strip()
        if not title or not item["url"] or not is_cyber_story(title):
            continue

        # Which country? The headline first, then the summary, then (only for a local
        # organisation) the newspaper's web address (.com.au, .co.uk ...).
        countries = find_victim_countries(title) or find_victim_countries(strip_html(item["summary"])[:400])
        if not countries and LOCAL_PLACES.search(title):
            home = country_from_website(item["publisher_url"] or item["url"])
            countries = {home} if home else set()
        if not countries:
            continue  # can't place it on the globe

        # Keep the site's own summary for the AI summary. Google News only repeats the
        # headline there, so its stories keep none.
        site_summary = "" if item["publisher"] else strip_html(item["summary"])[:1000]
        if title_key(site_summary) == title_key(title):
            site_summary = ""

        published = item["published"] or datetime.now(timezone.utc)
        for country in countries:
            incidents.append({
                "id": make_id(title_key(title), country),  # same id as GDELT, so the two merge
                "kind": "news",
                "country": country,
                "title": title,
                "url": item["url"],
                "source": source,
                "published_at": published.isoformat(),
                "details": "",
                "site_summary": site_summary,
                "site": urlparse(item["publisher_url"] or item["url"]).netloc,
            })
    return incidents


def count_sites(incidents: list[dict]) -> list[dict]:
    """Set source_count: how many different sites ran the same headline about the same country."""
    sites: dict[str, set] = {}
    for incident in incidents:
        sites.setdefault(incident["id"], set()).add(incident.pop("site"))
    unique = {}
    for incident in incidents:
        incident["source_count"] = len(sites[incident["id"]])
        kept = unique.setdefault(incident["id"], incident)
        if not kept.get("site_summary") and incident.get("site_summary"):
            kept["site_summary"] = incident["site_summary"]  # keep a copy that has the site's summary
    return list(unique.values())


def fetch_one_feed(feed: dict) -> list[dict]:
    response = httpx.get(feed["url"], timeout=TIMEOUT, follow_redirects=True,
                         headers={"User-Agent": USER_AGENT})
    response.raise_for_status()
    return parse_feed(response.text, feed["name"])


def fetch_feeds() -> list[dict]:
    """Read every feed at the same time (about 20 small downloads).

    One broken or slow site doesn't matter; we only call it a failure if none worked.
    """
    feeds = all_feeds()
    incidents, failures = [], []
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = pool.map(_try_feed, feeds)
        for feed, (items, error) in zip(feeds, results):
            if error:
                failures.append(f"{feed['name']}: {error}")
            else:
                incidents += items
    if len(failures) == len(feeds):
        raise RuntimeError("no news feed answered. " + "; ".join(failures[:3]))
    return count_sites(incidents)


def _try_feed(feed: dict):
    try:
        return fetch_one_feed(feed), None
    except Exception as error:
        return [], f"{type(error).__name__}"
