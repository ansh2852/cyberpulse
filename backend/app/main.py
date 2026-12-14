"""
The web server (FastAPI). It does two jobs:

1. In the background it collects new data and saves it to the database:
   news feeds every 5 minutes, GDELT and ransomware.live every 15.
2. It answers the web app's questions:

   GET /api/status               when each source last updated
   GET /api/countries            every country's score, for colouring the globe
   GET /api/countries/{code}     one country: score, why, and its news from the last 7 days
   GET /api/world                the overview: top stories from the last 2 days, busiest countries
   POST /api/ask                 "ask the news": a short answer from the saved stories, with its sources

Run it with:  uvicorn app.main:app --reload     (from the backend folder)
Interactive docs appear at http://localhost:8000/docs
"""
import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from fastapi.staticfiles import StaticFiles

from . import ask_news, database, demo_data, plain_english, scoring, sources, summaries
from .countries import all_countries, by_iso2
from .rating import rate_story

log = logging.getLogger("cyberpulse")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

DEMO = os.getenv("DEMO_DATA", "false").lower() == "true"
REFRESH_MINUTES = 5      # how often the news feeds are read
SLOW_SOURCES_EVERY = 3   # GDELT and ransomware.live on every 3rd round, so every 15 minutes


# ------------------------------------------------------------ collecting data

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def run_source(name: str, fetch):
    """Run one fetcher. A failing source is logged and recorded, but never stops the others."""
    try:
        new = database.save_incidents(fetch())
        database.mark_source(name, success_time=now_iso())
        log.info("%s: %d new", name, new)
    except Exception as error:  # network down, site changed its format, rate limited...
        database.mark_source(name, error=f"{type(error).__name__}: {error}"[:300])
        log.warning("%s failed: %s", name, error)


def backfill_news():
    """On the very first run, fetch the past 7 days one day at a time (250 stories per call).

    If one day fails, we keep the days we already have instead of throwing them away.
    """
    end = datetime.now(timezone.utc)
    collected = []
    for day in range(7):
        start = end - timedelta(days=1)
        try:
            collected += sources.fetch_gdelt(start=start, end=end)
        except Exception as error:
            if not collected:
                raise  # nothing at all yet, so count this run as failed and try again soon
            log.warning("gdelt: stopped the 7-day catch-up early: %s", error)
            break
        end = start
        time.sleep(6)  # GDELT asks for at most one request every 5 seconds
    return collected


def news_never_loaded() -> bool:
    statuses = {s["source"]: s for s in database.source_statuses()}
    return not (statuses.get("gdelt") or {}).get("last_success")


def refresh_all(round_number: int = 0):
    run_source("news sites", sources.fetch_feeds)
    if round_number % SLOW_SOURCES_EVERY == 0 or news_never_loaded():
        run_source("gdelt", backfill_news if news_never_loaded() else lambda: sources.fetch_gdelt("30min"))
    if round_number % SLOW_SOURCES_EVERY == 0:
        run_source("ransomware.live", sources.fetch_ransomware)


def summarise_recent():
    """After each refresh, write AI summaries for the newest stories that don't have one yet.
    If Ollama isn't running this does nothing, and the app keeps showing the template text."""
    week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    try:
        made = summaries.summarise_new_stories(database.incidents_since(week_ago))
        if made:
            log.info("AI summaries: wrote %d", made)
    except Exception as error:  # summaries are a bonus; never let them stop the news refresh
        log.warning("AI summaries failed: %s", error)


def tidy_saved_stories():
    """Remove saved stories that today's rules would place in another country, or
    that aren't attacks at all (an outage "with no evidence of a cyberattack")."""
    week_ago = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat()
    wrong = [i["id"] for i in database.incidents_since(week_ago) if not sources.still_belongs(i)]
    if wrong:
        database.delete_incidents(wrong)
        log.info("Removed %d stories that were in the wrong country or weren't attacks", len(wrong))


