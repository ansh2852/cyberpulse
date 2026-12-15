"""
Checks "ask the news" on a fixed set of 30 questions about 30 real stories.

    Search only (no AI model needed):   python scripts/eval_ask.py
    Search and written answers:         python scripts/eval_ask.py --answers
                                        (start Ollama first: ollama pull qwen3:4b-instruct)

The stories are in scripts/ask_eval/stories.json: 30 real headlines and criminal claims from
13 and 14 December 2026, with their dates moved to "N days ago" so questions like "this week"
still work on any day. The questions are in scripts/ask_eval/questions.json. Each one says
whether the stories hold the answer, and which stories a careful person would use.
23 questions can be answered from the stories. 6 of those use different words from the stories
("medical records" for a story that says "health data"), which word search finds hard.
7 questions can't be answered: 5 ask about things that aren't there
at all, and 2 ask about a real story for a detail it doesn't give (did Ryanair pay a ransom?).

It measures:
  - search:  for the 23 answerable questions, did the search find at least one right story?
             for the 7 others, did it find nothing? (finding the Ryanair story for "did Ryanair
             pay a ransom?" is fine: then the model has to say the stories don't cover it.)
  - answers (with --answers): how many answerable questions got a written answer that cites a
             right story, and how many of the 7 got "the stored news doesn't cover that".
             Whether each written answer is actually true can only be judged by a person, so
             the answers are saved to ask_check.csv with an empty answer_correct_yn column to mark.
It uses its own temporary database, never backend/cyberpulse.db.
"""
import argparse
import csv
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "scripts" / "ask_eval"
sys.path.insert(0, str(ROOT / "backend"))

from app import ask_news, database, summaries  # noqa: E402

COLUMNS = ["question", "answer_is_in_the_stories", "right_stories", "found", "search_ok",
           "status", "answer", "sources", "problems", "seconds", "answer_correct_yn"]


def load_stories(db_path: Path):
    database.DB_PATH = db_path
    database.init_db()
    now = datetime.now(timezone.utc)
    stories = json.loads((HERE / "stories.json").read_text(encoding="utf-8"))
    for s in stories:
        s["published_at"] = (now - timedelta(days=s.pop("days_ago"), hours=1)).isoformat()
        s["source"] = "ransomware.live" if s["kind"] == "ransomware" else "news site"
    database.save_incidents(stories)
    return {s["id"]: s["title"] for s in stories}


def run(with_answers: bool, out: Path):
    with tempfile.TemporaryDirectory() as folder:
        titles = load_stories(Path(folder) / "ask_eval.db")
        questions = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
        rows = []
        for q in questions:
            found = ask_news.find_stories(ask_news.question_parts(q["question"]))
            found_ids = [s["id"] for s in found]
            right = set(q["right_stories"])
            search_ok = bool(right & set(found_ids)) if q["answer_is_in_the_stories"] else not found
            row = {"question": q["question"], "answer_is_in_the_stories": q["answer_is_in_the_stories"],
                   "right_stories": " | ".join(titles[i] for i in q["right_stories"]),
                   "found": " | ".join(titles[i] for i in found_ids), "search_ok": search_ok}
            if with_answers:
                start = time.time()
                result = ask_news.ask(q["question"])
                cited = [s["id"] for s in result["sources"]]
                # The model's own words, also when the check blocked them, so they can be marked too.
                row.update(status=result["status"], answer=result["raw_answer"],
                           sources=" | ".join(titles[i] for i in cited),
                           problems="; ".join(result["problems"]), seconds=round(time.time() - start, 1),
                           cites_right_story=bool(right & set(cited)))
            rows.append(row)
            print(f"{'ok  ' if search_ok else 'MISS'} {q['question']}")
            if with_answers:
                print(f"       {row['status']}: {row['answer']}")
                if row["problems"]:
                    print(f"       blocked because: {row['problems']}")

    answerable = [r for r in rows if r["answer_is_in_the_stories"]]
    not_there = [r for r in rows if not r["answer_is_in_the_stories"]]
    print(f"\nSearch found a right story for {sum(r['search_ok'] for r in answerable)} of "
          f"{len(answerable)} answerable questions.")
    print(f"Search found nothing for {sum(r['search_ok'] for r in not_there)} of {len(not_there)} "
          f"questions the stories can't answer.")
    if with_answers and all(r["status"] in ("ai_off", "no_matches") for r in rows):
        print("\nNo written answers: the AI model didn't answer. Is Ollama running? (ollama pull qwen3:4b-instruct)")
    elif with_answers:
        good = sum(r["status"] == "answered" and r["cites_right_story"] for r in answerable)
        refused = sum(r["status"] in ("not_covered", "no_matches") for r in not_there)
        wrongly_answered = sum(r["status"] == "answered" for r in not_there)
        print(f"Written answer citing a right story: {good} of {len(answerable)} answerable questions.")
        print(f"Said the stored news doesn't cover it: {refused} of {len(not_there)} "
              f"({wrongly_answered} answered anyway: check those by hand).")
        print(f"Answers that failed the check and weren't shown: {sum(r['status'] == 'not_checked' for r in rows)}")
        print(f"Average time per question: {sum(r['seconds'] for r in rows) / len(rows):.1f} s")
        with out.open("w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig opens cleanly in Excel
            writer = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        print(f"\nSaved {out.name}. Mark answer_correct_yn (y or n) for every written answer, shown or"
              "\nblocked: is everything it says true to the stories it was given?")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--answers", action="store_true", help="also ask the local AI model for written answers")
    parser.add_argument("--out", default=str(ROOT / "ask_check.csv"))
    args = parser.parse_args()
    if not args.answers:
        summaries.ENABLED = False
    run(args.answers, Path(args.out))
