// What you see before picking a country: the biggest stories from the last two days,
// and a second tab ranking countries by how serious their week has been.
import { useState } from "react";
import type { CountrySummary, Story, WorldOverview } from "../api";
import { LevelPill, SkeletonRows } from "./Severity";
import StoryRow from "./StoryRow";

interface Props {
  world: WorldOverview | null;
  countries: CountrySummary[];
  byCode: Map<string, CountrySummary>;
  onOpenStory: (story: Story) => void;
  onSelectCountry: (iso2: string) => void;
}

export default function WorldView({ world, countries, byCode, onOpenStory, onSelectCountry }: Props) {
  const [tab, setTab] = useState<"stories" | "countries">("stories");
  const ranked = countries.filter((c) => c.score !== null).sort((a, b) => (b.score ?? 0) - (a.score ?? 0));
  const learning = ranked.some((c) => c.still_learning);

  return (
    <div className="world">
      <div className="tabs" role="tablist">
        <button role="tab" aria-selected={tab === "stories"} onClick={() => setTab("stories")}>Top stories</button>
        <button role="tab" aria-selected={tab === "countries"} onClick={() => setTab("countries")}>
          Countries {ranked.length > 0 && <span className="count">{ranked.length}</span>}
        </button>
      </div>

      {tab === "stories" ? (
        !world ? (
          <SkeletonRows />
        ) : world.top_stories.length ? (
          <ul className="story-list" role="tabpanel">
            {world.top_stories.map((s) => {
              const c = byCode.get(s.country);
              return <StoryRow key={s.id} story={s} onOpen={onOpenStory} country={c && { name: c.name, flag: c.flag }} />;
            })}
          </ul>
        ) : (
          <p className="empty">No new cyber attack news in the last two days.</p>
        )
      ) : (
        <div role="tabpanel">
          <p className="list-note">
            {learning
              ? "Ranked by how serious each country's attack news is this week. Countries with too little news aren't ranked."
              : "Ranked by how much more serious each country's attack news is than in a normal week."}
          </p>
          <ol className="country-list">
            {ranked.map((c, i) => (
              <li key={c.iso2}>
                <button className="country-row" onClick={() => onSelectCountry(c.iso2)}>
                  <span className="rank">{i + 1}</span>
                  <span className={`fi fi-${c.flag}`} aria-hidden />
                  <span className="country-name">{c.name}</span>
                  <LevelPill score={c.score} band={c.band} trend={c.trend} />
                </button>
              </li>
            ))}
          </ol>
          {ranked.length === 0 && <p className="empty">No country has enough news yet to rank.</p>}
        </div>
      )}
    </div>
  );
}