async def refresh_forever():
    round_number = 0
    while True:
        await asyncio.to_thread(refresh_all, round_number)  # run the slow network calls off the main thread
        await asyncio.to_thread(summarise_recent)
        round_number += 1
        await asyncio.sleep(REFRESH_MINUTES * 60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.init_db()
    task = None
    if DEMO:
        demo_data.load_sample()
        log.info("Loaded sample data (DEMO_DATA=true)")
    else:
        database.clear_sample_data()
        tidy_saved_stories()
        task = asyncio.create_task(refresh_forever())
    yield
    if task:
        task.cancel()


app = FastAPI(title="CyberPulse", lifespan=lifespan)


# ------------------------------------------------------- shaping the answers

def flag_code(iso2: str) -> str:
    return iso2.lower()


def source_label(incident: dict) -> str:
    """Where a story came from, said simply: a news site's name, or the leak-site tracker."""
    if incident.get("is_sample"):
        return "Sample data"
    if incident["kind"] == "ransomware":
        return "Criminal group's leak site"
    return incident.get("source") or "News report"


def attack_card(incident: dict, ai_summary: str | None = None) -> dict:
    """Everything the web app shows for one attack, in plain words.
    ai_summary is the checked AI summary if there is one; otherwise the app shows what_happened."""
    text = f"{incident['title']} {incident.get('details') or ''}"
    rating = rate_story(incident)
    return {
        "id": incident["id"],
        "country": incident["country"],
        "headline": incident["title"] if incident["kind"] == "news" else f"Criminals claim attack on {incident['title']}",
        "type": plain_english.attack_type(text),
        "is_claim": incident["kind"] == "ransomware",
        "rating": rating["rating"],
        "rating_label": rating["label"],
        "rating_reasons": rating["reasons"],
        "rating_may_change": rating["may_change"],
        "what_happened": plain_english.what_happened(incident),
        "ai_summary": ai_summary,
        "does_it_affect_me": plain_english.does_it_affect_me(incident, rating),
        "what_to_do": plain_english.what_to_do(incident, rating),
        "reported_by": incident.get("source_count") or 1,
        "source_label": source_label(incident),
        "published_at": incident["published_at"],
        "is_sample": bool(incident.get("is_sample")),
        # Only shown inside the optional "details" fold.
        "details": {"source": incident["source"], "link": incident["url"], "notes": incident.get("details") or ""},
    }


_score_cache = {"time": 0.0, "scores": {}}


def cards_for(incidents: list[dict]) -> list[dict]:
    """Cards for many stories at once, loading their saved AI summaries in one go."""
    ai = summaries.summaries_for(incidents)
    return [attack_card(i, ai.get(i["id"])) for i in incidents]


def current_scores() -> dict:
    """Scores are cheap to work out, but we keep them for a minute anyway."""
    if time.time() - _score_cache["time"] > 60:
        _score_cache.update(time=time.time(), scores=scoring.country_scores())
    return _score_cache["scores"]


# ------------------------------------------------------------------- routes

@app.get("/api/status")
def status():
    return {"demo": DEMO, "sources": database.source_statuses(), "refresh_minutes": REFRESH_MINUTES}


@app.get("/api/countries")
def countries():
    scores = current_scores()
    return [
        {"iso2": c["iso2"], "name": c["name"], "aliases": c["aliases"], "flag": flag_code(c["iso2"]),
         "lat": c["lat"], "lng": c["lng"], **scores.get(c["iso2"], {"score": None, "band": "Not enough data"})}
        for c in all_countries()
    ]


@app.get("/api/countries/{iso2}")
def country_detail(iso2: str):
    country = by_iso2().get(iso2.upper())
    if not country:
        raise HTTPException(404, "We don't know that country.")
    score = current_scores().get(country["iso2"], {})
    week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    recent = database.incidents_since(week_ago, country["iso2"])
    cards = cards_for(recent)
    # Worst first, then newest. The web app can re-sort them (top, latest, most reported).
    cards.sort(key=lambda c: (c["rating"], c["published_at"]), reverse=True)
    return {
        "iso2": country["iso2"], "name": country["name"], "flag": flag_code(country["iso2"]),
        **score,
        "score_in_words": plain_english.score_in_words(score.get("score"), score.get("enough_data", False)),
        "stories": cards[:60],
        "story_count": len(cards),
        "caveats": plain_english.CAVEATS,
    }


def top_stories(cards: list[dict], limit: int = 20, per_country: int = 2) -> list[dict]:
    """The best stories, but no more than two from one country, so one busy week can't fill the list."""
    picked, per = [], {}
    for card in cards:
        if per.get(card["country"], 0) < per_country:
            picked.append(card)
            per[card["country"]] = per.get(card["country"], 0) + 1
        if len(picked) == limit:
            break
    return picked


@app.get("/api/world")
def world():
    scores = current_scores()
    ranked = sorted((c for c in countries() if c["score"] is not None), key=lambda c: c["score"], reverse=True)
    now = datetime.now(timezone.utc)
    recent = database.incidents_since((now - timedelta(days=2)).isoformat())
    cards = cards_for(recent)
    # Top stories: confirmed news first, worst first, then the ones most sites are covering.
    cards.sort(key=lambda c: (not c["is_claim"], c["rating"], c["reported_by"], c["published_at"]), reverse=True)
    # One dot per country with an attack in the last 24 hours, for the pulsing rings on the globe.
    day_ago = (now - timedelta(days=1)).isoformat()
    rings = {}
    for card in (c for c in cards if c["published_at"] >= day_ago):
        c = by_iso2().get(card["country"])
        if c and c["iso2"] not in rings:
            rings[c["iso2"]] = {"iso2": c["iso2"], "lat": c["lat"], "lng": c["lng"], "rating": card["rating"]}
    return {
        "busiest": ranked[:5],
        "top_stories": top_stories(cards),
        "rings": list(rings.values()),
        "countries_with_data": sum(1 for s in scores.values() if s["enough_data"]),
    }


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=ask_news.MAX_QUESTION)


@app.post("/api/ask")
def ask(body: Question):
    """Answer a question from the saved stories only. The stories are always sent back,
    so the answer can be checked against them (and they're still useful if there's no answer)."""
    result = ask_news.ask(body.question)
    return {
        "question": result["question"],
        "status": result["status"],
        "answer": result["answer"],
        "message": result["message"],
        "sources": cards_for(result["sources"]),
        "other_matches": cards_for(result["other_matches"]),
    }


# Serve the built web app (after `npm run build`) from the same server.
WEB_APP = Path(os.getenv("WEB_APP_DIR", Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"))
if WEB_APP.exists():
    app.mount("/", StaticFiles(directory=WEB_APP, html=True), name="web")
