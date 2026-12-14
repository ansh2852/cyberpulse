// "How it works": the short version of the README, for people using the app.
import { useEffect, useRef } from "react";
import { BAND_COLORS, BAND_ORDER } from "../colors";
import { CloseIcon } from "./icons";

export default function AboutDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);

  // A real <dialog> gives us focus handling and the Escape key for free.
  useEffect(() => {
    const d = dialog.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);

  return (
    <dialog ref={dialog} className="about" onClose={onClose} onClick={(e) => e.target === dialog.current && onClose()}>
      <div className="about-inner">
        <div className="about-head">
          <h2>How CyberPulse works</h2>
          <button className="icon-button" onClick={onClose} aria-label="Close"><CloseIcon /></button>
        </div>

        <h3>The colours on the globe</h3>
        <p>Each story counts more the worse it is (a 5 counts as much as 81 stories rated 1), so one severe
          attack outweighs many small ones. A country turns orange or red when its attack news is much more
          serious than in its own normal week. For the first two weeks there's no normal week yet, so the
          colours rank countries against each other. A country needs a little news before it gets a colour,
          so one small story can't paint it red.</p>
        <ul className="about-legend">
          {BAND_ORDER.map((b) => (
            <li key={b}><span className="level-dot" style={{ background: BAND_COLORS[b] }} /> {b}</li>
          ))}
        </ul>

        <h3>How bad is each story</h3>
        <p>Every story gets 1 to 5. It goes up when an essential service like a hospital or bank is hit (more if a hospital, power,
          water or transport service stops working),
          when many people are affected, when sensitive details like health or bank records are taken, when
          people can't use a service right now, and when many news sites report it. Unconfirmed claims stop
          at 3, and police arrests or advice stay at 1.</p>

        <h3>Unconfirmed stories</h3>
        <p>Some stories are claims posted by criminal groups. They haven't been confirmed by the
          organisation and may be false.</p>

        <h3>Where the news comes from</h3>
        <p>Cyber security news sites such as BleepingComputer and The Record, Google News in eleven
          countries, news sites worldwide gathered by the GDELT Project, and criminal group claims tracked
          by ransomware.live. We check for new stories every 5 minutes.</p>
      </div>
    </dialog>
  );
}
