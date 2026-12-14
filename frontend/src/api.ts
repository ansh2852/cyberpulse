// Talking to the Python server. Each function matches one route in backend/app/main.py.

export type Band = "Low" | "Elevated" | "High" | "Severe" | "Not enough data";

export interface CountrySummary {
  iso2: string;
  name: string;
  aliases: string[];
  flag: string;
  lat: number;
  lng: number;
  score: number | null;
  band: Band;
  trend?: "up" | "down" | "steady" | null;
  enough_data?: boolean;
  still_learning?: boolean;
  news_this_week?: number;
  ransomware_this_week?: number;
}

// One news story or criminal claim, already written in plain words by the server.
export interface Story {
  id: string;
  country: string;
  headline: string;
  type: string;
  is_claim: boolean;
  rating: number;
  rating_label: string;
  rating_reasons: string[];
  rating_may_change: boolean;
  what_happened: string;
  /** Two sentences written by a local AI model from the news site's own words, or null if there isn't a checked one. */
  ai_summary: string | null;
  does_it_affect_me: string;
  what_to_do: string[];
  reported_by: number;
  source_label: string;
  published_at: string;
  is_sample: boolean;
  details: { source: string; link: string | null; notes: string };
}

export interface CountryDetail extends CountrySummary {
  score_in_words: string;
  /** Stories rated Serious (4) or Severe (5) this week. */
  serious_this_week: number;
  /** Each story counts by its rating: Minor 1, Low 3, Moderate 9, Serious 27, Severe 81. */
  points_this_week: number;
  points_normal_week: number;
  stories: Story[];
  story_count: number;
  caveats: string[];
}

export interface WorldOverview {
  busiest: CountrySummary[];
  top_stories: Story[];
  rings: { iso2: string; lat: number; lng: number; rating: number }[];
  countries_with_data: number;
}

export interface AskResult {
  question: string;
  /** answered: a checked answer. not_covered / no_matches: the stored news doesn't answer it.
   *  ai_off / not_checked: no written answer, but the matching stories are listed. */
  status: "answered" | "not_covered" | "no_matches" | "ai_off" | "not_checked" | "unavailable";
  /** Written only from the stories in `sources`, with [1] [2] pointing to them. */
  answer: string | null;
  message: string | null;
  sources: Story[];
  other_matches: Story[];
}

export interface Status {
  demo: boolean;
  refresh_minutes: number;
  sources: { source: string; last_success: string | null; last_error: string | null }[];
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(path, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`Request failed: ${response.status}`);
  return response.json();
}

async function get<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`Request failed: ${response.status}`);
  return response.json();
}

// Static demo: a version with no Python server, for sharing a link to open on a phone.
// It reads one saved file of sample answers (made by scripts/export_demo_snapshot.py).
const STATIC_DEMO = import.meta.env.VITE_STATIC_DEMO === "true";

interface Snapshot {
  countries: CountrySummary[];
  world: WorldOverview;
  status: Status;
  details: Record<string, CountryDetail>;
}
let snapshot: Promise<Snapshot> | null = null;
function fromSnapshot<T>(pick: (s: Snapshot) => T): Promise<T> {
  snapshot ??= get<Snapshot>(`${import.meta.env.BASE_URL}snapshot.json`);
  return snapshot.then(pick);
}

export const api = STATIC_DEMO
  ? {
      countries: () => fromSnapshot((s) => s.countries),
      country: (iso2: string) => fromSnapshot((s) => s.details[iso2]),
      world: () => fromSnapshot((s) => s.world),
      status: () => fromSnapshot((s) => s.status),
      ask: null, // needs the Python server
    }
  : {
      countries: () => get<CountrySummary[]>("/api/countries"),
      country: (iso2: string) => get<CountryDetail>(`/api/countries/${iso2}`),
      world: () => get<WorldOverview>("/api/world"),
      status: () => get<Status>("/api/status"),
      ask: (question: string) => post<AskResult>("/api/ask", { question }),
    };

// "4 min ago", "2h ago", "3d ago": short enough for a list row.
export function timeAgo(iso: string | null): string {
  if (!iso) return "not yet";
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.round(hours / 24)}d ago`;
}

// "13 Dec, 4:05 pm" in the reader's own time zone, for the full story view.
export function fullTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    day: "numeric", month: "short", hour: "numeric", minute: "2-digit",
  });
}
