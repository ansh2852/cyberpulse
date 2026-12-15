"""
Ask the news: type a question, get a short answer written only from the stories we have saved,
with the stories it came from listed underneath.

How it works, step by step:
  1. question_parts()  split the question into search words, a country ("in Australia") and a
                       time window ("this week"). Everyday words like "what" or "attack" are dropped.
  2. find_stories()    look the words up in SQLite's built-in word search (FTS5). It finds stories
                       that use the same words, ranks them (words in the headline count most), and
                       keeps a story only if it has at least half of the question's words.
  3. ask_model()       send the question and the stories, numbered [1] [2]..., to the same local
                       model that writes the summaries. Rules: use only these stories, say which
                       story each fact came from, and reply NOT COVERED if they don't answer it.
  4. check_answer()    run the same made-up detail check as the summaries, check that every
                       [number] points to a real story, and that an answer using a criminal
                       group's claim says it is a claim. An answer that fails is not shown.
  5. Whatever happens, the stories found are shown. If the model is off or its answer fails the
     check, you still get the matching stories, just without a written answer.

Word search finds the words you type, not their meaning: "hospital" also finds "hospitals"
(it knows word endings), but it won't find "health service". That is its main weakness.
"""
import logging
import re
import sqlite3
from datetime import datetime, timedelta, timezone

from . import database, summaries
from .countries import by_iso2, find_victim_countries, remove_countries
from .rating import rate_story

log = logging.getLogger("cyberpulse")

MAX_QUESTION = 200   # characters
MAX_STORIES = 6      # stories given to the model; a small model does best with a short list
MIN_SHARE = 0.5      # a story needs at least half of the question's search words

# Words that say nothing about which story you mean. "attack" and "hack" are here because
# nearly every story uses them, so they would match everything.
STOP_WORDS = set("""a an the and or but if of to in on at by for from with about into over after before
is are was were be been being am do does did done has have had having can could will would should may might
what which who whom whose when where why how any some all each every this that these those there here it its
i me my we us our you your they them their he she his her one ones much many more most other than then
anyone anybody someone somebody
anything something everything nothing please tell show give list know find any news story stories recent
recently latest happened happen happening going on new also just still yet ever
cyber cyberattack cyberattacks attack attacks attacked hack hacks hacked hacker hackers hacking incident incidents
today yesterday week weeks month months day days last past this hour hours 24 7 30""".split())

# Time words -> how many days back to look.
TIME_WINDOWS = [
    (re.compile(r"\b(today|last 24 hours|past 24 hours|past day)\b", re.I), 1),
    (re.compile(r"\byesterday\b", re.I), 2),
    (re.compile(r"\b(this|last|past) week\b|\b(last|past) 7 days\b", re.I), 7),
    (re.compile(r"\b(this|last|past) month\b|\b(last|past) 30 days\b", re.I), 30),
]

RULES = """You answer questions about cyber attack news for ordinary people, using only the numbered STORIES.
Rules:
1. Use only facts in the STORIES. Never add a number, name, organisation, place or date that is not in them.
2. After each fact, put the number of the story it came from in square brackets, like [2].
3. If the STORIES don't answer the question, reply with exactly: NOT COVERED
4. Write at most three short sentences in plain English. Don't use technical words like ransomware,
   phishing, malware, DDoS, exploit, vulnerability, zero-day, threat actor or breach. Say criminals,
   fake emails, harmful software, security hole or data theft instead.
5. A claim posted by a criminal group is not confirmed. Say that the group claims it.
Reply with the answer only."""

# An answer that is really "the stories don't say", even if the model didn't use the exact words.
NOT_COVERED = re.compile(r"not covered|(stories|they|these)\s+(do not|don't|does not|doesn't)\s+"
                         r"(say|mention|answer|cover|include)|no (information|stories?) (about|on)", re.I)
# Words that often start an answer to a question ("Yes, ...", "About 500,000 ...").
# Without these, the made-up detail check reads a capitalised "Yes" as an unknown name.
ANSWER_FIRST_WORDS = frozenset("""yes no about around approximately nearly almost roughly over
under unknown according""".split())
CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
# Words that show an answer treats a criminal group's post as a claim, not a fact.
# "Yes, a hotel was attacked [1]" fails when [1] is a claim; "A group claims it attacked a hotel [1]" passes.
CLAIM_WORDS = re.compile(r"\bclaim|\bnot (been )?confirmed|\bunconfirmed|\balleg", re.I)

