"""
Tests for the parts that make decisions: the attack rating, country matching,
the cyber-story filter and the country score. Run with:  pytest
"""
from datetime import datetime, timedelta, timezone

from app import scoring
from app.countries import find_countries
from app.rating import rate_attack
from app.sources import is_cyber_story, parse_gdelt, parse_ransomware


# ---- the 1 to 5 rating, using the worked examples from the project plan

def test_big_breach_with_addresses_and_outage_is_severe():
    r = rate_attack("Retailer says 14 million records with home addresses and birth dates accessed, online shopping down")
    assert r["rating"] == 5 and r["label"] == "Severe"


def test_health_data_with_ransom_is_serious():
    r = rate_attack("Fertility clinic patient data stolen, ransom demanded")
    assert r["rating"] == 4
    assert r["may_change"]  # number of people unknown


def test_small_breach_of_contact_details_is_low():
    r = rate_attack("About 70,000 records with names, emails and phone numbers exposed")
    assert r["rating"] == 2


def test_email_address_is_not_a_home_address():
    assert "home addresses" not in rate_attack("email addresses leaked")["data_taken"]


def test_rating_never_goes_above_5():
    r = rate_attack("5 million patients' passwords and bank details stolen, systems offline, ransom")
    assert r["rating"] == 5


# ---- matching countries in headlines

def test_finds_country_by_name_and_demonym():
    assert find_countries("Australian retailer hacked") == {"AU"}
    assert find_countries("UK and US warn of phishing") == {"GB", "US"}


def test_lowercase_us_is_not_america():
    assert "US" not in find_countries("hackers tell us they stole data")


# ---- cleaning news

def test_filter_drops_non_cyber_attack_stories():
    assert is_cyber_story("Hospital hit by ransomware")
    assert not is_cyber_story("Striker leads late attack to win the match")


def test_gdelt_groups_copies_and_counts_sites():
    data = {"articles": [
        {"url": "https://a.com/1", "title": "Japan bank hit by data breach", "seendate": "20261213T010000Z",
         "domain": "a.com", "sourcecountry": "Japan"},
        {"url": "https://b.com/1", "title": "Japan bank hit by data breach!", "seendate": "20261213T020000Z",
         "domain": "b.com", "sourcecountry": "United States"},
        {"url": "https://c.com/1", "title": "Cup final tonight", "seendate": "20261213T020000Z",
         "domain": "c.com", "sourcecountry": "Japan"},
    ]}
    incidents = parse_gdelt(data)
    assert len(incidents) == 1
    assert incidents[0]["country"] == "JP" and incidents[0]["source_count"] == 2


def test_ransomware_claims_need_a_country():
    rows = parse_ransomware([
        {"victim": "Acme Pty Ltd", "group": "x", "country": "AU", "discovered": "2026-12-12 10:00:00.000000"},
        {"victim": "No Country Inc", "group": "x", "country": ""},
    ])
    assert [r["country"] for r in rows] == ["AU"]


# ---- the country score

def test_score_ranks_surges_and_marks_thin_countries(monkeypatch):
    now = datetime(2026, 12, 13, tzinfo=timezone.utc)

    def story(country, days_ago, kind="news"):
        t = (now - timedelta(days=days_ago, hours=1)).isoformat()
        return {"kind": kind, "country": country, "published_at": t}

    incidents = (
        [story("AU", 1) for _ in range(40)] + [story("AU", 10) for _ in range(40)]   # AU: 40 now, ~10/wk normal
        + [story("US", 1) for _ in range(30)] + [story("US", 10) for _ in range(120)]  # US: 30 now, ~30/wk normal
        + [story("FR", 2) for _ in range(3)]                                           # FR: too few stories
        + [story("AU", 2, "ransomware")]
    )
    result = scoring.scores_for_week(incidents, now)
    assert result["AU"]["score"] > result["US"]["score"]    # AU is far above its own normal
    assert result["FR"]["band"] == "Not enough data"
    assert 0 <= result["AU"]["score"] <= 100


def test_once_history_exists_score_compares_with_own_normal():
    now = datetime(2026, 12, 13, tzinfo=timezone.utc)

    def story(country, days_ago):
        return {"kind": "news", "country": country,
                "published_at": (now - timedelta(days=days_ago, hours=1)).isoformat()}

    # 4 normal weeks (days 7 to 35) with 25 stories a week each
    history = [story(c, d) for c in ("AU", "US") for d in (8, 15, 22, 29) for _ in range(25)]
    incidents = history + [story("AU", 1) for _ in range(75)] + [story("US", 1) for _ in range(25)]
    result = scoring.scores_for_week(incidents, now)
    assert not result["AU"]["still_learning"]
    assert result["US"]["score"] == 0              # a normal week scores 0
    assert result["AU"]["score"] == 96             # (75+1)/(25+1) = 2.9x normal -> 96 of 100


