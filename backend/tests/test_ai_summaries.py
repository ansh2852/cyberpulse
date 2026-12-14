"""
Tests for the AI summaries: the made-up detail check, the fallback when the model
isn't running, the cache, and the news sites' own summaries we feed the model.
No test needs Ollama: the model's answers are faked.
"""
import sqlite3

import httpx
import pytest

from app import database, main, summaries
from app.sources import parse_feed
from tests.test_rules import ATOM_SAMPLE, GOOGLE_NEWS_SAMPLE

SOURCE = ("Headline: Hackers steal 14 million patient records from Medibank in Australia\n"
          "What the news site says: The insurer said names and home addresses were taken.")

STORY = {"id": "s1", "kind": "news", "country": "AU", "source": "Example", "url": None,
         "published_at": "2099-01-01T00:00:00+00:00", "details": "", "source_count": 1,
         "title": "Hackers steal 14 million patient records from Medibank in Australia",
         "site_summary": "The insurer said names and home addresses were taken."}


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.init_db()
    database.save_incidents([STORY])
    return database


class FakeReply:
    """Stands in for Ollama's answer."""
    status_code = 200

    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        pass

    def json(self):
        return {"message": {"content": self.text}}


# ---- the made-up detail check

def test_clean_summary_passes():
    summary = "Criminals stole 14 million patient records from Medibank in Australia. Names and home addresses were taken."
    assert summaries.made_up_details(summary, SOURCE) == []
    assert summaries.is_safe_to_show(summary, SOURCE)[0]


def test_invented_number_is_flagged():
    assert "number: 20" in summaries.made_up_details("Criminals stole 20 million records from Medibank.", SOURCE)


def test_invented_organisation_is_flagged():
    flags = summaries.made_up_details("Medibank and Optus were both attacked in Australia.", SOURCE)
    assert flags == ["name: Optus"]


def test_invented_country_and_month_are_flagged():
    flags = summaries.made_up_details("Medibank was attacked in New Zealand in March.", SOURCE)
    assert "country: NZ" in flags and "date: March" in flags
    assert "name: Zealand" not in flags  # part of a country name, not a separate name


def test_same_country_said_differently_is_not_flagged():
    # The source says Australia, the summary says Australian: same country.
    assert summaries.made_up_details("An Australian insurer lost patient records.", SOURCE) == []


def test_jargon_is_not_shown_to_users():
    ok, problems = summaries.is_safe_to_show("Medibank was hit by ransomware in Australia. Records were taken.", SOURCE)
    assert not ok and problems == ["jargon: ransomware"]


def test_model_notes_are_removed_and_only_two_sentences_kept():
    assert summaries.tidy("<think>Let me think.</think> First one. Second one. Third one.") == "First one. Second one."


def test_thinking_without_an_opening_tag_is_removed():
    assert summaries.tidy("We need two sentences.</think>Medibank lost records. Names were taken.") == \
        "Medibank lost records. Names were taken."


def test_model_thinking_aloud_is_not_shown():
    ok, problems = summaries.is_safe_to_show("We are to summarise the source text. Medibank lost records.", SOURCE)
    assert not ok and "thinking aloud" in problems[-1]


# ---- what the model reads

def test_news_sites_own_summary_is_kept_but_google_news_snippet_is_not():
    atom = {s["title"]: s for s in parse_feed(ATOM_SAMPLE, "Example Site")}
    assert atom["Ransomware gang hits Irish health service again"]["site_summary"] == "Systems were taken offline."
    google = parse_feed(GOOGLE_NEWS_SAMPLE, "Google News")
    assert all(s["site_summary"] == "" for s in google)  # it only repeats the headline


def test_claim_source_text_says_it_is_unconfirmed():
    claim = {"kind": "ransomware", "title": "Acme Plumbing",
             "details": "group: qilin. sector: Construction. data size: 120 GB. Files from the office."}
    text = summaries.source_text(claim)
    assert "not been confirmed" in text and "qilin" in text and "120 GB" in text and "Files from the office" in text


