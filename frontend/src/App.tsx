// The whole page: a bar on top, the globe behind, and a panel that shows one thing at a time.
//
// The panel works like pages in an app: World -> a country -> one story.
// Each page has its own web address (#/JP, #/JP/story/abc), so the phone's back
// button and shared links work. Everything reloads every minute.
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { api, type CountryDetail, type CountrySummary, type Status, type Story, type WorldOverview } from "./api";
import Globe from "./components/Globe";
import TopBar, { StatusChip } from "./components/TopBar";
import WorldView from "./components/WorldView";
import CountryView from "./components/CountryView";
import StoryView from "./components/StoryView";
import CountryTable from "./components/CountryTable";
import Legend from "./components/Legend";
import AboutDialog from "./components/AboutDialog";
import AskDialog from "./components/AskDialog";
import { SkeletonRows } from "./components/Severity";
import { BackIcon } from "./components/icons";

const REFRESH_MS = 60_000;

// Can this device draw 3D graphics? If not, we show a list instead of the globe.
function canDraw3D(): boolean {
  try {
    return !!document.createElement("canvas").getContext("webgl");
  } catch {
    return false;
  }
}

// ---- page addresses: "#/" world, "#/JP" a country, "#/JP/story/<id>" or "#/story/<id>" a story
interface Route { country: string | null; story: string | null }

function readRoute(): Route {
  const parts = window.location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  if (parts[0] === "story") return { country: null, story: parts[1] ?? null };
  return { country: parts[0]?.toUpperCase() ?? null, story: parts[1] === "story" ? parts[2] ?? null : null };
}

function routeToHash(r: Route): string {
  if (r.country && r.story) return `#/${r.country}/story/${r.story}`;
  if (r.country) return `#/${r.country}`;
  if (r.story) return `#/story/${r.story}`;
  return "#/";
}

