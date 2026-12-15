"""
Tests for "ask the news": the word search, the answer check, and what happens when the
model is off or says the stories don't cover the question. No test needs Ollama: the
model's answers are faked.
"""
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app import ask_news, database, main, summaries
from tests.test_ai_summaries import FakeReply


def ago(days: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


STORIES = [
    {"id": "ryanair", "kind": "news", "country": "IE", "source": "news site", "published_at": ago(1),
     "title": "Ryanair data breach at payment provider impacts 500,000 passengers",
     "site_summary": "Irish airline Ryanair said personal information of about 500,000 passengers was exposed."},
    {"id": "hospital", "kind": "news", "country": "AU", "source": "news site", "published_at": ago(2),
     "title": "Sydney hospital systems down after cyberattack",
     "site_summary": "Staff are using paper records while the hospitals' computer systems are restored."},
    {"id": "old", "kind": "news", "country": "AU", "source": "news site", "published_at": ago(20),
     "title": "Council website attacked last month", "site_summary": ""},
    {"id": "claim", "kind": "ransomware", "country": "DE", "source": "ransomware.live", "published_at": ago(1),
     "title": "Mader Systemtechnik", "site_summary": "",
     "details": "group: thegentlemen. sector: unknown. A computer repair workshop in Freudenstadt."},
]


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.init_db()
    database.save_incidents(STORIES)
    return database


def found(question: str) -> list[str]:
    return [s["id"] for s in ask_news.find_stories(ask_news.question_parts(question))]


def fake_model(monkeypatch, reply: str) -> list:
    calls = []
    monkeypatch.setattr(summaries, "ENABLED", True)
    monkeypatch.setattr(summaries.httpx, "post", lambda *a, **k: calls.append(k["json"]) or FakeReply(reply))
    return calls


# ---- reading the question

def test_question_is_split_into_words_country_and_time():
    parts = ask_news.question_parts("Which hospitals in Australia were attacked this week?")
    assert parts == {"words": ["hospitals"], "countries": {"AU"}, "days": 7}


def test_an_attacker_country_is_not_used_as_a_filter():
    # "Chinese hackers" names the attacker, not where the attack happened.
    assert ask_news.question_parts("What did Chinese hackers do?")["countries"] == set()


# ---- the word search

def test_search_finds_a_story_by_name(db):
    assert found("What happened to Ryanair?") == ["ryanair"]


def test_search_knows_word_endings(db):
    # The question says "hospital", the headline says "hospital" and the summary "hospitals'".
    assert found("Was a hospital hit?") == ["hospital"]


def test_search_finds_criminal_claims_by_their_details(db):
    assert found("Was a computer repair workshop attacked?") == ["claim"]


def test_country_and_time_words_filter_the_stories(db):
    assert found("What happened in Australia?") == ["hospital", "old"]
    assert found("What happened in Australia this week?") == ["hospital"]


def test_nothing_is_found_for_words_no_story_uses(db):
    assert found("Was Qantas hacked?") == []
    assert found("Who won the football world cup?") == []
    # Only everyday words left: nothing to search for.
    assert found("What happened?") == []


def test_a_story_needs_at_least_half_the_words(db):
    # "ryanair" matches, but "pay" and "ransom" don't: 1 of 3 isn't enough.
    assert found("Did Ryanair pay a ransom?") == []


def test_the_same_story_from_several_sites_is_listed_once(db):
    copy = {**STORIES[0], "id": "ryanair-2", "title": "Ryanair data breach at payment provider hits 500,000 passengers"}
    database.save_incidents([copy])
    assert len(found("What happened to Ryanair?")) == 1


def test_odd_characters_cant_break_the_search(db):
    # FTS5 has its own commands (AND, NEAR, *, quotes). Typed text must never be read as one.
    for question in ['ryanair" OR "', "NEAR(ryanair hospital)", "ryan*", "-- ; DROP TABLE incidents", "'\"'"]:
        found(question)  # no error
    assert found('ryanair" OR "') == ["ryanair"]


def test_the_index_follows_new_changed_and_deleted_stories(db):
    database.save_incidents([{**STORIES[0], "id": "qantas", "title": "Qantas confirms customer data stolen",
                              "site_summary": ""}])
    assert found("Was Qantas hacked?") == ["qantas"]
    # A summary added later (the same story from another feed) becomes searchable.
    database.save_incidents([{**STORIES[2], "site_summary": "Rates notices were delayed."}])
    assert found("Were rates notices delayed?") == ["old"]
    database.delete_incidents(["qantas"])
    assert found("Was Qantas hacked?") == []


def test_stories_saved_before_the_index_existed_are_searchable(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "old.db")
    database.init_db()
    database.save_incidents(STORIES)
    with database.connect() as conn:  # an older database: no search index yet
        conn.execute("DROP TABLE story_search")
        for name in ("story_search_add", "story_search_remove", "story_search_change"):
            conn.execute(f"DROP TRIGGER {name}")
    database.init_db()
    assert found("What happened to Ryanair?") == ["ryanair"]


# ---- the answer

def test_answer_is_shown_with_its_sources_renumbered(db, monkeypatch):
    calls = fake_model(monkeypatch, "About 500,000 Ryanair passengers had personal information exposed [1].")
    result = ask_news.ask("What happened to Ryanair?")
    assert result["status"] == "answered"
    assert result["answer"] == "About 500,000 Ryanair passengers had personal information exposed [1]."
    assert [s["id"] for s in result["sources"]] == ["ryanair"]
    # The model was given the numbered story and the rules.
    prompt = calls[0]["messages"][1]["content"]
    assert "[1]" in prompt and "Ryanair" in prompt and "QUESTION: What happened to Ryanair?" in prompt


def test_sources_are_listed_in_the_order_the_answer_uses_them():
    answer = "Hospitals were hit [3] and data was taken [1, 3]."
    assert ask_news.renumber(answer, [3, 1]) == "Hospitals were hit [1] and data was taken [2, 1]."


def test_not_covered_is_said_plainly(db, monkeypatch):
    fake_model(monkeypatch, "NOT COVERED")
    result = ask_news.ask("What happened to Ryanair passengers?")
    assert result["status"] == "not_covered" and result["answer"] is None
    assert result["message"].startswith("The stored news doesn't cover that")
    assert [s["id"] for s in result["other_matches"]] == ["ryanair"]  # the closest stories are still shown


def test_answers_may_start_with_yes_or_about(db, monkeypatch):
    # Found on a real run: "Yes, ..." and "About 500,000 ..." were read as made-up names.
    for reply in ["Yes, about 500,000 Ryanair passengers had personal information exposed [1].",
                  "About 500,000 Ryanair passengers had personal information exposed [1]."]:
        fake_model(monkeypatch, reply)
        assert ask_news.ask("Were Ryanair passengers affected?")["status"] == "answered", reply


def test_the_summary_check_itself_is_unchanged():
    # Only "ask the news" allows these first words. Summaries are checked exactly as before.
    source = "Headline: Ryanair passengers affected"
    assert summaries.made_up_details("Yes, Ryanair passengers were affected.", source) == ["name: Yes"]


def test_a_blocked_answer_is_kept_for_the_check_script(db, monkeypatch):
    fake_model(monkeypatch, "Ryanair paid a ransom of 2 million dollars [1].")
    result = ask_news.ask("What happened to Ryanair?")
    assert result["answer"] is None and result["raw_answer"].startswith("Ryanair paid a ransom")


def test_a_claim_must_be_called_a_claim(db, monkeypatch):
    # Found on a real run: "Yes, a hotel was attacked [1]" when [1] was only a criminal group's post.
    fake_model(monkeypatch, "Yes, a computer repair workshop in Freudenstadt was attacked [1].")
    result = ask_news.ask("Was a computer repair workshop attacked?")
    assert result["status"] == "not_checked" and result["answer"] is None
    assert any(p.startswith("claim stated as fact: story [1]") for p in result["problems"])


def test_a_claim_that_says_so_is_shown(db, monkeypatch):
    for reply in ["A criminal group claims it attacked a computer repair workshop in Freudenstadt [1].",
                  "A computer repair workshop in Freudenstadt was attacked, but this has not been confirmed [1]."]:
        fake_model(monkeypatch, reply)
        assert ask_news.ask("Was a computer repair workshop attacked?")["status"] == "answered", reply


def test_a_news_report_needs_no_claim_words(db, monkeypatch):
    fake_model(monkeypatch, "Yes, about 500,000 Ryanair passengers had personal information exposed [1].")
    assert ask_news.ask("Were Ryanair passengers affected?")["status"] == "answered"


def test_the_stories_dont_say_counts_as_not_covered():
    assert ask_news.check_answer("The stories don't mention a ransom.", "src", 1)[0] == "not_covered"


def test_an_answer_with_a_made_up_detail_is_not_shown(db, monkeypatch):
    fake_model(monkeypatch, "Ryanair paid a ransom of 2 million dollars [1].")
    result = ask_news.ask("What happened to Ryanair?")
    assert result["status"] == "not_checked" and result["answer"] is None
    assert "number: 2" in result["problems"]
    assert [s["id"] for s in result["other_matches"]] == ["ryanair"]


def test_an_answer_must_say_where_each_fact_came_from(db, monkeypatch):
    fake_model(monkeypatch, "About 500,000 Ryanair passengers had personal information exposed.")
    assert ask_news.ask("What happened to Ryanair?")["status"] == "not_checked"


def test_an_answer_cant_point_to_a_story_that_isnt_there(db, monkeypatch):
    fake_model(monkeypatch, "About 500,000 Ryanair passengers had personal information exposed [4].")
    result = ask_news.ask("What happened to Ryanair?")
    assert result["status"] == "not_checked" and "source [4] doesn't exist" in result["problems"]


def test_with_the_model_off_the_stories_are_still_shown(db, monkeypatch):
    def refuse(*args, **kwargs):
        raise httpx.ConnectError("connection refused")
    monkeypatch.setattr(summaries, "ENABLED", True)
    monkeypatch.setattr(summaries.httpx, "post", refuse)
    result = ask_news.ask("What happened to Ryanair?")
    assert result["status"] == "ai_off" and result["answer"] is None
    assert [s["id"] for s in result["other_matches"]] == ["ryanair"]


def test_the_model_is_not_asked_when_no_story_matches(db, monkeypatch):
    calls = fake_model(monkeypatch, "Qantas was hacked [1].")
    result = ask_news.ask("Was Qantas hacked?")
    assert result["status"] == "no_matches" and calls == []


# ---- the web address

def test_ask_route_returns_answer_and_story_cards(db, monkeypatch):
    fake_model(monkeypatch, "About 500,000 Ryanair passengers had personal information exposed [1].")
    # No "with": the app's start-up (which would start collecting real news) isn't run in tests.
    response = TestClient(main.app).post("/api/ask", json={"question": "What happened to Ryanair?"})
    body = response.json()
    assert response.status_code == 200 and body["status"] == "answered"
    assert "raw_answer" not in body  # a blocked answer never reaches the app
    assert body["sources"][0]["headline"].startswith("Ryanair data breach")
    assert body["sources"][0]["rating"] >= 1  # full story cards, the same as the rest of the app


def test_ask_route_refuses_empty_and_very_long_questions(db):
    client = TestClient(main.app)
    assert client.post("/api/ask", json={"question": ""}).status_code == 422
    assert client.post("/api/ask", json={"question": "x" * 500}).status_code == 422
