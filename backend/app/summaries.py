"""
AI summaries: two plain-English sentences per story, written by a small AI model
that runs on your own computer. Free, private, no account or key.

How it works, step by step:
  1. source_text()   collect the only text we have about the story: the headline, the news
                     site's own short summary, or for a criminal claim, what the group posted.
  2. ask_model()     send that text to Qwen3 4B (instruct version) through Ollama (a free program that runs AI
                     models locally) with strict rules: two sentences, no jargon, and nothing
                     that isn't in the text.
  3. made_up_details()  check the answer. Any number, name, country or month in the summary
                     that never appears in the source text counts as made up.
  4. If the check finds anything, or the summary uses jargon, we throw it away and the app
     shows the old template text instead. Same if Ollama isn't running. The app never breaks.
  5. Good or bad, the result is saved in SQLite (ai_summaries table), so each story is only
     sent to the model once. A fingerprint of the source text is saved too: if the text changes,
     the story is summarised again.

Summaries are made in the background after each news refresh. Web pages only read saved ones,
so opening a story is never slowed down by the model.
"""
import hashlib
import logging
import os
import re
from datetime import datetime, timezone

import httpx

from . import database
from .countries import find_countries, remove_countries

log = logging.getLogger("cyberpulse")

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
# The "instruct" version answers straight away. Plain "qwen3:4b" is a thinking model that writes
# out its reasoning first and ignores think=false, so its answers can't be used here.
MODEL = os.getenv("SUMMARY_MODEL", "qwen3:4b-instruct")
ENABLED = os.getenv("AI_SUMMARIES", "on").lower() != "off"
PROMPT_VERSION = "2"     # change this when the prompt changes, so old summaries are made again
PER_ROUND = 30           # stories summarised after each refresh (about 2 to 4 seconds each on a laptop GPU)

RULES = """You write short summaries of cyber attack news for ordinary people.
Rules:
1. Write exactly two sentences.
2. Use only facts in the SOURCE TEXT. Never add a number, name, organisation, place or date that is not in it.
3. Use plain English. Don't use technical words like ransomware, phishing, malware, DDoS, exploit,
   vulnerability, zero-day, threat actor or breach. Say criminals, fake emails, harmful software,
   security hole or data theft instead.
4. If the source text is a criminal group's claim, say that the group claims it and it isn't confirmed.
5. If something isn't in the text, don't guess. You may say it isn't known yet.
6. The text may stop part way through, marked with "…". Don't finish a cut-off sentence.
Reply with the two sentences only."""

# Words our users shouldn't see. A summary that uses one is thrown away.
JARGON = re.compile(r"\b(ransomware|phishing|malware|ddos|exploit\w*|vulnerabilit\w*|zero-day|threat actors?|"
                    r"botnet|infostealer|cve-\d+|apt\d*|payload|exfiltrat\w*)\b", re.IGNORECASE)


class ModelUnavailable(Exception):
    """Ollama isn't running, or the model isn't downloaded."""


# ------------------------------------------------------------ 1. the source text

def trim_cut_off(text: str) -> str:
    """News sites often cut their summary mid-sentence ("...infrastructure by 20"). A half number
    invites the model to finish it ("as early as 202"), so cut back to the last full sentence,
    or failing that drop the last (maybe half) word and mark the cut with "…"."""
    text = re.sub(r"\s*More →.*$", "", text.strip())  # "More → The post ... appeared first on ..." footers
    text = re.sub(r"\s*(\[\.\.\.\]|\[…\]|…|\.\.\.)\s*$", "", text)
    if not text or re.search(r"""[.!?]["'”’)]?$""", text):
        return text
    ends = [m.end() for m in re.finditer(r"""[.!?]["'”’)]?(?=\s+[A-Z“"])""", text)]
    if ends and ends[-1] > len(text) // 3:
        return text[:ends[-1]]
    return text.rsplit(" ", 1)[0].rstrip(",;:–- ") + " …"


