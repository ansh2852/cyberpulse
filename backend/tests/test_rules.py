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
    assert result["AU"]["news_part"] == 48         # (75+1)/(25+1) = 2.9x normal -> 48 of the 50 points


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