export default function App() {
  const [countries, setCountries] = useState<CountrySummary[]>([]);
  const [world, setWorld] = useState<WorldOverview | null>(null);
  const [status, setStatus] = useState<Status | null>(null);
  const [detail, setDetail] = useState<CountryDetail | null>(null);
  const [route, setRoute] = useState<Route>(readRoute);
  const [error, setError] = useState(false);
  const [has3D] = useState(canDraw3D);
  const [listView, setListView] = useState(!has3D);
  const [aboutOpen, setAboutOpen] = useState(false);
  const [askOpen, setAskOpen] = useState(false);
  const [askedStories, setAskedStories] = useState<Story[]>([]); // stories opened from an answer
  const [expanded, setExpanded] = useState(false); // phones only: panel pulled up or down

  // ---- loading data
  const loadAll = useCallback(async () => {
    try {
      const [c, w, s] = await Promise.all([api.countries(), api.world(), api.status()]);
      setCountries(c);
      setWorld(w);
      setStatus(s);
      setError(false);
    } catch {
      setError(true);
    }
  }, []);

  useEffect(() => {
    loadAll();
    const timer = setInterval(loadAll, REFRESH_MS);
    return () => clearInterval(timer);
  }, [loadAll]);

  // Load the chosen country (and reload it whenever everything else reloads).
  useEffect(() => {
    if (!route.country) return setDetail(null);
    if (detail?.iso2 !== route.country) setDetail(null);
    api.country(route.country).then(setDetail).catch(() => setError(true));
    // `detail` is left out of the list below on purpose, or this would run forever.
  }, [route.country, countries]);

  // ---- moving between pages
  // We keep a step count in the browser history, so our Back button never leaves the app.
  const go = useCallback((next: Route) => {
    try {
      window.history.pushState({ step: (window.history.state?.step ?? 0) + 1 }, "", routeToHash(next));
    } catch { /* some embedded viewers block this; the page still works without addresses */ }
    setRoute(next);
    setExpanded(!!(next.country || next.story));
  }, []);

  const back = useCallback(() => {
    if ((window.history.state?.step ?? 0) > 0) return window.history.back();
    const parent: Route = route.story ? { country: route.country, story: null } : { country: null, story: null };
    try { window.history.replaceState({ step: 0 }, "", routeToHash(parent)); } catch { /* see above */ }
    setRoute(parent);
    setExpanded(!!parent.country);
  }, [route]);

  useEffect(() => {
    const onPop = () => {
      const r = readRoute();
      setRoute(r);
      setExpanded(!!(r.country || r.story));
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  // Escape steps back one page (the search box and the dialog handle Escape themselves).
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key !== "Escape" || aboutOpen || askOpen || e.target instanceof HTMLInputElement) return;
      if (route.country || route.story) back();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [route, back, aboutOpen, askOpen]);

  const selectCountry = useCallback((iso2: string) => go({ country: iso2, story: null }), [go]);
  const openStory = useCallback((s: Story) => go({ country: route.country, story: s.id }), [go, route.country]);
  const goHome = useCallback(() => go({ country: null, story: null }), [go]);
  // A story from an answer may be older than the lists on screen, so keep it to open it.
  const openAskedStory = useCallback((s: Story) => {
    setAskedStories((list) => [s, ...list.filter((x) => x.id !== s.id)].slice(0, 20));
    setAskOpen(false);
    go({ country: null, story: s.id });
  }, [go]);

  // ---- what to show
  const byCode = useMemo(() => new Map(countries.map((c) => [c.iso2, c])), [countries]);
  const storyPool = route.country ? detail?.stories : world?.top_stories;
  const story = route.story
    ? storyPool?.find((s) => s.id === route.story) ?? askedStories.find((s) => s.id === route.story) ?? null
    : null;
  const page = route.story ? "story" : route.country ? "country" : "world";
  const storyCountry = story && byCode.get(story.country);

  // Remember how far down each list you scrolled, and go back there when you return.
  const body = useRef<HTMLDivElement>(null);
  const scrolls = useRef<Record<string, number>>({});
  const pageKey = routeToHash(route);
  const lastKey = useRef(pageKey);
  useLayoutEffect(() => {
    if (!body.current) return;
    scrolls.current[lastKey.current] = body.current.scrollTop;
    body.current.scrollTop = page === "story" ? 0 : scrolls.current[pageKey] ?? 0;
    lastKey.current = pageKey;
  }, [pageKey, page]);

  const backLabel = page === "story" ? (route.country ? byCode.get(route.country)?.name ?? "Back" : "Top stories") : "World";

  return (
    <div className="app">
      <TopBar
        countries={countries}
        status={status}
        listView={listView}
        canShowGlobe={has3D}
        onSelect={selectCountry}
        onHome={goHome}
        onToggleView={setListView}
        onAbout={() => setAboutOpen(true)}
        onAsk={api.ask ? () => setAskOpen(true) : null}
      />

      {error && (
        <div className="toast" role="alert">
          We can't reach the server right now. Trying again every minute.
          <button onClick={loadAll}>Retry</button>
        </div>
      )}

      <main className="stage">
        {listView ? (
          <CountryTable countries={countries} onSelect={selectCountry} />
        ) : (
          <>
            <Globe countries={byCode} rings={world?.rings ?? []} selected={route.country ?? story?.country ?? null} onSelect={selectCountry} />
            <Legend />
          </>
        )}

        <aside className={`sheet ${expanded ? "expanded" : ""}`} aria-label="News">
          <button className="sheet-handle" onClick={() => setExpanded(!expanded)}
            aria-label={expanded ? "Show less" : "Show more"} aria-expanded={expanded}>
            <span />
          </button>

          <div className="sheet-head">
            {page === "world" ? (
              <div className="sheet-title">
                <h1>Cyber attack news</h1>
                <span className="muted">Worldwide · last 2 days</span>
              </div>
            ) : (
              <button className="back" onClick={back}><BackIcon size={16} /> {backLabel}</button>
            )}
            {page === "story" && storyCountry && !route.country && (
              <button className="chip-link" onClick={() => selectCountry(storyCountry.iso2)}>
                <span className={`fi fi-${storyCountry.flag}`} aria-hidden /> {storyCountry.name}
              </button>
            )}
          </div>

          {/* On phones, starting to scroll the list pulls the sheet up. */}
          <div className="sheet-body" ref={body}
            onScroll={(e) => !expanded && e.currentTarget.scrollTop > 24 && setExpanded(true)}>
            {page === "world" && (
              <WorldView world={world} countries={countries} byCode={byCode}
                onOpenStory={openStory} onSelectCountry={selectCountry} />
            )}
            {page === "country" && (detail ? <CountryView key={detail.iso2} country={detail} onOpenStory={openStory} /> : <SkeletonRows />)}
            {page === "story" && (story ? <StoryView story={story} />
              : storyPool ? <p className="empty">This story is no longer in the last week's news.</p>
              : <SkeletonRows count={3} />)}
          </div>

          <div className="sheet-foot show-mobile"><StatusChip status={status} /></div>
        </aside>
      </main>

      <AboutDialog open={aboutOpen} onClose={() => setAboutOpen(false)} />
      <AskDialog open={askOpen} onClose={() => setAskOpen(false)} byCode={byCode} onOpenStory={openAskedStory} />
    </div>
  );
}
