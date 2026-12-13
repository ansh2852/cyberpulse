// One line in a list of stories: what kind of attack, the headline, how bad, and how fresh.
// Tapping it opens the full story.
import { timeAgo, type Story } from "../api";
import { SeverityMeter } from "./Severity";

interface Props {
  story: Story;
  onOpen: (story: Story) => void;
  country?: { name: string; flag: string }; // shown in world lists, hidden inside a country
}

export default function StoryRow({ story, onOpen, country }: Props) {
  return (
    <li>
      <button className="story-row" onClick={() => onOpen(story)}>
        <span className="story-kicker">
          {country && (
            <span className="story-country">
              <span className={`fi fi-${country.flag}`} aria-hidden /> {country.name}
            </span>
          )}
          <span>{story.type}</span>
          {story.is_claim && <span className="tag-unconfirmed">Unconfirmed</span>}
        </span>
        <span className="story-headline">{story.headline}</span>
        <span className="story-meta">
          <SeverityMeter rating={story.rating} label={story.rating_label} />
          <span className="dot-sep" aria-hidden>·</span>
          <span>{timeAgo(story.published_at)}</span>
          {!story.is_claim && story.reported_by > 1 && (
            <>
              <span className="dot-sep" aria-hidden>·</span>
              <span>{story.reported_by} sources</span>
            </>
          )}
        </span>
      </button>
    </li>
  );
}
