# CyberPulse

**Cyber attack news from every country, on a globe you can spin, in plain words.**

Spin the globe, or search for a country by name, and see:

- a **score from 0 to 100** for how much more attack activity the country has this week than its own normal
- this week's attacks, each with a **rating from 1 to 5** for how bad it is
- for every attack: **what happened, does it affect me, and what to do**, with no tech jargon

It starts with cyber security, and the code is laid out so other kinds of news can be added later
(every story already has a `category` field and a count of how many sites reported it).

---

## How to run it on your computer

You need **Python 3.11+** and **Node.js 18+**.

### 1. Start the Python server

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

The sample uses made-up organisations, every headline starts with "Sample:", and the page shows
"Showing sample data, not real news" at the bottom.

### 2. Start the web app (in a second terminal)

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

### Or run it as one server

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
  GDELT (world news)  ─┐
                       ├─►  sources.py  ─►  SQLite database  ─►  scoring.py + rating.py  ─►  FastAPI  ─►  React web app
  ransomware.live     ─┘    (every 15 min)   (one file)          plain_english.py            (main.py)    (globe, search, cards)
```

1. **Collect** (`backend/app/sources.py`). Every 15 minutes the server asks two free sources for new data.
   Neither needs an account or a key.
   - **GDELT** scans news sites worldwide every 15 minutes. We ask for English headlines about cyber attacks.
   - **ransomware.live** lists organisations that criminal groups claim to have hit, with the victim's country.
2. **Clean** (also `sources.py`).
   - Keep only real cyber stories: the headline must contain a cyber word (ransomware, breach, hack, phishing...),
     so "late attack wins the match" is dropped.
   - Group copies of the same headline from different sites into one story, and count the sites.
     A story reported by 5 sites is more trustworthy than one reported by 1, and the card shows that.
   - Tag each story with the countries it names (`countries.py`), including "Australian", "UK", "USA" and so on.
     If it names none, we use the country of the newspaper.
3. **Store** (`database.py`). One SQLite file. A story's id is made from its headline and country, so
   saving the same story twice does nothing.
4. **Score each country** (`scoring.py`). See below.
5. **Rate each attack** (`rating.py`) and **write it in plain words** (`plain_english.py`). See below.
6. **Serve** (`main.py`). Four routes: `/api/countries`, `/api/countries/{code}`, `/api/world`, `/api/status`.
7. **Show** (`frontend/src`). The globe colours each country by its score, pulsing rings mark attacks in the
   last 24 hours, and the page refreshes every minute.

### The country score (0 to 100)

> "Each country's score shows how much more cyber attack news and ransomware activity it has this week
> than its own normal, scaled from 0 to 100."

1. Count this week's attack news stories and ransomware claims for the country.
2. Work out its normal week: the average of the previous 4 weeks.
3. `surge = (this week + 1) / (normal week + 1)`. The +1 stops 0 → 1 story looking like a huge jump.
4. Normal or less → 0, twice normal → 0.5, three times normal or more → 1.
5. `score = 100 × (0.5 × news value + 0.5 × ransomware value)`.
6. Bands: Low 0–24, Elevated 25–49, High 50–74, Severe 75–100. An arrow compares with last week.
7. Fewer than 20 stories and no ransomware claims this week → **"Not enough data"** in grey,
   because a quiet week isn't proof of safety.

Comparing each country with **itself** is what makes it fair: the US always has more news than New Zealand,
but a week where New Zealand has three times its usual attack news is a big deal for New Zealand.

Until the app has 2 weeks of history it can't know "normal", so for that first stretch it ranks countries
against each other, and the country card says it's still learning.

### The attack rating (1 to 5)

Every attack starts at 1 and gains points. Capped at 5.

| Question | Points |
|---|---|
| Over 1 million people affected | +2 |
| 10,000 to 1 million | +1 |
| Health records, ID documents, bank details or passwords taken | +2 |
| Home addresses or birth dates taken | +1 |
| Still happening (services down, or a ransom demand) | +1 |

Anything not in the text counts as 0, and the card says "the rating may change as we learn more".
Labels: 1 Minor, 2 Low, 3 Moderate, 4 Serious, 5 Severe.
Example: 14 million records with addresses and birth dates, online shopping down → 1 + 2 + 1 + 1 = **5 Severe**.

### No jargon for users

Users see "Data held for ransom", not "ransomware"; "Fake emails or texts", not "phishing";
"Website flooded offline", not "DDoS". Technical details stay in an optional "Technical details" fold.
Every attack card answers: **What happened? Does it affect me? What to do?**
Claims by criminal groups are always labelled **"Unconfirmed claim"**.

### Good UI/UX basics we followed

- One main action per card ("See what to do").
- Calm colours, always paired with a word (Low, High...), so colour-blind users can read them.
- Text at least 16px, keyboard-friendly search (arrow keys, Enter, Escape).
- "Updated 4 min ago" for every source, and a clear message when a source is having trouble.
- A **list view** for phones without 3D graphics, and for screen-reader users.

---

## Files

```
backend/
  app/
    main.py           the web server, the 15-minute refresh, the four routes
    sources.py        fetching and cleaning GDELT news and ransomware.live claims
    countries.py      the country list, and finding countries named in a headline
    database.py       SQLite tables and queries
    scoring.py        the 0 to 100 country score
    rating.py         the 1 to 5 attack rating
    plain_english.py  attack types in plain words, and the "what to do" steps
    demo_data.py      made-up sample data for offline demos
    data/countries.json
  tests/test_rules.py tests for the rating, country matching, cleaning and scoring