def test_gdelt_waits_and_tries_again_when_busy(monkeypatch):
    """A "too many requests" reply should be retried, not treated as a failed run."""
    import httpx
    from app import sources

    replies = [429, 200]

    def fake_get(url, params, timeout, headers):
        return httpx.Response(replies.pop(0), request=httpx.Request("GET", url), text="")

    monkeypatch.setattr(sources.httpx, "get", fake_get)
    monkeypatch.setattr(sources.time, "sleep", lambda seconds: None)
    assert sources.fetch_gdelt("30min") == []
    assert replies == []  # both replies were used, so it really asked twice


# ---- news site feeds (RSS and Atom)

from app.sources import count_sites, parse_feed

GOOGLE_NEWS_SAMPLE = """<rss version="2.0"><channel>
<item><title>Woolworths takes $180m sales hit after cyberattack - AFR</title>
<link>https://news.google.com/rss/articles/abc</link>
<pubDate>Mon, 14 Dec 2026 03:04:00 GMT</pubDate>
<description>&lt;a href="x"&gt;Woolworths takes $180m sales hit&lt;/a&gt;</description>
<source url="https://www.afr.com">AFR</source></item>
<item><title>Local council hit by second data breach - News.com.au</title>
<link>https://news.google.com/rss/articles/def</link>
<pubDate>Mon, 14 Dec 2026 00:20:58 GMT</pubDate>
<source url="https://www.news.com.au">News.com.au</source></item>
<item><title>Cricket: Australia win the second test - ABC</title>
<link>https://news.google.com/rss/articles/ghi</link>
<source url="https://www.abc.net.au">ABC</source></item>
</channel></rss>"""

ATOM_SAMPLE = """<feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Ransomware gang hits Irish health service again</title>
<link href="https://example.org/story"/><updated>2026-12-14T02:00:00Z</updated>
<summary>Systems were taken offline.</summary></entry>
<entry><title>Hackers steal data from a payroll firm</title>
<link href="https://example.org/other"/><updated>2026-12-14T02:00:00Z</updated>
<summary>&lt;p&gt;The company is based in Canada.&lt;/p&gt;</summary></entry>
<entry><title>New phone released</title><link href="https://example.org/phone"/></entry>
</feed>"""


def test_google_news_titles_lose_the_publisher_and_credit_it():
    story = parse_feed(GOOGLE_NEWS_SAMPLE, "Google News")[0]
    assert story["title"] == "Local council hit by second data breach"
    assert story["source"] == "News.com.au"
    assert story["published_at"].startswith("2026-12-14T00:20")


def test_story_naming_no_country_uses_the_newspapers_web_address():
    # A council story in news.com.au is Australian. The Woolworths story names no country
    # and isn't about a local organisation, so it is left out (it could be any country's
    # Woolworths, written about by any country's paper), and the cricket story isn't cyber.
    stories = parse_feed(GOOGLE_NEWS_SAMPLE, "Google News")
    assert [(s["source"], s["country"]) for s in stories] == [("News.com.au", "AU")]


def test_atom_feed_uses_headline_then_summary_for_the_country():
    stories = parse_feed(ATOM_SAMPLE, "Example Site")
    assert {s["title"]: s["country"] for s in stories} == {
        "Ransomware gang hits Irish health service again": "IE",
        "Hackers steal data from a payroll firm": "CA",
    }


def test_same_headline_on_two_sites_is_one_story_reported_twice():
    one = parse_feed(GOOGLE_NEWS_SAMPLE, "Google News")[:1]
    two = [dict(one[0], site="www.smh.com.au", source="SMH")]
    merged = count_sites(one + two)
    assert len(merged) == 1 and merged[0]["source_count"] == 2


# ---- the rating on real kinds of story (December 2026 headlines)

def test_police_action_is_not_an_attack():
    assert rate_attack("Police seize Chaos ransomware sites, confirm link to BlackSuit")["rating"] == 1


def test_bank_in_a_company_name_is_not_stolen_bank_details():
    r = rate_attack("Regional Australia Bank is investigating a cyber security incident")
    assert "bank details" not in r["data_taken"]
    assert "An essential service was hit" in r["reasons"]


def test_millions_locked_out_of_a_pension_service_is_severe():
    r = rate_attack("Cyberattack on investment giant Principal bars millions from accessing retirement accounts")
    assert r["rating"] == 5 and "Millions of people affected" in r["reasons"]


def test_security_hole_already_used_by_attackers_counts_more():
    used = rate_attack("F5 warns of BIG-IP zero-days exploited in attacks")["rating"]
    not_used = rate_attack("Unpatched orjson library flaws allow code execution")["rating"]
    assert used > not_used


def test_widely_reported_story_gets_a_point():
    text = "Woolworths takes $180m sales hit after cyberattack"
    assert rate_attack(text, reported_by=9)["rating"] == rate_attack(text)["rating"] + 1


