"""
Checks how often the AI summaries make things up, on 30 real stories.

    1. Run the app for a while first, so the database has real stories.
    2. Start Ollama and download the model once:   ollama pull qwen3:4b-instruct
    3. From the project folder:                    python scripts/eval_summaries.py

What it does:
  - picks 30 different real stories from backend/cyberpulse.db (one copy of each, even when
    several sites reported it), the ones with the most text, mixing news stories and criminal claims
  - asks the model for a fresh summary of each (no cache, and none are thrown away, so this
    measures the model itself, not the app's safety net)
  - flags any number, name, country or month in a summary that isn't in the source text,
    and any jargon
  - saves summary_check.csv with two empty columns for a person to fill in:
        accurate_yn   y or n: is everything in the summary true to the source?
        clear_1to5    1 to 5: would an ordinary reader understand it?
  - prints the share of summaries with no made-up details

The automatic flags are only a first pass. The human marks are the real result.
"""
import argparse
import csv
import re
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app import summaries  # noqa: E402

COLUMNS = ["id", "kind", "source_text", "summary", "flagged_details", "jargon",
           "seconds", "accurate_yn", "clear_1to5"]


def _words(story: dict) -> set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", (story.get("title") or "").lower()))


def drop_repeats(stories: list[dict], overlap: float = 0.6) -> list[dict]:
    """Keep one copy of each story. Several sites often report the same attack with nearly the
    same headline, and checking it five times would make the result look surer than it is."""
    kept, seen = [], []
    for story in stories:
        words = _words(story)
        if words and any(len(words & other) / len(words | other) >= overlap for other in seen):
            continue
        kept.append(story)
        seen.append(words)
    return kept


def pick_stories(db_path: Path, how_many: int) -> list[dict]:
    """Real stories with the most text to summarise: about two thirds news, one third claims."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = [dict(r) for r in conn.execute("SELECT * FROM incidents WHERE COALESCE(is_sample, 0) = 0")]
    conn.close()
    news = [r for r in rows if r["kind"] == "news"]
    claims = [r for r in rows if r["kind"] == "ransomware"]
    news.sort(key=lambda r: len(summaries.source_text(r)), reverse=True)
    claims.sort(key=lambda r: len(summaries.source_text(r)), reverse=True)
    news, claims = drop_repeats(news), drop_repeats(claims)
    want_claims = min(len(claims), how_many // 3)
    picked = news[:how_many - want_claims] + claims[:want_claims]
    if len(picked) < how_many:  # not enough news: top up with more claims
        picked += claims[want_claims:want_claims + how_many - len(picked)]
    return picked


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", type=Path, default=ROOT / "backend" / "cyberpulse.db")
    parser.add_argument("--n", type=int, default=30, help="how many stories (default 30)")
    parser.add_argument("--out", type=Path, default=ROOT / "summary_check.csv")
    args = parser.parse_args()

    if not args.db.exists():
        sys.exit(f"No database at {args.db}. Run the app first so it collects some stories.")
    stories = pick_stories(args.db, args.n)
    if len(stories) < args.n:
        print(f"Only {len(stories)} real stories in the database, so checking those. "
              f"Let the app run longer for a full {args.n}.")
    if not stories:
        sys.exit("No real stories yet.")

    rows, clean = [], 0
    for number, story in enumerate(stories, 1):
        text = summaries.source_text(story)
        started = time.time()
        try:
            summary = summaries.ask_model(text, timeout=120)
        except summaries.ModelUnavailable as error:
            sys.exit(f"Stopped: {error}. Start Ollama (and run: ollama pull {summaries.MODEL}), then try again.")
        made_up = summaries.made_up_details(summary, text)
        jargon = summaries.uses_jargon(summary)
        clean += not made_up
        rows.append({"id": story["id"], "kind": story["kind"], "source_text": text, "summary": summary,
                     "flagged_details": "; ".join(made_up), "jargon": "; ".join(jargon),
                     "seconds": round(time.time() - started, 1), "accurate_yn": "", "clear_1to5": ""})
        print(f"{number:2}/{len(stories)}  {'flagged' if made_up else 'ok     '}  {summary[:90]}")

    with open(args.out, "w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig so Excel opens it cleanly
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    share = 100 * clean / len(rows)
    print(f"\nModel: {summaries.MODEL}")
    print(f"{clean} of {len(rows)} summaries ({share:.0f}%) had no made-up numbers, names, countries or months.")
    print(f"Saved {args.out.name}. Fill in accurate_yn (y/n) and clear_1to5 (1 to 5) for each row.")


if __name__ == "__main__":
    main()