frontend/
  src/
    App.tsx           the page layout and the 1-minute refresh
    api.ts            calls to the Python server
    components/
      Globe.tsx       the 3D globe (react-globe.gl)
      CountrySearch.tsx  search with flags (Fuse.js)
      CountryPanel.tsx   one country's score, why, and attacks
      WorldPanel.tsx     the overview before you pick a country
      AttackCard.tsx     one attack: rating, what happened, what to do
      FreshnessStrip.tsx "updated X min ago" for each source
      RankedList.tsx     list view instead of the globe
  public/world.geojson  country shapes (Natural Earth, public domain)
scripts/build_countries.py   makes countries.json and world.geojson from the Natural Earth map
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
  facts. Generated summaries can be plugged in later where the templates are.
- **SQLite for now.** One file and nothing to install. Moving to PostgreSQL only means changing `database.py`.
- **Scaling up later.** For much more traffic: move collection into its own worker with a queue, switch to
  PostgreSQL, cache API answers, and push updates to the browser with Server-Sent Events.

## Known limits

- The score measures reported activity, not how safe people are. Countries with strict breach-reporting laws can
  look worse because more attacks become public. Every country card says this.
- Matching countries by name in headlines misses some stories and occasionally picks the wrong country.
- English headlines only for now. GDELT covers 65 languages, so that's a clear next step.
- The "what to do" steps come from templates, so they are general rather than specific to each company.

## Ideas for next versions

1. Alerts: follow a country or company and get an email or browser notification for a big attack.
2. More official sources per country (government cyber agencies' alert feeds).
3. Short two-sentence summaries of each attack, in plain words.
4. More news categories beyond cyber security, using the `category` field.
5. A "how many sources confirm this" badge that counts across different publishers over time.

## Data sources and credit

- News: [GDELT Project](https://www.gdeltproject.org/), free, no key.
- Ransomware claims: [ransomware.live](https://www.ransomware.live/), free, no key. Check their terms before any commercial use.
- Map: [Natural Earth](https://www.naturalearthdata.com/), public domain.
- Flags: [flag-icons](https://github.com/lipis/flag-icons), MIT licence.
- Globe: [react-globe.gl](https://github.com/vasturiano/react-globe.gl), MIT licence.
