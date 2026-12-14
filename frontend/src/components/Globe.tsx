// The 3D globe. Built with react-globe.gl, which draws on three.js (WebGL).
//
// What you see, from the bottom up:
//   the Earth     a NASA night-time photo (city lights), with mountains for depth
//   countries     each country's outline; countries with a score are tinted by their level
//   rings         pulsing circles where an attack was reported in the last 24 hours
import { useEffect, useMemo, useRef, useState } from "react";
import GlobeGL, { GlobeMethods } from "react-globe.gl";
import { geoContains } from "d3-geo";
import type { CountrySummary } from "../api";
import { BAND_COLORS } from "../colors";

const BASE = import.meta.env.BASE_URL;

interface Feature {
  type: "Feature";
  properties: { iso2: string; name: string };
  geometry: GeoJSON.Geometry;
}

interface Props {
  countries: Map<string, CountrySummary>;
  rings: { iso2: string; lat: number; lng: number; rating: number }[];
  selected: string | null;
  onSelect: (iso2: string) => void;
}

/** "#d9434f" plus 0.5 gives "rgba(217, 67, 79, 0.5)". */
function withAlpha(hex: string, alpha: number) {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${n >> 16}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
}

/** Which country contains this point? Shared with the tests. */
export function countryAtPoint(features: Feature[], lat: number, lng: number): string | null {
  const hit = features.find((f) => geoContains(f, [lng, lat]));
  return hit ? hit.properties.iso2 : null;
}

export default function Globe({ countries, rings, selected, onSelect }: Props) {
  const globeRef = useRef<GlobeMethods>();
  const boxRef = useRef<HTMLDivElement>(null);
  const [features, setFeatures] = useState<Feature[]>([]);
  const [hovered, setHovered] = useState<string | null>(null);
  const [size, setSize] = useState({ width: 800, height: 600 });

  // Load the country shapes once.
  useEffect(() => {
    fetch(`${BASE}world.geojson`).then((r) => r.json()).then((d) => setFeatures(d.features));
  }, []);

  // Keep the globe the same size as its box when the window changes size.
  useEffect(() => {
    const box = boxRef.current;
    if (!box) return;
    const observer = new ResizeObserver(([entry]) =>
      setSize({ width: entry.contentRect.width, height: entry.contentRect.height }));
    observer.observe(box);
    return () => observer.disconnect();
  }, []);

  // Turn slowly when nobody is using it. Stop when a country is chosen,
  // and while the pointer is over a country so it doesn't slide away.
  useEffect(() => {
    const controls = globeRef.current?.controls();
    if (!controls) return;
    controls.autoRotate = !selected && !hovered;
    controls.autoRotateSpeed = 0.3;
  }, [selected, hovered, features]);

  const narrow = size.width < 640;

  // Start facing the busiest part of the world.
  useEffect(() => {
    if (features.length) globeRef.current?.pointOfView({ lat: 22, lng: 15, altitude: narrow ? 2.7 : 2.1 });
  }, [features.length]);

  // Fly to the chosen country.
  useEffect(() => {
    const c = selected && countries.get(selected);
    if (c) globeRef.current?.pointOfView({ lat: c.lat, lng: c.lng, altitude: narrow ? 2.2 : 1.7 }, 1100);
  }, [selected, countries, narrow]);

  // ---- clicking a country
  // We work out the country ourselves instead of trusting the library's click event,
  // which drops clicks after the smallest mouse or touchpad movement:
  //   1. a press and release less than 6 pixels apart counts as a click
  //   2. turn the click's screen position into a latitude and longitude on the Earth
  //   3. find the country whose outline contains that point
  const pressedAt = useRef<{ x: number; y: number } | null>(null);

  function countryAtScreen(clientX: number, clientY: number): string | null {
    const box = boxRef.current?.getBoundingClientRect();
    const spot = box && globeRef.current?.toGlobeCoords(clientX - box.left, clientY - box.top);
    if (!spot) return null; // clicked on space, not on the Earth
    return countryAtPoint(features, spot.lat, spot.lng);
  }

  // ---- colours
  const style = useMemo(() => {
    function band(code: string) {
      return countries.get(code)?.band ?? "Not enough data";
    }
    return {
      cap(code: string) {
        const b = band(code);
        const active = code === selected || code === hovered;
        if (b === "Not enough data") return active ? "rgba(255, 255, 255, 0.14)" : "rgba(0, 0, 0, 0)";
        return withAlpha(BAND_COLORS[b], active ? 0.85 : 0.55);
      },
      stroke(code: string) {
        return code === selected ? "rgba(255, 255, 255, 0.95)" : "rgba(255, 255, 255, 0.22)";
      },
      altitude(code: string) {
        return code === selected ? 0.03 : code === hovered ? 0.018 : 0.006;
      },
    };
  }, [countries, selected, hovered]);

  const code = (f: object) => (f as Feature).properties.iso2;

  return (
    <div
      className="globe-box"
      ref={boxRef}
      // "Capture" means we see the press before the globe's own handlers can swallow it.
      onPointerDownCapture={(e) => { pressedAt.current = { x: e.clientX, y: e.clientY }; }}
      onPointerUpCapture={(e) => {
        const start = pressedAt.current;
        pressedAt.current = null;
        if (!start || Math.hypot(e.clientX - start.x, e.clientY - start.y) >= 6) return; // that was a drag
        const hit = countryAtScreen(e.clientX, e.clientY);
        if (hit) onSelect(hit);
      }}
    >
      <GlobeGL
        ref={globeRef}
        width={size.width}
        height={size.height}
        backgroundColor="rgba(0,0,0,0)"
        globeImageUrl={`${BASE}textures/earth-night.jpg`}
        bumpImageUrl={`${BASE}textures/earth-topology.png`}
        showAtmosphere
        atmosphereColor="#6fa3ff"
        atmosphereAltitude={0.18}
        polygonsData={features}
        polygonCapColor={(f) => style.cap(code(f))}
        polygonSideColor={() => "rgba(0, 0, 0, 0)"}
        polygonStrokeColor={(f) => style.stroke(code(f))}
        polygonAltitude={(f) => style.altitude(code(f))}
        polygonsTransitionDuration={200}
        polygonLabel={(f) => {
          const c = countries.get(code(f));
          if (!c) return "";
          const score = c.score === null ? "Not enough data" : `<b>${c.score}</b> ${c.band}`;
          return `<div class="globe-tip"><div class="globe-tip-name"><span class="fi fi-${c.flag}"></span> ${c.name}</div>`
            + `<div class="globe-tip-score"><span class="level-dot" style="background:${BAND_COLORS[c.band]}"></span>${score}</div>`
            + `<div class="globe-tip-hint">Click to see its news</div></div>`;
        }}
        onPolygonHover={(f) => setHovered(f ? code(f) : null)}
        ringsData={rings}
        ringLat="lat"
        ringLng="lng"
        ringColor={() => (t: number) => `rgba(255, 196, 130, ${0.95 * (1 - t)})`}
        ringMaxRadius={(r) => 2 + (r as { rating: number }).rating}
        ringPropagationSpeed={1.5}
        ringRepeatPeriod={1600}
      />
    </div>
  );
}
