import { useMemo, useState } from "react";
import { geoNaturalEarth1, geoPath } from "d3-geo";
import { feature } from "topojson-client";
import type { Feature, FeatureCollection, Geometry } from "geojson";
import type { GeometryCollection, Topology } from "topojson-specification";
import world from "world-atlas/countries-110m.json";
import { countryName, fmtFull, fmtNum, type Rec } from "../lib/chartData";

type Country = Feature<Geometry, { name: string }>;
const topo = world as unknown as Topology<{ countries: GeometryCollection<{ name: string }> }>;
const W = 960, H = 470;
const human = (c: string) => c.replaceAll("_", " ");

/** Choropleth of one measure per country. Rows whose place isn't a country on the map are listed, never dropped silently. */
export default function WorldMap({ data, x, y }: { data: Rec[]; x: string; y: string }) {
  const { shapes, path } = useMemo(() => {
    const fc = feature(topo, topo.objects.countries) as unknown as FeatureCollection<Geometry, { name: string }>;
    const projection = geoNaturalEarth1().fitSize([W, H], fc);
    return { shapes: fc.features as Country[], path: geoPath(projection) };
  }, []);
  const { values, missing, min, max } = useMemo(() => {
    const known = new Set(shapes.map((s) => s.properties.name));
    const values = new Map<string, number>();
    const missing: string[] = [];
    for (const r of data) {
      const name = countryName(r[x], known);
      const v = Number(r[y]);
      if (!name || !Number.isFinite(v)) { missing.push(String(r[x] ?? "(none)")); continue; }
      values.set(name, (values.get(name) ?? 0) + v);
    }
    const all = [...values.values()];
    return { values, missing, min: Math.min(...all), max: Math.max(...all) };
  }, [data, shapes, x, y]);
  const [hover, setHover] = useState<string | null>(null);
  const t = (n: number) => (max === min ? 1 : (n - min) / (max - min));

  return (
    <div className="flex h-full flex-col gap-2 text-xs">
      <svg data-export viewBox={`0 0 ${W} ${H}`} className="min-h-0 w-full flex-1" role="img" aria-label={`${human(y)} by ${human(x)} on a world map`}>
        {shapes.map((s) => {
          const n = values.get(s.properties.name);
          return (
            <path key={s.properties.name} d={path(s) ?? ""} stroke="rgb(var(--surface))" strokeWidth={0.5}
              fill={n === undefined ? "rgb(var(--surface-2))" : `color-mix(in oklab, var(--seq-hi) ${Math.round(t(n) * 100)}%, var(--seq-lo))`}
              opacity={hover && hover !== s.properties.name && n !== undefined ? 0.7 : 1}
              onMouseEnter={() => setHover(s.properties.name)} onMouseLeave={() => setHover(null)}>
              <title>{`${s.properties.name}: ${n === undefined ? "no data" : fmtFull(n)}`}</title>
            </path>
          );
        })}
      </svg>
      <div className="flex flex-wrap items-center gap-3 text-muted">
        <span>{fmtNum(min)}</span>
        <span className="h-2 w-40 rounded-full" style={{ background: "linear-gradient(90deg, var(--seq-lo), var(--seq-hi))" }} aria-hidden />
        <span>{fmtNum(max)}</span>
        <span className="ml-auto text-ink">{hover ? `${hover}: ${values.has(hover) ? fmtFull(values.get(hover)) : "no data"}` : `Hover a country for its ${human(y)}`}</span>
      </div>
      {missing.length > 0 && (
        <p className="text-muted" data-testid="map-missing">Not on the map ({missing.length}): {missing.slice(0, 6).join(", ")}{missing.length > 6 ? "…" : ""}. They are in the table below.</p>
      )}
    </div>
  );
}