MESSAGES = {
    "answered": None,
    "not_covered": "The stored news doesn't cover that. These are the closest stories we found.",
    "no_matches": "The stored news doesn't cover that. Try other words, like a company, a country or a kind of attack.",
    "ai_off": "Written answers are off, so here are the stories that match your words.",
    "not_checked": "We couldn't write an answer that passed our check, so here are the stories that match your words.",
    "unavailable": "Searching the news isn't working on this computer right now.",
}


# ------------------------------------------------------------ 1. reading the question

def question_parts(question: str) -> dict:
    """Search words, countries and a time window from a question.

    "Which hospitals in Australia were attacked this week?"
      -> words ['hospitals'], countries {'AU'}, days 7
    A country named as the attacker ("Chinese hackers") isn't used as a filter.
    """
    countries = find_victim_countries(question)
    days = next((d for pattern, d in TIME_WINDOWS if pattern.search(question)), None)
    text = remove_countries(question) if countries else question
    words = []
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        if word not in STOP_WORDS and len(word) > 1 and word not in words:
            words.append(word)
    return {"words": words[:8], "countries": countries, "days": days}


# ------------------------------------------------------------ 2. finding the stories

def _filters(parts: dict) -> tuple[str, list]:
    sql, params = "", []
    if parts["countries"]:
        sql += f" AND i.country IN ({','.join('?' * len(parts['countries']))})"
        params += sorted(parts["countries"])
    if parts["days"]:
        sql += " AND i.published_at >= ?"
        params.append((datetime.now(timezone.utc) - timedelta(days=parts["days"])).isoformat())
    return sql, params


def find_stories(parts: dict, limit: int = MAX_STORIES) -> list[dict]:
    """The stored stories that best match the question, best first."""
    where, params = _filters(parts)
    with database.connect() as conn:
        if not parts["words"]:
            # Only a country or a time ("What happened in Japan this week?"): the most serious stories.
            if not where:
                return []
            rows = [dict(r) for r in conn.execute(f"SELECT i.* FROM incidents i WHERE 1=1{where}", params)]
            rows.sort(key=lambda s: (rate_story(s)["rating"], s["published_at"]), reverse=True)
            return drop_repeats(rows)[:limit]

        # Each word goes in double quotes, so nothing typed can be read as a search command.
        match = " OR ".join(f'"{w}"' for w in parts["words"])
        # bm25 ranks the matches. The numbers weight the columns: headline 10, news summary 5, other notes 2.
        candidates = [dict(r) for r in conn.execute(
            f"""SELECT i.*, i.rowid AS row_number FROM story_search
                JOIN incidents i ON i.rowid = story_search.rowid
                WHERE story_search MATCH ?{where}
                ORDER BY bm25(story_search, 10.0, 5.0, 2.0) LIMIT 40""", [match, *params])]
        if not candidates:
            return []
        # Which stories contain each word (the search knows word endings, so we ask it, not Python).
        has_word = {w: {r[0] for r in conn.execute(
                        "SELECT rowid FROM story_search WHERE story_search MATCH ?", [f'"{w}"'])}
                    for w in parts["words"]}
    needed = max(1, round(len(parts["words"]) * MIN_SHARE + 0.01))  # half, rounded up
    kept = [s for s in candidates if sum(s["row_number"] in rows for rows in has_word.values()) >= needed]
    for s in kept:
        s.pop("row_number")
    return drop_repeats(kept)[:limit]


def drop_repeats(stories: list[dict], overlap: float = 0.6) -> list[dict]:
    """Several news sites often run the same story with nearly the same headline.
    Keep the first (best match) and skip the copies, so one story can't fill the list."""
    kept, seen = [], []
    for story in stories:
        words = set(re.findall(r"[a-z0-9]{3,}", story["title"].lower()))
        if words and any(len(words & other) / len(words | other) >= overlap for other in seen):
            continue
        kept.append(story)
        seen.append(words)
    return kept


# ------------------------------------------------------------ 3. asking the model

def story_text(number: int, incident: dict) -> str:
    """One numbered story, as the model sees it: when, where, and what we know."""
    when = datetime.fromisoformat(incident["published_at"]).strftime("%d %B %Y").lstrip("0")
    country = (by_iso2().get(incident["country"]) or {}).get("name", "unknown country")
    kind = "criminal group's claim, not confirmed" if incident["kind"] == "ransomware" else "news report"
    body = summaries.source_text(incident)
    return f"[{number}] {when}, {country}, {kind}\n{body[:900]}"