def source_text(incident: dict) -> str:
    """Everything we know about the story, as plain text. The model sees nothing else."""
    if incident["kind"] == "ransomware":
        details = incident.get("details") or ""
        group = re.search(r"group: ([^.]+)\.", details)
        sector = re.search(r"sector: ([^.]+)\.", details)
        size = re.search(r"data size: ([^.]+?)\.(?:\s|$)", details)
        description = re.sub(r"^group: [^.]+\.\s*(sector: [^.]+\.\s*)?(data size: [^.]*?\.\s)?", "", details).strip()
        lines = ["This is a claim posted by a criminal group on its own website. It has not been confirmed.",
                 f"Organisation the group says it attacked: {incident['title']}"]
        if group:
            lines.append(f"Group: {group.group(1)}")
        if sector and sector.group(1) not in ("unknown", "Not Found"):
            lines.append(f"Industry: {sector.group(1)}")
        if size and size.group(1) not in ("unknown", "None"):
            lines.append(f"Amount of data the group says it took: {size.group(1)}")
        if description and description not in ("N/A",):
            lines.append(f"What the group posted: {description[:800]}")
        return "\n".join(lines)
    lines = [f"Headline: {incident['title']}"]
    if incident.get("site_summary"):
        lines.append(f"What the news site says: {trim_cut_off(incident['site_summary'])}")
    return "\n".join(lines)


def fingerprint(text: str) -> str:
    return hashlib.sha1(f"{MODEL}|{PROMPT_VERSION}|{text}".encode()).hexdigest()[:16]


# ------------------------------------------------------------ 2. asking the model

def chat(system: str, user: str, num_predict: int = 160, timeout: float = 60) -> str:
    """Send one message to the local model and return its reply with any thinking notes removed.
    Used for the summaries and for "ask the news"."""
    try:
        response = httpx.post(f"{OLLAMA_URL}/api/chat", timeout=timeout, json={
            "model": MODEL,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "stream": False,
            "think": False,  # Qwen3 can "think out loud" first; we only want the answer
            "options": {"temperature": 0.2, "num_predict": num_predict},  # low temperature = less inventing
        })
    except httpx.HTTPError as error:
        raise ModelUnavailable(f"can't reach Ollama at {OLLAMA_URL}: {type(error).__name__}") from error
    if response.status_code == 404:
        raise ModelUnavailable(f"model {MODEL} isn't downloaded. Run: ollama pull {MODEL}")
    response.raise_for_status()
    return strip_thinking(response.json()["message"]["content"])


def ask_model(text: str, timeout: float = 60) -> str:
    """Send the source text to the local model and return its summary, tidied up."""
    return tidy(chat(RULES, f"SOURCE TEXT:\n{text}\n\nWrite the two-sentence summary.", timeout=timeout))


def strip_thinking(answer: str) -> str:
    """Remove any thinking notes and squash spaces."""
    answer = re.sub(r"<think>.*?</think>", "", answer, flags=re.DOTALL)
    if "</think>" in answer:  # thinking models sometimes leave out the opening tag
        answer = answer.rsplit("</think>", 1)[1]
    return re.sub(r"\s+", " ", answer).strip()


def tidy(answer: str) -> str:
    """Remove any thinking notes, squash spaces, and keep at most two sentences."""
    answer = strip_thinking(answer).strip('"')
    sentences = []
    for piece in re.split(r"(?<=[.!?])\s+(?=[A-Z])", answer):
        if sentences and ABBREVIATION.search(sentences[-1]):
            sentences[-1] += " " + piece  # "St. Petersburg" is one sentence, not two
        else:
            sentences.append(piece)
    return " ".join(sentences[:2])


# Short words with a full stop that don't end a sentence.
ABBREVIATION = re.compile(r"\b(St|Mt|Mr|Mrs|Ms|Dr|Prof|Gov|Sen|Rep|Gen|Lt|Col|Sgt|Jr|Sr|Inc|Ltd|Co|Corp|"
                          r"No|vs|approx|U\.S|U\.K|U\.N|E\.U)\.$")


# ------------------------------------------------------------ 3. the made-up detail check

MONTHS = ("january february march april may june july august september october november december "
          "jan feb mar apr jun jul aug sep sept oct nov dec").split()
