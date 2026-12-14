"""
The country score, from 0 to 100.

In one sentence:
  "Each country's score shows how much more serious attack news it has this week than its
   own normal, scaled from 0 to 100."

How it works, step by step:
  1. Every story already has a rating from 1 (Minor) to 5 (Severe). Turn it into points,
     where each level up counts three times as much:
        Minor 1, Low 3, Moderate 9, Serious 27, Severe 81
     So one Severe attack outweighs dozens of minor stories, and a busy country full of
     small news doesn't beat a country with one very serious attack.
  2. Add up each country's points for this week (news stories and criminal claims together).
  3. Work out the country's normal week: its average points over the previous 4 weeks.
  4. Compare:  surge = (this week + 1) / (normal week + 1)
     The +1 stops a country going from 0 to 1 point looking like a huge jump.
  5. Turn the surge into a score:
        normal (surge 1) or less   -> 0
        twice normal               -> 50
        three times normal or more -> 100
  6. Countries with fewer than 9 points this week (less than one Moderate attack, or fewer
     than nine minor stories) get "Not enough data", because quiet isn't proof of safe.

Until the app has been collecting for at least 2 weeks it can't know what "normal" is, so for
that first stretch it ranks countries' points against each other instead (100 = the most points
this week) and the app says it is still learning.

History starts when the app first collected news, not at the oldest story date: a feed can
hold a months-old article, which doesn't mean we were watching back then. With 2 or 3 weeks
of history, the normal week is the average of the weeks we have.
"""
from collections import Counter
from datetime import datetime, timedelta, timezone

from . import database
from .countries import all_countries
from .rating import POINTS, rate_story

MIN_POINTS = 9
NORMAL_WEEKS = 4
SERIOUS = 4  # rating counted as "serious or worse" on the country screen
BANDS = [(75, "Severe"), (50, "High"), (25, "Elevated"), (0, "Low")]


def band_for(score: int | None) -> str:
    if score is None:
        return "Not enough data"
    return next(name for floor, name in BANDS if score >= floor)


def surge_to_0_1(this_week: float, normal_week: float) -> float:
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


def story_rating(incident: dict) -> int:
    """The story's 1 to 5 rating (worked out the same way as on its card)."""
    if "rating" in incident:
        return incident["rating"]
    return rate_story(incident)["rating"]


def _tally(incidents: list[dict], start: datetime, end: datetime) -> dict[str, Counter]:
    t = {"news": Counter(), "claims": Counter(), "serious": Counter(), "points": Counter()}
    for i in incidents:
        when = datetime.fromisoformat(i["published_at"])
        if start <= when < end:
            rating = story_rating(i)
            c = i["country"]
            t["claims" if i["kind"] == "ransomware" else "news"][c] += 1
            t["points"][c] += POINTS[rating]
            if rating >= SERIOUS:
                t["serious"][c] += 1
    return t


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

    now = _tally(incidents, week_start, week_end)
    before = _tally(incidents, normal_start, week_start)

    results, eligible = {}, {}
    for c in all_countries():
        code = c["iso2"]
        points = now["points"][code]
        normal = before["points"][code] / normal_weeks
        enough = points >= MIN_POINTS
        results[code] = {
            "news_this_week": now["news"][code],
            "ransomware_this_week": now["claims"][code],
            "serious_this_week": now["serious"][code],
            "points_this_week": points,
            "points_normal_week": round(normal, 1),
            "enough_data": enough,
        }
        if enough:
            eligible[code] = surge_to_0_1(points, normal) if knows_normal else points

    if not knows_normal:
        eligible = rank_0_to_1(eligible)

    for code, r in results.items():
        r["still_learning"] = not knows_normal
        r["score"] = round(100 * eligible[code]) if r["enough_data"] else None
        r["band"] = band_for(r["score"])
    return results


def country_scores(now: datetime | None = None) -> dict[str, dict]:
    """This week's scores plus a trend compared with last week."""
    now = now or datetime.now(timezone.utc)
    # Enough history for this week, last week, and each one's 4-week normal.
    since = now - timedelta(days=7 * (2 + NORMAL_WEEKS))
    incidents = database.incidents_since(since.isoformat())
    for i in incidents:  # rate each story once, not once per week it's counted in
        i["rating"] = story_rating(i)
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