def test_unconfirmed_claim_never_goes_above_3():
    details = "group: Inception. sector: Healthcare. data size: 1.8 TB. patient-linked rows and SSNs"
    r = rate_attack(f"Arthrex {details}", is_ransomware_claim=True)
    assert r["rating"] == 3 and any("isn't confirmed" in reason for reason in r["reasons"])


def test_marketing_words_in_a_claim_are_not_stolen_data():
    details = "group: Scarlettgroup. sector: Healthcare. data size: unknown. improving the health of mothers"
    r = rate_attack(f"March of Dimes {details}", is_ransomware_claim=True)
    assert r["data_taken"] == [] and r["rating"] == 2


# ---- placing stories in the right country

from app.countries import find_victim_countries
from app.sources import is_cyber_story, still_belongs


def test_country_of_the_attacker_is_not_where_the_attack_happened():
    assert find_victim_countries("China-linked hackers compromise Indian government websites") == {"IN"}
    assert find_victim_countries("Russian state hackers target Ukrainian power grid") == {"UA"}
    assert find_victim_countries("North Korean hackers steal crypto from South Korean exchange") == {"KR"}


def test_story_saying_it_was_not_an_attack_is_left_out():
    assert not is_cyber_story("Microsoft cloud services disrupted; company says no evidence of cyberattack")
    assert not is_cyber_story("Airline outage was not a cyber attack, minister says")
    assert is_cyber_story("Hackers breach airline booking system")


def test_company_story_is_not_placed_by_the_newspapers_country():
    # An Indian paper's story about Woolworths used to land in India.
    woolies = {"kind": "news", "country": "IN", "title": "From Stolen Data to Empty Shelves: Woolworths Cyberattack Deepens"}
    council = {"kind": "news", "country": "GB", "title": "Council hit by ransomware, bin collections delayed"}
    assert not still_belongs(woolies)
    assert still_belongs(council)


def test_history_starts_when_collecting_started_not_at_an_old_story():
    """An old article in a feed must not make the app think it has months of history:
    with no real normal week, every country would look like a huge jump."""
    now = datetime(2026, 12, 13, tzinfo=timezone.utc)
    old_article = {"kind": "news", "country": "US", "published_at": (now - timedelta(days=90)).isoformat()}
    this_week = [{"kind": "news", "country": "IN", "published_at": (now - timedelta(days=1)).isoformat()}
                 for _ in range(25)]
    result = scoring.scores_for_week([old_article] + this_week, now, collecting_since=now - timedelta(days=2))
    assert result["IN"]["still_learning"]


def test_country_blamed_for_an_attack_is_not_the_victim():
    from app.countries import find_victim_countries
    assert find_victim_countries("British leader says Russia was behind a cyberattack on the UK energy sector") == {"GB"}
    assert find_victim_countries("UK 'almost certain' Russia behind energy cyberattack, Burnham says") == {"GB"}
    assert find_victim_countries("UK blames China for attack on electoral commission") == {"GB"}
    assert find_victim_countries("Russia hit by cyberattack on its railways") == {"RU"}


def test_one_severe_attack_outweighs_many_minor_stories():
    """Ansh's rule: one very serious attack should beat lots of small ones."""
    now = datetime(2026, 12, 13, tzinfo=timezone.utc)

    def story(country, rating):
        return {"kind": "news", "country": country, "rating": rating,
                "published_at": (now - timedelta(days=1)).isoformat()}

    incidents = ([story("AU", 5)]                        # one Severe attack: 81 points
                 + [story("IN", 1) for _ in range(40)]   # forty Minor stories: 40 points
                 + [story("FR", 2) for _ in range(5)])   # five Low stories: 15 points
    result = scoring.scores_for_week(incidents, now)
    assert result["AU"]["points_this_week"] == 81
    assert result["AU"]["score"] > result["IN"]["score"] > result["FR"]["score"]
    assert result["AU"]["serious_this_week"] == 1


def test_too_few_points_is_not_enough_data():
    now = datetime(2026, 12, 13, tzinfo=timezone.utc)
    two_minor = [{"kind": "news", "country": "NZ", "rating": 1,
                  "published_at": (now - timedelta(days=1)).isoformat()} for _ in range(2)]
    assert scoring.scores_for_week(two_minor, now)["NZ"]["band"] == "Not enough data"


def test_a_hospital_or_power_outage_counts_more_than_a_council_outage():
    hospital = rate_attack("Ransomware shuts down systems at regional hospital")
    council = rate_attack("Ransomware shuts down systems at regional council")
    assert hospital["rating"] == council["rating"] + 1
    assert "A health, power, water or transport service was disrupted" in hospital["reasons"]
    assert rate_attack("Hospital ransomware attack forces ambulances to be diverted")["rating"] == 4


def test_a_data_leak_at_an_energy_company_is_not_a_power_cut():
    r = rate_attack("Origin Energy confirms customer data accessed by cyberattack on subsidiary 1Bill")
    assert "An essential service was hit" in r["reasons"]
    assert "A health, power, water or transport service was disrupted" not in r["reasons"]
