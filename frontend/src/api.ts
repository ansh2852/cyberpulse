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

export interface AttackCard {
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
  does_it_affect_me: string;
  what_to_do: string[];
  reported_by: number;
  published_at: string;
  is_sample: boolean;
  details: { source: string; link: string | null; notes: string };
}

export interface CountryDetail extends CountrySummary {
  score_in_words: string;
  news_part: number | null;
  ransomware_part: number | null;
  news_normal_week: number;
  ransomware_normal_week: number;
  attacks: AttackCard[];
  claims: AttackCard[];
  caveats: string[];
}

export interface WorldOverview {
  busiest: CountrySummary[];
  worst_recent: AttackCard[];
  rings: { iso2: string; lat: number; lng: number; rating: number }[];
  countries_with_data: number;
}

export interface Status {
  demo: boolean;
  refresh_minutes: number;
  sources: { source: string; last_success: string | null; last_error: string | null }[];
}

async function get<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`Request failed: ${response.status}`);
  return response.json();
}

export const api = {
  countries: () => get<CountrySummary[]>("/api/countries"),
  country: (iso2: string) => get<CountryDetail>(`/api/countries/${iso2}`),
  world: () => get<WorldOverview>("/api/world"),
  status: () => get<Status>("/api/status"),
};

// "4 minutes ago", "2 hours ago"
export function timeAgo(iso: string | null): string {
  if (!iso) return "not yet";
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} hour${hours === 1 ? "" : "s"} ago`;
  const days = Math.round(hours / 24);
  return `${days} day${days === 1 ? "" : "s"} ago`;
}
