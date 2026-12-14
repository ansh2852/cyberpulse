"""
The country score, from 0 to 100.

In one sentence:
  "Each country's score shows how much more cyber attack news and ransomware
   activity it has this week than its own normal, scaled from 0 to 100."

How it works, step by step:
  1. Count, for each country, this week's cyber news stories and ransomware
     claims.
  2. Work out the country's normal week: its average over the previous 4 weeks.
  3. Compare:  surge = (this week + 1) / (normal week + 1)
     The +1 stops a country going from 0 to 1 story looking like a huge jump.
  4. Turn each surge into a 0 to 1 value:
        normal (surge 1) or less  -> 0
        twice normal              -> 0.5
        three times normal or more-> 1
  5. Score = 100 x (0.5 x news value + 0.5 x ransomware value)
  6. Countries with fewer than 20 stories and no ransomware claims this week
     get "Not enough data" instead of a score, because quiet isn't proof of safe.

Until the app has been collecting for at least 2 weeks it can't know what
"normal" is, so for that first stretch it ranks countries against each other
instead (1 = the busiest country this week) and the app says it is still learning.
History starts when the app first collected news, not at the oldest story date:
a feed can hold a months-old article, which doesn't mean we were watching back then.
With 2 or 3 weeks of history, the normal week is the average of the weeks we have.
"""
from collections import Counter
from datetime import datetime, timedelta, timezone

from . import database
from .countries import all_countries

WEIGHT_NEWS = 0.5
WEIGHT_RANSOMWARE = 0.5
MIN_STORIES = 20
NORMAL_WEEKS = 4

BANDS = [(75, "Severe"), (50, "High"), (25, "Elevated"), (0, "Low")]


def band_for(score: int | None) -> str:
    if score is None:
        return "Not enough data"
    return next(name for floor, name in BANDS if score >= floor)


def surge_to_0_1(this_week: int, normal_week: float) -> float:
    surge = (this_week + 1) / (normal_week + 1)
    return min(max((surge - 1) / 2, 0.0), 1.0)


def rank_0_to_1(values: dict[str, float]) -> dict[str, float]:
    """Each country's share of other countries with a smaller value. 0 stays 0."""
    others = len(values) - 1
    ranks = {}
    for country, value in values.items():
        if value <= 0 or others == 0:
            ranks[country] = 0.0 if value <= 0 else 1.0
        else:
            smaller = sum(1 for v in values.values() if v < value)
            ranks[country] = smaller / others
    return ranks


def _count(incidents: list[dict], start: datetime, end: datetime) -> tuple[Counter, Counter]:
    news, ransom = Counter(), Counter()
    for i in incidents:
        t = datetime.fromisoformat(i["published_at"])
        if start <= t < end:
            (ransom if i["kind"] == "ransomware" else news)[i["country"]] += 1
    return news, ransom


def scores_for_week(incidents: list[dict], week_end: datetime,
                    collecting_since: datetime | None = None) -> dict[str, dict]:
    """Scores for the 7 days ending at week_end. collecting_since is when the app first
    collected news (if not given, the oldest story's date is used)."""
    week_start = week_end - timedelta(days=7)
    if collecting_since is None:
        collecting_since = min((datetime.fromisoformat(i["published_at"]) for i in incidents), default=week_end)
    weeks_known = int((week_start - collecting_since) / timedelta(weeks=1))  # full weeks before this one
    knows_normal = weeks_known >= 2
    normal_weeks = max(1, min(NORMAL_WEEKS, weeks_known))
    normal_start = week_start - timedelta(weeks=normal_weeks)

    news, ransom = _count(incidents, week_start, week_end)
    old_news, old_ransom = _count(incidents, normal_start, week_start)

    results = {}
    eligible_news, eligible_ransom = {}, {}
    for c in all_countries():
        code = c["iso2"]
        enough = news[code] >= MIN_STORIES or ransom[code] > 0
        results[code] = {
            "news_this_week": news[code],
            "ransomware_this_week": ransom[code],
            "news_normal_week": round(old_news[code] / normal_weeks, 1),
            "ransomware_normal_week": round(old_ransom[code] / normal_weeks, 1),
            "enough_data": enough,
        }
        if enough:
            if knows_normal:
                eligible_news[code] = surge_to_0_1(news[code], old_news[code] / normal_weeks)
                eligible_ransom[code] = surge_to_0_1(ransom[code], old_ransom[code] / normal_weeks)
            else:  # still learning: compare countries with each other
                eligible_news[code] = news[code]
                eligible_ransom[code] = ransom[code]

    if not knows_normal:
        eligible_news = rank_0_to_1(eligible_news)
        eligible_ransom = rank_0_to_1(eligible_ransom)
    for code, r in results.items():
        r["still_learning"] = not knows_normal
        if r["enough_data"]:
            r["news_part"] = round(100 * WEIGHT_NEWS * eligible_news[code])
            r["ransomware_part"] = round(100 * WEIGHT_RANSOMWARE * eligible_ransom[code])
            r["score"] = r["news_part"] + r["ransomware_part"]
        else:
            r["news_part"] = r["ransomware_part"] = r["score"] = None
        r["band"] = band_for(r["score"])
    return results


def country_scores(now: datetime | None = None) -> dict[str, dict]:
    """This week's scores plus a trend compared with last week."""
    now = now or datetime.now(timezone.utc)
    # Enough history for this week, last week, and each one's 4-week normal.
    since = now - timedelta(days=7 * (2 + NORMAL_WEEKS))
    incidents = database.incidents_since(since.isoformat())
    started = database.collecting_since()
    started = datetime.fromisoformat(started) if started else now

    this_week = scores_for_week(incidents, now, started)
    last_week = scores_for_week(incidents, now - timedelta(days=7), started)
    for code, r in this_week.items():
        before = last_week[code]["score"]
        if r["score"] is None or before is None:
            r["trend"] = None
        elif r["score"] - before >= 5:
            r["trend"] = "up"
        elif before - r["score"] >= 5:
            r["trend"] = "down"
        else:
            r["trend"] = "steady"
    return this_week
