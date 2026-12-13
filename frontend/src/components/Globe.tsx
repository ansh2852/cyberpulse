// The spinning 3D globe. Built with react-globe.gl, which draws on three.js (WebGL).
//
// Layers we use:
//   polygons  the country shapes, coloured by their score band
//   rings     pulsing circles where an attack was reported in the last 24 hours
import { useEffect, useMemo, useRef, useState } from "react";
import GlobeGL, { GlobeMethods } from "react-globe.gl";
import { MeshPhongMaterial } from "three";
import type { CountrySummary } from "../api";
import { BAND_COLORS } from "../colors";

// A plain deep-blue sea; the coloured countries sit on top of it.
const oceanMaterial = new MeshPhongMaterial({ color: "#10203a", shininess: 8 });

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
    fetch("/world.geojson").then((r) => r.json()).then((d) => setFeatures(d.features));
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

  // Fly to the chosen country.
  useEffect(() => {
    const c = selected && countries.get(selected);
    if (c) globeRef.current?.pointOfView({ lat: c.lat, lng: c.lng, altitude: 1.8 }, 1200);
  }, [selected, countries]);

  const colourOf = useMemo(
    () => (f: Feature) => BAND_COLORS[countries.get(f.properties.iso2)?.band ?? "Not enough data"],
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
        atmosphereColor="#6aa8ff"
        atmosphereAltitude={0.18}
        polygonsData={features}
        polygonCapColor={(f) => colourOf(f as Feature)}
        polygonSideColor={() => "rgba(20, 30, 45, 0.6)"}
        polygonStrokeColor={() => "#0b1220"}
        // Lift the hovered and selected country a little so it stands out.
        polygonAltitude={(f) => {
          const code = (f as Feature).properties.iso2;
          return code === selected ? 0.06 : code === hovered ? 0.03 : 0.01;
        }}
        polygonsTransitionDuration={250}
        polygonLabel={(f) => {
          const c = countries.get((f as Feature).properties.iso2);
          if (!c) return "";
          const score = c.score === null ? "Not enough data" : `${c.score} / 100, ${c.band}`;
          return `<div class="globe-tip"><span class="fi fi-${c.flag}"></span> <b>${c.name}</b><br/>${score}</div>`;
        }}
        onPolygonHover={(f) => setHovered(f ? (f as Feature).properties.iso2 : null)}
        onPolygonClick={(f) => onSelect((f as Feature).properties.iso2)}
        ringsData={rings}
        ringLat="lat"
        ringLng="lng"
        ringColor={() => (t: number) => `rgba(255, 220, 150, ${1 - t})`}
        ringMaxRadius={(r) => 2 + (r as { rating: number }).rating}
        ringPropagationSpeed={1.5}
        ringRepeatPeriod={1600}
      />
    </div>
  );
}
