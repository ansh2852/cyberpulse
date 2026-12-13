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

// A plain deep-blue sea; the coloured countries sit on top of it.
const oceanMaterial = new MeshPhongMaterial({ color: "#0e1a2c", shininess: 6 });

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
    controls.autoRotate = !selected;
    controls.autoRotateSpeed = 0.35;
  }, [selected, features]);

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
    <div className="globe-box" ref={boxRef}>
      <GlobeGL
        ref={globeRef}
        width={size.width}
        height={size.height}
        backgroundColor="rgba(0,0,0,0)"
        globeMaterial={oceanMaterial}
        showAtmosphere
        atmosphereColor="#3d6fd6"
        atmosphereAltitude={0.16}
        polygonsData={features}
        polygonCapColor={(f) => colourOf(f as Feature)}
        polygonSideColor={() => "rgba(8, 12, 20, 0.7)"}
        polygonStrokeColor={() => "rgba(8, 12, 20, 0.9)"}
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
        onPolygonHover={(f) => setHovered(f ? (f as Feature).properties.iso2 : null)}
        onPolygonClick={(f) => onSelect((f as Feature).properties.iso2)}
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