def ask_model(question: str, stories: list[dict]) -> tuple[str, str]:
    """Returns the model's answer and the exact story text it was given (for the check)."""
    source = "\n\n".join(story_text(n, s) for n, s in enumerate(stories, start=1))
    answer = summaries.chat(RULES, f"STORIES:\n{source}\n\nQUESTION: {question}", num_predict=220)
    return answer, source


# ------------------------------------------------------------ 4. checking the answer

def check_answer(answer: str, source: str, story_count: int,
                 claims: frozenset = frozenset()) -> tuple[str, list[int], list[str]]:
    """Returns (status, cited story numbers, problems). status is answered, not_covered or not_checked.
    claims: the numbers of the stories that are a criminal group's claim, not a news report."""
    answer = (answer or "").strip()
    if not answer or NOT_COVERED.search(answer):
        return "not_covered", [], []
    cited = []
    for group in CITATION.findall(answer):
        for n in group.split(","):
            if int(n) not in cited:
                cited.append(int(n))
    problems = []
    if not cited:
        problems.append("no sources: the answer doesn't say which story each fact came from")
    problems += [f"source [{n}] doesn't exist" for n in cited if not 1 <= n <= story_count]
    plain = CITATION.sub("", answer)
    cited_claims = [n for n in cited if n in claims]
    if cited_claims and not CLAIM_WORDS.search(plain):
        which = " and ".join(f"[{n}]" for n in cited_claims)
        problems.append(f"claim stated as fact: story {which} is a criminal group's claim, "
                        "but the answer doesn't say so" if len(cited_claims) == 1 else
                        f"claim stated as fact: stories {which} are criminal groups' claims, "
                        "but the answer doesn't say so")
    problems += summaries.made_up_details(plain, source, first_words=ANSWER_FIRST_WORDS)
    problems += [f"jargon: {w}" for w in summaries.uses_jargon(plain)]
    if summaries.THINKING_ALOUD.match(plain):
        problems.append("not an answer: the model was thinking aloud")
    if len(plain) > 700:
        problems.append("too long")
    return ("not_checked" if problems else "answered"), cited, problems


def renumber(answer: str, cited: list[int]) -> str:
    """The sources are listed in the order the answer uses them, so [3] [1] becomes [1] [2]."""
    new = {old: i for i, old in enumerate(cited, start=1)}
    return CITATION.sub(lambda m: "[" + ", ".join(str(new[int(n)]) for n in m.group(1).split(",")) + "]", answer)


# ------------------------------------------------------------ putting it together

def ask(question: str) -> dict:
    """Answer one question. Returns status, answer (or None), a plain message, and the stories:
    sources (the ones the answer used) and other_matches (found, but not used)."""
    question = re.sub(r"\s+", " ", question or "").strip()[:MAX_QUESTION]
    result = {"question": question, "status": "no_matches", "answer": None, "raw_answer": "", "problems": [],
              "sources": [], "other_matches": []}
    try:
        stories = find_stories(question_parts(question))
    except sqlite3.OperationalError as error:  # e.g. this computer's SQLite has no word search
        log.warning("ask the news: search failed: %s", error)
        return {**result, "status": "unavailable", "message": MESSAGES["unavailable"]}
    if not stories:
        return {**result, "message": MESSAGES["no_matches"]}

    status, cited, problems, answer, raw = "ai_off", [], [], None, ""
    if summaries.ENABLED:
        try:
            raw, source = ask_model(question, stories)
            claims = frozenset(n for n, s in enumerate(stories, start=1) if s["kind"] == "ransomware")
            status, cited, problems = check_answer(raw, source, len(stories), claims)
            if status == "answered":
                answer = renumber(raw.strip(), cited)
            elif problems:
                log.info("ask the news: answer not shown (%s)", "; ".join(problems))
        except summaries.ModelUnavailable as error:
            log.info("ask the news: no written answer: %s", error)
        except Exception as error:  # an odd reply from the model shouldn't break the search
            log.warning("ask the news: model failed: %s", error)
            status = "not_checked"

    used = [stories[n - 1] for n in cited] if status == "answered" else []
    # raw_answer is what the model wrote, shown or not. Only the check script uses it, so a
    # person can see what was blocked; the web app never shows it.
    return {**result, "status": status, "answer": answer, "raw_answer": raw.strip(), "problems": problems,
            "message": MESSAGES[status], "sources": used,
            "other_matches": [s for s in stories if s not in used]}
