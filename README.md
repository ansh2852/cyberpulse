# CyberPulse

[![Tests](https://github.com/ansh2852/cyberpulse/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/ansh2852/cyberpulse/actions/workflows/tests.yml)

**Cyber attack news from every country, on a globe you can spin, in plain words.**

![CyberPulse: a globe coloured by how serious each country's attack news is this week, with the top stories beside it](docs/globe.png)

Spin the globe, or search for a country by name, and see:

- a **score from 0 to 100** for how much more serious attack news the country has this week than its own normal week
- this week's attacks, each with a **rating from 1 to 5** for how bad it is
- for every attack: **what happened, does it affect me, and what to do**, with no tech jargon

It starts with cyber security, and the code is laid out so other kinds of news can be added later
(every story already has a `category` field and a count of how many sites reported it).

---

## How to run it on your computer

You need **Python 3.11+**, **Node.js 18+** and **Git**.

### The quick way on Windows

```powershell
git clone https://github.com/ansh2852/cyberpulse.git C:\cyberpulse
C:\cyberpulse\start.bat
```

After that, double-click `start.bat` whenever you want to use the app. It fetches the
latest code, rebuilds, and starts the server at http://localhost:8000.

### With Docker (one command)

If you have [Docker](https://www.docker.com/products/docker-desktop/) installed:

```bash
docker compose up --build
```

Then open http://localhost:8000. The collected news is kept in a Docker volume, so it survives
a restart. If Ollama is running on your computer, the container uses it for AI summaries.
To skip them, start it with `AI_SUMMARIES=off docker compose up --build` (on Windows
PowerShell: `$env:AI_SUMMARIES="off"; docker compose up --build`).

A plan for putting it online on AWS is in [docs/deploy-aws.md](docs/deploy-aws.md). It
hasn't been deployed yet.

### How a change gets from GitHub to your computer

1. A change is made to the code and saved as a **commit** (a snapshot with a short note).
2. The commit is **pushed** to the GitHub repository, which keeps every version.
3. On your computer, `git pull` downloads only what changed since your last pull.
4. The web app is **built** again (`npm run build`), because the browser runs the built
   files in `frontend/dist`, not the TypeScript source.
5. The server is **restarted**, so the new Python code is loaded.

`start.bat` does steps 3 to 5 for you. Your collected news (`backend/cyberpulse.db`) is
never touched by an update, because it isn't part of the repository.

### Step by step, on any computer

#### 1. Start the Python server

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

It starts collecting live data straight away. The very first run fetches the last 7 days of
news, which takes about a minute. The server's own docs are at http://localhost:8000/docs.

**No internet, or demoing somewhere with bad wifi?** Start it with sample data instead:

```bash
DEMO_DATA=true uvicorn app.main:app --reload          # Windows PowerShell: $env:DEMO_DATA="true"; uvicorn app.main:app --reload
```

The sample uses made-up organisations, and the page shows a "Sample data" label the whole time.

#### 2. Start the web app (in a second terminal)

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

#### Or run it as one server

```bash
cd frontend && npm run build          # makes frontend/dist
cd ../backend && uvicorn app.main:app  # now http://localhost:8000 serves the whole app
```

### Run the tests

```bash
cd backend
pytest
```

---

## How it works

```
  News site feeds    ─┐
  GDELT (world news) ─┼─►  sources.py  ─►  SQLite database  ─►  scoring.py + rating.py  ─►  FastAPI  ─►  React web app
  ransomware.live    ─┘    (every 5 min)    (one file)          plain_english.py            (main.py)    (globe, search, cards)
```

1. **Collect** (`backend/app/sources.py`). The server asks free sources for new data. None needs an account or a key.
   - **News site feeds**, every 5 minutes. A feed (RSS or Atom) is a small file where a site lists its latest stories,
     the same thing podcast and news apps read. We read 11 cyber security sites (BleepingComputer, The Record,
     Krebs on Security and others) and Google News searches in 11 countries, about 20 small downloads at once.
     This is usually where a new attack shows up first.
   - **GDELT**, every 15 minutes. It scans news sites worldwide. We ask for English headlines about cyber attacks.
   - **ransomware.live**, every 15 minutes. It lists organisations that criminal groups claim to have hit, with the
     victim's country.
2. **Clean** (also `sources.py`).
   - Keep only real cyber stories: the headline must contain a cyber word (ransomware, breach, hack, phishing...),
     so "late attack wins the match" is dropped. A headline that only says something *wasn't* an attack
     ("outage ... no evidence of cyberattack") is dropped too.
   - Group copies of the same headline from different sites into one story, and count the sites.
   - Work out the country (`countries.py`): the countries the headline names, including "Australian", "UK",
     "USA" and so on, then the story summary. A country named as the attacker ("China-linked hackers",
     "Russian state hackers", "Russia was behind", "UK blames China") doesn't count. If no country is named, we use the newspaper's own country only for
     a local organisation (a council, hospital, school or police force): an Indian paper writing about Woolworths
     doesn't make it an Indian story. Stories with no country are skipped.
     A story reported by 5 sites is more trustworthy than one reported by 1, and the card shows that.
3. **Store** (`database.py`). One SQLite file. A story's id is made from its headline and country, so
   saving the same story twice does nothing.
4. **Score each country** (`scoring.py`). See below.
5. **Rate each attack** (`rating.py`) and **write it in plain words** (`plain_english.py`). See below.
6. **Serve** (`main.py`). Four routes: `/api/countries`, `/api/countries/{code}`, `/api/world`, `/api/status`.
7. **Show** (`frontend/src`). The globe colours each country by its score, pulsing rings mark attacks in the
   last 24 hours, and the page refreshes every minute.

### The country score (0 to 100)

> "Each country's score shows how much more serious attack news it has this week than its own normal,
> scaled from 0 to 100."

1. Turn each story's 1 to 5 rating into points. Each level up counts three times as much:
   Minor 1, Low 3, Moderate 9, Serious 27, Severe 81. One severe attack outweighs dozens of minor stories.
2. Add up the country's points for this week, news stories and criminal claims together.
3. Work out its normal week: the average points of the previous 4 weeks.
4. `surge = (this week + 1) / (normal week + 1)`. The +1 stops 0 → 1 point looking like a huge jump.
5. `score = 100 × clamp((surge − 1) / 2, 0, 1)`: normal or less → 0, twice normal → 50, three times or more → 100.
6. Bands: Low 0–24, Elevated 25–49, High 50–74, Severe 75–100. An arrow compares with last week.
7. Fewer than 9 points this week (less than one Moderate attack) → **"Not enough data"** in grey,
   because a quiet week isn't proof of safety.

Why points and not a count of stories: an earlier version counted stories, so a country with many small claims
could look worse than one with a single attack on a supermarket chain. Weighting by the rating fixes that, and
three times per level is steep enough that one Severe attack (81) beats forty Minor ones.

Comparing each country with **itself** is what makes it fair: the US always has more news than New Zealand,
but a week where New Zealand has three times its usual attack news is a big deal for New Zealand.

Until the app has 2 weeks of history it can't know "normal", so for that first stretch it ranks countries
against each other by points, and the country card says it's still learning. In that stretch the score is a
position, not an amount: the country with the most points gets 100, so about a quarter of countries show Severe
whatever kind of week it is. History starts on the day the app first
collected news, not at the oldest story it has: a feed can contain a months-old article, and counting from that
made every country look like it had a quiet "normal" week and a huge jump this week.

### The attack rating (1 to 5)

Every attack starts at 1 and gains points from five questions. Capped at 5.

| Question | Points |
|---|---|
| A health, power, water or transport service stopped working (hospital systems down, ambulances diverted, power cut) | +2 |
| Any other essential service was hit (government, bank, telecoms, school, or one of the above with no outage) | +1 |
| Over 1 million people affected ("millions" counts too) | +2 |
| 10,000 to 1 million people ("thousands" counts too) | +1 |
| Health records, ID documents, bank details or passwords taken | +2 |
| Home addresses, birth dates or identity details taken | +1 |
| Hurting people right now (services down, systems shut, people locked out) | +1 |
| Reported by 5 or more news sites | +1 |

Three kinds of story are handled differently:

- **Criminal groups' claims** aren't confirmed, so they stop at 3. Instead of the number of people we use what
  ransomware.live tells us: the victim's industry (healthcare, government...) and how much data the criminals say
  they took (over 100 GB: +1, over 1 TB: +2).
- **Security holes** get +2 if attackers are already using them, +1 if called critical.
- **Stories that aren't an attack on anyone** (police arrests, reports, advice) stay at 1.

Data words must be about data: "Regional Australia Bank was hacked" is a bank being hit, not stolen bank details.

Anything not in the text counts as 0, and the card says "the rating may change as we learn more".
Labels: 1 Minor, 2 Low, 3 Moderate, 4 Serious, 5 Severe.

Examples:
- 14 million records with addresses and birth dates, online shopping down → 1 + 2 + 1 + 1 = **5 Severe**.
- "Cyberattack on investment giant Principal bars millions from accessing retirement accounts"
  → 1 + 1 (pension service) + 2 (millions) + 1 (locked out) = **5 Severe**.
- "Police seize Chaos ransomware sites" → **1 Minor** (not an attack on anyone).

**How we checked it.** We rated 28 real stories and claims from 13 and 14 December 2026 by hand, then compared.
The first version was off by 1.4 points on average (it rated a pension service locking out millions as 1, and a
police raid as 2). This version is off by 0.5, and never by more than 2. The check lives in `backend/tests/`.

### AI summaries (optional, free, runs on your own computer)

Each story can get a two-sentence summary in plain English, shown on the story screen as **"AI summary"**.
It is written by **Qwen3 4B**, a small open AI model, running on your own computer through **Ollama**.
There is no account, no API key and no cost, and no story text leaves your computer.

**Turning it on (once):**

1. Install Ollama from ollama.com. It starts by itself in the background.
2. In a terminal: `ollama pull qwen3:4b-instruct` (about 2.5 GB). Use the `instruct` version: plain `qwen3:4b` is now a "thinking" model that writes out its reasoning before every answer and can't be switched off.
3. Start CyberPulse as usual. After each news refresh it summarises up to 30 new stories.

If Ollama isn't running, nothing breaks: the story screen shows the usual "What happened" text instead.
To switch summaries off completely, set `AI_SUMMARIES=off`. To try another model, set `SUMMARY_MODEL`.

**How it works** (`backend/app/summaries.py`):

1. **What the model reads.** Only the text we have: the headline and the news site's own short summary from
   its feed, or for a criminal group's claim, the victim, group, industry, data size and what the group posted.
   Google News and GDELT give only a headline, so those summaries can only use the headline.
   Feeds often cut their summary mid-sentence ("...by 20"), so the text is trimmed back to the last full
   sentence first. Otherwise the model tends to finish the half number itself.
2. **The instructions.** Two sentences, plain English, no technical words, a claim must be called unconfirmed,
   and never add a number, name, place or date that isn't in the text. The model runs at a low temperature
   (less random) with its "thinking out loud" mode turned off.
3. **The check.** Every number, country, month and capitalised name in the summary must also appear in the
   source text. A summary that fails, uses jargon, or stops mid-sentence is never shown; the template text is
   shown instead.
4. **The cache.** Every result, shown or thrown away, is saved in SQLite with a fingerprint of the text it was
   made from. A story is only summarised again if its text changes.
5. **Never slowing the app.** Summaries are made in the background after each refresh. Opening a story only
   reads a saved summary.

**Checking quality:** `python scripts/eval_summaries.py` takes 30 real stories, makes a fresh summary of each,
flags made-up details automatically and saves `summary_check.csv` with columns for a person to mark each summary
as accurate (y/n) and clear (1 to 5).

**Results** (30 different real stories, 20 news and 10 criminal claims, `qwen3:4b-instruct` on an RTX 3050
laptop GPU, December 2026, each summary checked by hand against its source):

| What was measured | Result |
|---|---|
| Accurate (everything in it is backed by the source) | 26 of 30 (87%) |
| Clear to an ordinary reader | 4.0 out of 5 on average |
| Passed the automatic made-up detail check | 29 of 30 (97%) |
| Would be shown in the app (no made-up details, no jargon, not cut off) | 25 of 30 |
| Accurate among the ones the app would show | 21 of 25 (84%) |
| Time per summary | about 5.6 seconds |

The automatic check caught none of the 4 inaccurate summaries. Each one got a relationship wrong using
words that were all in the source: it called the spyware maker part of the lab that reported it, said a
group "attacked the website" when the claim only listed a web address (twice), and added a goal the source
never gave. Its one flag was a false alarm ("1 million" against "1,000,000"). So the check stops invented
numbers, names and places, but it can't replace a person reading the summary, which is why the story screen
labels it "AI summary" and says it can make mistakes.

### Ask the news (optional, uses the same local model)

The **Ask** button opens a box where you can type a question, like "Were any hospitals attacked this week?".
You get a short answer written only from the stories CyberPulse has saved, with those stories listed
underneath as numbered sources. If the saved stories don't answer it, it says "The stored news doesn't
cover that". If Ollama isn't running, you still get the stories that match your words, just no written answer.

**How it works** (`backend/app/ask_news.py`):

1. **Reading the question.** A country ("in Australia") and a time ("this week") become filters. Everyday
   words like "what" or "attacked" are dropped, because nearly every story uses them.
2. **Finding stories.** SQLite's built-in word search (FTS5) keeps an index of every word in every story,
   updated automatically when a story is saved, changed or deleted. It knows word endings ("hospitals"
   finds "hospital") and ranks headline matches highest. A story is kept only if it has at least half of
   the question's words, and repeats of the same story from different sites are shown once.
3. **Writing the answer.** The question and up to 6 stories, numbered [1] to [6], go to the local model with
   strict rules: use only these stories, put the story number after each fact, and reply NOT COVERED if
   they don't answer the question.
4. **The check.** The same made-up detail check as the summaries, plus: every [number] must point to a real
   story, and there must be at least one. If the answer uses a criminal group's claim, it must say it's a
   claim or not confirmed. An answer that fails isn't shown; the matching stories are.

**Checking quality:** `python scripts/eval_ask.py` runs 30 fixed questions against 30 real saved stories
(`scripts/ask_eval/`). Without Ollama it checks the search; with `--answers` it also asks the model and saves
`ask_check.csv` for a person to mark each written answer as correct or not.

**Results** (30 questions against 30 real stories, `qwen3:4b-instruct` on an RTX 3050 laptop GPU,
15 December 2026, each answer checked by hand):

| What was measured | Result |
|---|---|
| Search found a right story (23 questions the stories can answer) | 21 of 23 |
| Search found nothing (7 questions the stories can't answer) | 7 of 7 |
| Written answers shown in the app | 15 |
| Correct among the ones shown | 13 of 15 (87%) |
| Blocked by the check | 4: 2 stated a claim as fact, 2 correct ones used "ransomware" |
| Time per question | about 3.4 seconds |

The 2 wrong answers got a relationship wrong using words that were all in the story, the same weak spot as
the summaries. The 7 questions the stories can't answer never reached the model, so its "NOT COVERED" rule
isn't tested yet.

### No jargon for users

Users see "Data held for ransom", not "ransomware"; "Fake emails or texts", not "phishing";
"Website flooded offline", not "DDoS". Every story answers: **What happened? Who's affected? What can I do?**
Claims by criminal groups are always labelled **"Unconfirmed"**.

### How the screens are laid out

The app works like a news app with a globe behind it. The panel shows **one thing at a time**:

1. **World**: "Top stories" from the last 2 days (at most 2 per country, so one busy country can't fill it),
   and a "Countries" tab ranked by score.
2. **A country**: opens on its **news**, sortable by **Top** (worst first), **Latest** or **Most reported**.
   A second tab, "Score", explains the number and how it was worked out.
3. **A story**: how bad it is and why, what happened, who's affected, what you can do, and the source.

Each screen has its own address (`#/JP`, `#/JP/story/<id>`), so the phone's back button and shared links work.
On phones the panel is a sheet at the bottom that slides up when you open something.

### UI/UX rules we followed (Nielsen's heuristics and basic design principles)

- **Show only what's needed now** (progressive disclosure): headlines first, details one tap away.
- **Show what the system is doing**: "Updated 4 min ago", loading placeholders, a clear message if the server is unreachable.
- **Speak the user's language**: no jargon; "Unconfirmed" instead of "ransomware leak site claim".
- **User in control**: a Back button on every screen, Escape steps back, the phone's back button works.
- **Consistency**: one set of colours, sizes and pills used everywhere; colours always come with a word,
  so colour-blind users can read them.
- **Recognition over recall**: flags next to names, the search box suggests as you type.
- **Shortcuts for regular users**: press `/` to search, arrow keys and Enter in the results.
- **Works without 3D**: a list view for devices that can't draw the globe, and for screen readers.

---

## Files

```
backend/
  app/
    main.py           the web server, the 5-minute refresh, the five routes
    sources.py        fetching and cleaning news feeds, GDELT news and ransomware.live claims
    countries.py      the country list, and finding countries named in a headline
    database.py       SQLite tables and queries
    scoring.py        the 0 to 100 country score
    rating.py         the 1 to 5 attack rating
    plain_english.py  attack types in plain words, and the "what to do" steps
    summaries.py      optional AI summaries: the prompt, the made-up detail check, the cache
    ask_news.py       "ask the news": word search over the saved stories, the answer and its check
    demo_data.py      made-up sample data for offline demos
    data/countries.json
  tests/test_rules.py tests for the rating, country matching, cleaning and scoring
  tests/test_ai_summaries.py  tests for the made-up detail check and the fallback
  tests/test_ask_news.py      tests for the word search, the answer check and "doesn't cover that"
frontend/
  src/
    App.tsx           the page layout, the page addresses and the 1-minute refresh
    api.ts            calls to the Python server
    components/
      TopBar.tsx         name, search, "updated X min ago", globe/list switch
      Globe.tsx          the 3D globe (react-globe.gl)
      CountrySearch.tsx  search with flags (Fuse.js)
      WorldView.tsx      top stories and the country ranking
      CountryView.tsx    one country: its news (with sorting) and its score
      StoryRow.tsx       one line in a list of stories
      StoryView.tsx      one full story: what happened, who's affected, what to do
      Severity.tsx       the 1 to 5 meter, the score pill, loading placeholders
      CountryTable.tsx   list view instead of the globe
      AboutDialog.tsx    "How it works"
      AskDialog.tsx      "Ask the news": the question box, the answer and its sources
      Legend.tsx, icons.tsx
  public/world.geojson  country shapes (Natural Earth, public domain)
scripts/build_countries.py   makes countries.json and world.geojson from the Natural Earth map
scripts/eval_summaries.py    checks the AI summaries on 30 real stories and saves a CSV to mark by hand
scripts/eval_ask.py          checks "ask the news" on 30 fixed questions (scripts/ask_eval/)
Dockerfile                   builds the web app, then packs it with the Python server into one image
docker-compose.yml           runs that image with one command, with a volume for the database
.github/workflows/tests.yml  runs the tests on GitHub on every push and pull request
docs/deploy-aws.md           a plan for running it on one small AWS server (not deployed yet)
```

---

## Design decisions

- **Each country is compared with itself.** Big countries always have more news. Comparing a country with its own
  normal week shows when something unusual is happening there.
- **No double counting.** Each story's id is built from its headline and country, and the database ignores repeats.
  Copies of the same headline on different sites are grouped, and the number of sites is kept as a trust signal.
- **Sources fail independently.** Each source runs on its own. A failure is caught, logged and shown on screen as
  "having trouble, will retry", and the others carry on. GDELT calls are spaced 6 seconds apart, as GDELT asks.
- **The rating is rule-based.** Anyone can check a rating by hand, it costs nothing to run, and it never invents
  facts. The AI summaries sit on top of it: they only change the wording of "What happened", never the rating.
- **SQLite for now.** One file and nothing to install. Moving to PostgreSQL only means changing `database.py`.
- **Scaling up later.** For much more traffic: move collection into its own worker with a queue, switch to
  PostgreSQL, cache API answers, and push updates to the browser with Server-Sent Events.

## Known limits

- The score measures reported activity, not how safe people are. Countries with strict breach-reporting laws can
  look worse because more attacks become public. Every country card says this.
- Matching countries by name in headlines misses some stories and occasionally picks the wrong country.
- English headlines only for now. GDELT covers 65 languages, so that's a clear next step.
- The news feeds were added in December 2026, so for the first few weeks a country's "normal week" has fewer
  stories in it than the current week. Scores can read a little high until four weeks of feed history build up.
- The "what to do" steps come from templates, so they are general rather than specific to each company.
- "Ask the news" finds the words you type, not their meaning. "Were any medical records stolen?" misses a story
  that says "health data", because no word matches.

## Ideas for next versions

1. Alerts: follow a country or company and get an email or browser notification for a big attack.
2. More official sources per country (government cyber agencies' alert feeds).
3. More news categories beyond cyber security, using the `category` field.
4. A "how many sources confirm this" badge that counts across different publishers over time.

## Data sources and credit

- News: [GDELT Project](https://www.gdeltproject.org/), free, no key.
- News feeds: the RSS feeds of the cyber security sites listed in `sources.py`, and Google News search feeds.
  Each story links to the original publisher. Google News feeds are for personal, non-commercial use, so they
  would need replacing (or a licence) before any commercial launch.
- Ransomware claims: [ransomware.live](https://www.ransomware.live/), free, no key. Check their terms before any commercial use.
- Map: [Natural Earth](https://www.naturalearthdata.com/), public domain.
- Flags: [flag-icons](https://github.com/lipis/flag-icons), MIT licence.
- Globe: [react-globe.gl](https://github.com/vasturiano/react-globe.gl), MIT licence.
