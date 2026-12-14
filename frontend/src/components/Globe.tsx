// The spinning 3D globe. Built with react-globe.gl, which draws on three.js (WebGL).
//
// Layers we use:
//   polygons  the country shapes, coloured by their score band
//   rings     pulsing circles where an attack was reported in the last 24 hours
import { useEffect, useMemo, useRef, useState } from "react";
import GlobeGL, { GlobeMethods } from "react-globe.gl";
import { MeshPhongMaterial } from "three";
import type { CountrySummary } from "../api";
import { BAND_COLORS, GLOBE_NO_DATA } from "../colors";

// A clear blue sea, lighter than the page behind it, so the globe stands out.
const oceanMaterial = new MeshPhongMaterial({ color: "#173a63", emissive: "#0a1a2e", shininess: 14 });

interface Feature {
  properties: { iso2: string; name: string };
  geometry: object;
}

interface Props {
  countries: Map<string, CountrySummary>;
  rings: { iso2: string; lat: number; lng: number; rating: number }[];
  selected: string | null;
  onSelect: (iso2: string) => void;
}

export default function Globe({ countries, rings, selected, onSelect }: Props) {
  const globeRef = useRef<GlobeMethods>();
  const boxRef = useRef<HTMLDivElement>(null);
  const [features, setFeatures] = useState<Feature[]>([]);
  const [hovered, setHovered] = useState<string | null>(null);
  const [size, setSize] = useState({ width: 800, height: 600 });

  // Our own click check. The globe library treats even a 1-pixel wobble of a mouse
  // or touchpad as a drag and ignores the click, so we count a press and release
  // that moved less than 6 pixels as a click on the country under the pointer.
  const hoveredRef = useRef<string | null>(null);
  const pressedAt = useRef<{ x: number; y: number } | null>(null);
  const lastPick = useRef({ code: "", time: 0 });
  function pick(code: string) {
    const now = Date.now();
    if (lastPick.current.code === code && now - lastPick.current.time < 700) return; // same click seen twice
    lastPick.current = { code, time: now };
    onSelect(code);
  }

  // Load the country shapes once.
  useEffect(() => {
    fetch(`${import.meta.env.BASE_URL}world.geojson`).then((r) => r.json()).then((d) => setFeatures(d.features));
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

  // Turn slowly when nobody is touching it. Stop while the user drags.
  useEffect(() => {
    const controls = globeRef.current?.controls();
    if (!controls) return;
    // Also stop while the pointer is over a country, so it doesn't slide away from under it.
    controls.autoRotate = !selected && !hovered;
    controls.autoRotateSpeed = 0.35;
  }, [selected, hovered, features]);

  // On small screens the camera sits further back, so the whole globe fits.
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

  const colourOf = useMemo(
    () => (f: Feature) => {
      const band = countries.get(f.properties.iso2)?.band ?? "Not enough data";
      return band === "Not enough data" ? GLOBE_NO_DATA : BAND_COLORS[band];
    },
    [countries],
  );

  return (
    <div
      className="globe-box"
      ref={boxRef}
      onPointerDown={(e) => { pressedAt.current = { x: e.clientX, y: e.clientY }; }}
      onPointerUp={(e) => {
        const start = pressedAt.current;
        pressedAt.current = null;
        if (start && Math.hypot(e.clientX - start.x, e.clientY - start.y) < 6 && hoveredRef.current) {
          pick(hoveredRef.current);
        }
      }}
    >
      <GlobeGL
        ref={globeRef}
        width={size.width}
        height={size.height}
        backgroundColor="rgba(0,0,0,0)"
        globeMaterial={oceanMaterial}
        showAtmosphere
        atmosphereColor="#5b8def"
        atmosphereAltitude={0.2}
        polygonsData={features}
        polygonCapColor={(f) => colourOf(f as Feature)}
        polygonSideColor={() => "rgba(10, 16, 26, 0.6)"}
        polygonStrokeColor={() => "rgba(15, 22, 34, 0.85)"}
        // Lift the hovered and selected country a little so it stands out.
        polygonAltitude={(f) => {
          const code = (f as Feature).properties.iso2;
          return code === selected ? 0.05 : code === hovered ? 0.025 : 0.008;
        }}
        polygonsTransitionDuration={250}
        polygonLabel={(f) => {
          const c = countries.get((f as Feature).properties.iso2);
          if (!c) return "";
          const score = c.score === null ? "Not enough data" : `<b>${c.score}</b> ${c.band}`;
          return `<div class="globe-tip"><div class="globe-tip-name"><span class="fi fi-${c.flag}"></span> ${c.name}</div>`
            + `<div class="globe-tip-score"><span class="level-dot" style="background:${BAND_COLORS[c.band]}"></span>${score}</div></div>`;
        }}
        onPolygonHover={(f) => {
          const code = f ? (f as Feature).properties.iso2 : null;
          hoveredRef.current = code;
          setHovered(code);
        }}
        onPolygonClick={(f) => pick((f as Feature).properties.iso2)}
        ringsData={rings}
        ringLat="lat"
        ringLng="lng"
        ringColor={() => (t: number) => `rgba(255, 190, 120, ${0.9 * (1 - t)})`}
        ringMaxRadius={(r) => 2 + (r as { rating: number }).rating}
        ringPropagationSpeed={1.5}
        ringRepeatPeriod={1600}
      />
    </div>
  );
}
