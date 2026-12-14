// "Ask the news": type a question, get a short answer written only from the saved stories,
// with those stories listed underneath so you can check it. If there's no checked answer,
// you still get the stories that match your words.
import { useEffect, useRef, useState } from "react";
import { api, type AskResult, type CountrySummary, type Story } from "../api";
import StoryRow from "./StoryRow";
import { SkeletonRows } from "./Severity";
import { CloseIcon } from "./icons";

const EXAMPLES = [
  "Were any hospitals attacked this week?",
  "What happened in Australia this week?",
  "Were any banks hit?",
];

interface Props {
  open: boolean;
  onClose: () => void;
  byCode: Map<string, CountrySummary>;
  onOpenStory: (story: Story) => void;
}

export default function AskDialog({ open, onClose, byCode, onOpenStory }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AskResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const d = dialog.current;
    if (!d) return;
    if (open && !d.open) {
      d.showModal();
      input.current?.focus();
    }
    if (!open && d.open) d.close();
  }, [open]);

  async function ask(text: string) {
    const q = text.trim();
    if (q.length < 2 || loading || !api.ask) return;
    setQuestion(q);
    setLoading(true);
    setFailed(false);
    setResult(null);
    try {
      setResult(await api.ask(q));
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  }

  const countryOf = (s: Story) => {
    const c = byCode.get(s.country);
    return c && { name: c.name, flag: c.flag };
  };
  const answered = result?.status === "answered";

  return (
    <dialog ref={dialog} className="about ask" onClose={onClose} onClick={(e) => e.target === dialog.current && onClose()}>
      <div className="about-inner">
        <div className="about-head">
          <h2>Ask the news</h2>
          <button className="icon-button" onClick={onClose} aria-label="Close"><CloseIcon /></button>
        </div>

        <form className="ask-form" onSubmit={(e) => { e.preventDefault(); ask(question); }}>
          <input ref={input} value={question} maxLength={200} onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask about the attack news we've collected" aria-label="Your question" />
          <button type="submit" disabled={loading || question.trim().length < 2}>Ask</button>
        </form>

        {!result && !loading && !failed && (
          <div className="ask-examples">
            {EXAMPLES.map((q) => <button key={q} className="chip-link" onClick={() => ask(q)}>{q}</button>)}
          </div>
        )}

        {loading && <><p className="muted ask-note">Reading the saved news…</p><SkeletonRows count={2} /></>}
        {failed && <p className="ask-note">We couldn't reach the server. Please try again.</p>}

        {result && (
          <div className="ask-result">
            {answered && (
              <>
                <p className="ask-label">AI answer, written only from the stories below</p>
                <p className="ask-answer">{result.answer}</p>
              </>
            )}
            {result.message && <p className="ask-note">{result.message}</p>}

            {result.sources.length > 0 && (
              <>
                <h3>Sources</h3>
                <ol className="story-list ask-sources">
                  {result.sources.map((s) => <StoryRow key={s.id} story={s} country={countryOf(s)} onOpen={onOpenStory} />)}
                </ol>
              </>
            )}
            {result.other_matches.length > 0 && (
              <>
                <h3>{answered ? "Other stories that matched" : "Stories that matched your words"}</h3>
                <ul className="story-list">
                  {result.other_matches.map((s) => <StoryRow key={s.id} story={s} country={countryOf(s)} onOpen={onOpenStory} />)}
                </ul>
              </>
            )}
            {answered && <p className="ask-foot">Answers can be wrong. Open a source to check it.</p>}
          </div>
        )}
      </div>
    </dialog>
  );
}