def test_old_database_gets_the_new_column(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:  # a database from before AI summaries existed
        conn.execute("CREATE TABLE incidents (id TEXT PRIMARY KEY, category TEXT, kind TEXT, country TEXT, title TEXT,"
                     " url TEXT, source TEXT, published_at TEXT, details TEXT, source_count INTEGER, is_sample INTEGER)")
    monkeypatch.setattr(database, "DB_PATH", path)
    database.init_db()
    with sqlite3.connect(path) as conn:
        columns = [row[1] for row in conn.execute("PRAGMA table_info(incidents)")]
    assert "site_summary" in columns


# ---- the fallback: if Ollama is off or the summary fails the check, the app shows the template

def test_ollama_off_falls_back_to_the_template(db, monkeypatch):
    def refuse(*args, **kwargs):
        raise httpx.ConnectError("connection refused")
    monkeypatch.setattr(summaries.httpx, "post", refuse)

    assert summaries.summarise_new_stories([STORY]) == 0
    card = main.cards_for([STORY])[0]
    assert card["ai_summary"] is None
    assert card["what_happened"]  # the template text is still there


def test_good_summary_is_saved_and_shown(db, monkeypatch):
    calls = []
    good = "Criminals stole 14 million patient records from Medibank in Australia. Names and home addresses were taken."
    monkeypatch.setattr(summaries.httpx, "post", lambda *a, **k: calls.append(1) or FakeReply(good))

    assert summaries.summarise_new_stories([STORY]) == 1
    assert main.cards_for([STORY])[0]["ai_summary"] == good
    summaries.summarise_new_stories([STORY])
    assert len(calls) == 1  # cached: the model isn't asked twice about the same text


def test_summary_with_made_up_details_is_not_shown(db, monkeypatch):
    calls = []
    bad = "Criminals stole 20 million records from Medibank and Optus. It happened in March."
    monkeypatch.setattr(summaries.httpx, "post", lambda *a, **k: calls.append(1) or FakeReply(bad))

    summaries.summarise_new_stories([STORY])
    assert main.cards_for([STORY])[0]["ai_summary"] is None
    saved = database.saved_summaries(["s1"])["s1"]
    assert saved["summary"] is None and "number: 20" in saved["flagged"]
    summaries.summarise_new_stories([STORY])
    assert len(calls) == 1  # the rejection is remembered too, so it isn't retried every 5 minutes


def test_changed_story_text_is_summarised_again(db, monkeypatch):
    monkeypatch.setattr(summaries.httpx, "post", lambda *a, **k: FakeReply(
        "Criminals stole 14 million patient records from Medibank in Australia. Names were taken."))
    summaries.summarise_new_stories([STORY])
    changed = dict(STORY, site_summary="The insurer said names, home addresses and phone numbers were taken.")
    assert main.cards_for([changed])[0]["ai_summary"] is None  # old summary no longer matches the text
    assert summaries.summarise_new_stories([changed]) == 1


def test_eval_checks_each_story_once():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[2] / "scripts" / "eval_summaries.py"
    spec = importlib.util.spec_from_file_location("eval_summaries", path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    stories = [
        {"title": "Caspian Raven hackers target energy and defense firms - The Record"},
        {"title": "Caspian Raven hackers target energy, defense firms - SecurityWeek"},
        {"title": "Qilin gang claims 365 victims in three months"},
    ]
    kept = script.drop_repeats(stories)
    assert [s["title"] for s in kept] == [stories[0]["title"], stories[2]["title"]]


def test_tidy_keeps_st_petersburg_in_one_sentence():
    answer = "Qilin claims 365 victims. Its boss may live in St. Petersburg, Russia. A third sentence."
    assert summaries.tidy(answer) == "Qilin claims 365 victims. Its boss may live in St. Petersburg, Russia."


def test_cut_off_site_text_is_trimmed_so_no_half_numbers_reach_the_model():
    cut = "The UK's cyber chief warned of attacks on British infrastructure by 20"
    assert summaries.trim_cut_off(cut) == "The UK's cyber chief warned of attacks on British infrastructure by …"
    two = "Ryanair says 500,000 passengers were affected. The provider said it was look"
    assert summaries.trim_cut_off(two) == "Ryanair says 500,000 passengers were affected."
    assert summaries.trim_cut_off("A full sentence. [...]") == "A full sentence."
    assert summaries.trim_cut_off("Job scams rank high … More → The post appeared first on Help Net Secu") \
        == "Job scams rank …"


def test_half_number_and_cut_off_summary_are_not_shown():
    ok, problems = summaries.is_safe_to_show("Attacks on UK systems are likely. They could come as early as 202",
                                             "Headline: UK warns of attacks\nWhat the news site says: by 20")
    assert not ok
    assert "number: 202" in problems
    assert any(p.startswith("cut off") for p in problems)


def test_no_false_alarm_for_hyphen_words_or_quotes():
    source = "Matters.AI uses context-aware AI. The Indian CERT said a group tracked as ‘Crafty Flacon’ attacks firms."
    summary = "A startup built an AI-based tool. A group called 'Crafty Flacon' attacks firms."
    assert summaries.made_up_details(summary, source) == []