# Capitalised words that are fine at the start of a sentence even if the source doesn't use them.
EVERYDAY_WORDS = set("""the a an this that these those it its they their there it's he she we you if in on at
for from with without after before during while when where what who how some many most more no not all
any both each one only also but and or so as by of to criminals criminal hackers people customers users
patients staff company companies organisation organisations group groups data details information
services service systems system news reports report police officials nobody someone anyone everyone
records files names emails details here such other another however although because since until
isn't it's there's that's they're what's""".split())


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def made_up_details(summary: str, source: str, first_words: frozenset = frozenset()) -> list[str]:
    """Things in the summary that never appear in the source text.

    Checks numbers (including years), countries, months and capitalised names. Each is
    returned as 'kind: value', e.g. 'number: 14' or 'name: Medibank'.
    first_words: extra words that are fine at the start of a sentence (the summaries use none;
    "ask the news" adds words like "Yes" and "About" that start answers to questions).
    """
    flags = []
    source_lower = source.lower()
    source_words = set(re.findall(r"[a-z0-9]+", source_lower))

    for number in sorted(_numbers(summary) - _numbers(source)):
        flags.append(f"number: {number}")

    for country in sorted(find_countries(summary) - find_countries(source)):
        flags.append(f"country: {country}")

    for month in re.findall(r"[A-Za-z]+", summary):
        if month.lower() in MONTHS and month[0].isupper() and month.lower() not in source_words:
            flags.append(f"date: {month}")

    # Names and organisations: capitalised words the source never uses.
    for sentence in re.split(r"(?<=[.!?])\s+", remove_countries(summary)):
        words = re.findall(r"[A-Za-z][\w&'-]*", sentence)
        for position, word in enumerate(words):
            plain = re.sub(r"'s$", "", word).strip("'-")  # 'Crafty Flacon' -> Flacon
            if not plain:
                continue
            if "-" in plain:  # "AI-based": only the capitalised parts need to be in the source
                parts = [p for p in plain.split("-") if p[:1].isupper()]
                if all(p.lower() in source_words for p in parts):
                    continue
            if not plain[0].isupper() or plain.lower() in MONTHS:
                continue
            if position == 0 and (plain.lower() in EVERYDAY_WORDS or plain.lower() in first_words):
                continue  # just the first word of the sentence
            if plain.lower() in source_words or plain.lower() in source_lower:
                continue
            flags.append(f"name: {plain}")
    return flags


def uses_jargon(summary: str) -> list[str]:
    return sorted({m.lower() for m in JARGON.findall(summary)})


# How a model's reasoning starts, as opposed to a summary of a news story.
THINKING_ALOUD = re.compile(r"^(we are|we need|we have|i need|i will|i'll|let me|let's|okay|ok,|alright|"
                            r"first,|so,|hmm|the user|the task|the source text|here is|here's|summary:)",
                            re.IGNORECASE)


def is_safe_to_show(summary: str, source: str) -> tuple[bool, list[str]]:
    """A summary is shown only if it has nothing made up, no jargon, and isn't the model thinking aloud."""
    problems = made_up_details(summary, source) + [f"jargon: {w}" for w in uses_jargon(summary)]
    if THINKING_ALOUD.match(summary or ""):
        problems.append("not a summary: the model was thinking aloud")
    if not summary or len(summary) > 450:
        problems.append("empty or too long")
    elif not re.search(r"""[.!?]["'”’)]?$""", summary):
        problems.append("cut off: the summary stops mid-sentence")
    return not problems, problems


# ------------------------------------------------------------ 4 and 5. making and saving them

def summarise_new_stories(incidents: list[dict], limit: int = PER_ROUND) -> int:
    """Summarise stories that don't have a saved summary for their current text. Returns how many were made."""
    if not ENABLED:
        return 0
    saved = database.saved_summaries([i["id"] for i in incidents])
    made = 0
    for incident in incidents:
        if made >= limit:
            break
        text = source_text(incident)
        hash_ = fingerprint(text)
        if saved.get(incident["id"], {}).get("source_hash") == hash_:
            continue  # already done for this exact text
        try:
            summary = ask_model(text)
        except ModelUnavailable as error:
            log.info("AI summaries skipped: %s", error)
            return made  # no point trying the rest this round
        except Exception as error:  # a single odd answer shouldn't stop the others
            log.warning("AI summary failed for %s: %s", incident["id"], error)
            continue
        ok, problems = is_safe_to_show(summary, text)
        database.save_summary(incident["id"], hash_, summary if ok else None, problems, MODEL,
                              datetime.now(timezone.utc).isoformat())
        made += 1
    return made


def summaries_for(incidents: list[dict]) -> dict[str, str]:
    """The saved, checked AI summaries for these stories (story id -> summary).
    A summary only counts if it was made from the story's current text."""
    saved = database.saved_summaries([i["id"] for i in incidents])
    result = {}
    for incident in incidents:
        row = saved.get(incident["id"])
        if row and row["summary"] and row["source_hash"] == fingerprint(source_text(incident)):
            result[incident["id"]] = row["summary"]
    return result
