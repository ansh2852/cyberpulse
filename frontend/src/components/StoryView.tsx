// The full story: what happened, who it affects, and what to do, in plain words.
// The rating's reasons and the original source sit at the bottom for anyone who wants them.
import { fullTime, type Story } from "../api";
import { SeverityMeter } from "./Severity";
import { ExternalIcon } from "./icons";

export default function StoryView({ story }: { story: Story }) {
  const reasons = story.rating_reasons.length ? story.rating_reasons.join(". ") + "." : "Few details are known yet.";
  return (
    <article className="story">
      <div className="story-kicker">
        <span>{story.type}</span>
        {story.is_claim && <span className="tag-unconfirmed">Unconfirmed</span>}
      </div>
      <h2 className="story-title">{story.headline}</h2>
      <p className="story-byline">
        {fullTime(story.published_at)}
        {!story.is_claim && ` · reported by ${story.reported_by} ${story.reported_by === 1 ? "source" : "sources"}`}
      </p>

      <div className="severity-box">
        <SeverityMeter rating={story.rating} label={story.rating_label} large />
        <p>
          <b>{story.rating} out of 5.</b> {reasons}
          {story.rating_may_change && " This may change as more is known."}
        </p>
      </div>

      {story.ai_summary ? (
        <section>
          <h3>AI summary</h3>
          <p>{story.ai_summary}</p>
          <p className="ai-note">Written by a computer from the news site's own words. It can make mistakes, so check the full story for anything important.</p>
        </section>
      ) : (
        <section>
          <h3>What happened</h3>
          <p>{story.what_happened}</p>
        </section>
      )}
      <section>
        <h3>Who's affected</h3>
        <p>{story.does_it_affect_me}</p>
      </section>
      <section>
        <h3>What you can do</h3>
        <ol className="steps">{story.what_to_do.map((step) => <li key={step}>{step}</li>)}</ol>
      </section>

      <footer className="story-source">
        <span className="muted">Source: {story.source_label}</span>
        {story.details.link && (
          <a href={story.details.link} target="_blank" rel="noreferrer">
            Read the original <ExternalIcon size={14} />
          </a>
        )}
      </footer>
    </article>
  );
}
