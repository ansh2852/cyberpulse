// One country. It opens on its news, which you can sort three ways.
// The second tab explains its score and how it was worked out.
import { useMemo, useState } from "react";
import type { CountryDetail, Story } from "../api";
import { BAND_COLORS } from "../colors";
import { LevelPill } from "./Severity";
import StoryRow from "./StoryRow";

type Sort = "top" | "latest" | "reported";
const SORTS: { id: Sort; label: string }[] = [
  { id: "top", label: "Top" },
  { id: "latest", label: "Latest" },
  { id: "reported", label: "Most reported" },
];

// Top: worst first, then the most covered, then the newest.
function sortStories(stories: Story[], sort: Sort): Story[] {
  const copy = [...stories];
  const newest = (a: Story, b: Story) => b.published_at.localeCompare(a.published_at);
  if (sort === "latest") return copy.sort(newest);
  if (sort === "reported") return copy.sort((a, b) => b.reported_by - a.reported_by || newest(a, b));
  return copy.sort((a, b) => b.rating - a.rating || b.reported_by - a.reported_by || newest(a, b));
}

interface Props {
  country: CountryDetail;
  onOpenStory: (story: Story) => void;
}

export default function CountryView({ country, onOpenStory }: Props) {
  const [tab, setTab] = useState<"news" | "level">("news");
  const [sort, setSort] = useState<Sort>("top");
  const stories = useMemo(() => sortStories(country.stories, sort), [country.stories, sort]);

  return (
    <div className="country">
      <div className="country-head">
        <span className={`fi fi-${country.flag} country-flag`} aria-hidden />
        <div>
          <h2>{country.name}</h2>
          <LevelPill score={country.score} band={country.band} trend={country.trend} />
        </div>
      </div>

      <div className="tabs" role="tablist">
        <button role="tab" aria-selected={tab === "news"} onClick={() => setTab("news")}>
          News <span className="count">{country.story_count}</span>
        </button>
        <button role="tab" aria-selected={tab === "level"} onClick={() => setTab("level")}>
          Score
        </button>
      </div>

      {tab === "news" ? (
        <div role="tabpanel">
          {stories.length > 0 && (
            <div className="sort" role="radiogroup" aria-label="Sort news">
              {SORTS.map((s) => (
                <button key={s.id} role="radio" aria-checked={sort === s.id} onClick={() => setSort(s.id)}>
                  {s.label}
                </button>
              ))}
            </div>
          )}
          {stories.length ? (
            <ul className="story-list">
              {stories.map((s) => <StoryRow key={s.id} story={s} onOpen={onOpenStory} />)}
            </ul>
          ) : (
            <p className="empty">No cyber attack news for {country.name} in the last 7 days.</p>
          )}
          {country.story_count > stories.length && (
            <p className="list-note">Showing {stories.length} of {country.story_count} stories from the last 7 days.</p>
          )}
        </div>
      ) : (
        <div role="tabpanel" className="level">
          <p className="level-words">{country.score_in_words}</p>
          {country.score !== null && (
            <div className="meter" aria-hidden>
              <span style={{ width: `${country.score}%`, background: BAND_COLORS[country.band] }} />
            </div>
          )}
          <dl className="facts">
            <div><dt>Attacks this week</dt><dd>{(country.news_this_week ?? 0) + (country.ransomware_this_week ?? 0)}</dd></div>
            <div><dt>Serious or severe</dt><dd>{country.serious_this_week ?? 0}</dd></div>
            <div><dt>Attack points this week</dt><dd>{country.points_this_week ?? 0}</dd></div>
            <div><dt>A normal week</dt><dd>{Math.round(country.points_normal_week ?? 0)}</dd></div>
          </dl>
          <p className="muted small">
            Each attack counts by how bad it is, and each level up counts three times as much, so one
            severe attack outweighs many small ones. The level compares this week with the country's own
            normal week, so a big country isn't marked high just for being big.
            {country.still_learning && " We don't have a few weeks of history yet, so for now it compares countries with each other."}
          </p>
          <ul className="caveats">{country.caveats.map((c) => <li key={c}>{c}</li>)}</ul>
        </div>
      )}
    </div>
  );
}
