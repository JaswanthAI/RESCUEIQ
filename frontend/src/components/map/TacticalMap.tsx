import { useEffect, useMemo, useRef, useState } from "react";
import { Map as MapLibreMap, NavigationControl, type GeoJSONSource } from "maplibre-gl";
import { Building2, LifeBuoy, MapPin, Route, Waves, AlertTriangle } from "lucide-react";
import { Card } from "../ui/Primitives";

interface TacticalMapProps {
  centerLat: number;
  centerLon: number;
  featureCollection?: GeoJSON.FeatureCollection | null;
  routes?: Array<{
    id: string;
    destination_label: string;
    destination_type: string;
    distance_km: number | null;
    estimated_travel_minutes: number | null;
    route_geojson: GeoJSON.Geometry | null;
    operationally_accessible: boolean;
    verification_status: string;
  }>;
}

export function TacticalMap({ centerLat, centerLon, featureCollection, routes = [] }: TacticalMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const [selectedFeatureId, setSelectedFeatureId] = useState<string | null>(null);

  const combinedFeatures = useMemo(() => {
    const base = featureCollection?.features ? [...featureCollection.features] : [];
    for (const r of routes) {
      if (r.route_geojson) {
        base.push({
          type: "Feature",
          id: r.id,
          geometry: r.route_geojson,
          properties: {
            feature_type: "candidate_route",
            name: r.destination_label,
            distance_km: r.distance_km,
            operationally_accessible: r.operationally_accessible,
            verification_status: r.verification_status,
          },
        });
      }
    }
    return {
      type: "FeatureCollection" as const,
      features: base,
    };
  }, [featureCollection, routes]);

  useEffect(() => {
    if (!containerRef.current) return;

    const map = new MapLibreMap({
      container: containerRef.current,
      style: {
        version: 8,
        sources: {
          osm: {
            type: "raster",
            tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
            tileSize: 256,
            attribution: "OpenStreetMap contributors",
          },
        },
        layers: [
          {
            id: "osm-base",
            type: "raster",
            source: "osm",
          },
        ],
      },
      center: [centerLon, centerLat],
      zoom: 12.5,
      attributionControl: { compact: true },
    });

    map.addControl(new NavigationControl(), "top-right");

    map.on("load", () => {
      map.addSource("rescueiq-intel", {
        type: "geojson",
        data: combinedFeatures,
      });

      map.addLayer({
        id: "flood-fill",
        type: "fill",
        source: "rescueiq-intel",
        filter: ["==", ["get", "feature_type"], "flood_boundary"],
        paint: {
          "fill-color": "#0ea5e9",
          "fill-opacity": 0.32,
        },
      });

      map.addLayer({
        id: "flood-outline",
        type: "line",
        source: "rescueiq-intel",
        filter: ["==", ["get", "feature_type"], "flood_boundary"],
        paint: {
          "line-color": "#0284c7",
          "line-width": 2,
        },
      });

      map.addLayer({
        id: "candidate-routes",
        type: "line",
        source: "rescueiq-intel",
        filter: ["==", ["get", "feature_type"], "candidate_route"],
        paint: {
          "line-color": "#f59e0b",
          "line-width": 3,
          "line-dasharray": [2, 1.5],
        },
      });

      map.addLayer({
        id: "roads-exposed",
        type: "line",
        source: "rescueiq-intel",
        filter: ["==", ["get", "feature_type"], "road"],
        paint: {
          "line-color": "#64748b",
          "line-width": 2.5,
        },
      });

      map.addLayer({
        id: "point-markers",
        type: "circle",
        source: "rescueiq-intel",
        filter: ["==", ["geometry-type"], "Point"],
        paint: {
          "circle-radius": 7,
          "circle-stroke-width": 2,
          "circle-stroke-color": "#ffffff",
          "circle-color": [
            "match",
            ["get", "feature_type"],
            "survivor_candidate",
            "#dc2626",
            "damage_assessment",
            "#d97706",
            "hospital",
            "#10b981",
            "shelter",
            "#2563eb",
            "#64748b",
          ],
        },
      });
    });

    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, [centerLat, centerLon]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const src = map.getSource("rescueiq-intel") as GeoJSONSource | undefined;
    if (src) {
      src.setData(combinedFeatures);
    }
  }, [combinedFeatures]);

  const focusCoordinate = (geom: GeoJSON.Geometry, id: string) => {
    setSelectedFeatureId(id);
    if (!mapRef.current) return;
    if (geom.type === "Point") {
      mapRef.current.flyTo({ center: [geom.coordinates[0], geom.coordinates[1]], zoom: 14.5 });
    }
  };

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
      <Card className="lg:col-span-8 p-2">
        <div
          ref={containerRef}
          className="h-[420px] w-full rounded bg-slate-900"
          role="region"
          aria-label="Interactive geospatial disaster intelligence map"
        />
        <div className="mt-2 flex flex-wrap items-center gap-4 px-2 text-xs text-[var(--color-muted-foreground)]">
          <span className="inline-flex items-center gap-1">
            <MapPin className="h-3.5 w-3.5 text-red-500" aria-hidden="true" /> Potential Survivor
          </span>
          <span className="inline-flex items-center gap-1">
            <AlertTriangle className="h-3.5 w-3.5 text-amber-500" aria-hidden="true" /> Damage Indicator
          </span>
          <span className="inline-flex items-center gap-1">
            <Waves className="h-3.5 w-3.5 text-sky-500" aria-hidden="true" /> Flood Polygon
          </span>
          <span className="inline-flex items-center gap-1">
            <Building2 className="h-3.5 w-3.5 text-emerald-500" aria-hidden="true" /> Hospital
          </span>
          <span className="inline-flex items-center gap-1">
            <LifeBuoy className="h-3.5 w-3.5 text-blue-500" aria-hidden="true" /> Shelter
          </span>
          <span className="inline-flex items-center gap-1">
            <Route className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" /> Candidate Route
          </span>
        </div>
      </Card>

      <Card className="lg:col-span-4 max-h-[470px] overflow-y-auto">
        <h2 className="font-mono-tech mb-2 text-sm font-semibold">
          Accessible Spatial Feature Directory ({combinedFeatures.features.length})
        </h2>
        <p className="mb-3 text-xs text-[var(--color-muted-foreground)]">
          Keyboard-accessible list synchronized with map coordinates.
        </p>
        <ul className="space-y-2" aria-label="Map geospatial features list">
          {combinedFeatures.features.map((feat, idx) => {
            const props = (feat.properties || {}) as Record<string, unknown>;
            const fid = String(feat.id || idx);
            const ftype = String(props.feature_type || "feature");
            const label = String(props.name || props.label || props.damage_category || fid);
            return (
              <li key={fid}>
                <button
                  type="button"
                  onClick={() => feat.geometry && focusCoordinate(feat.geometry, fid)}
                  className={`w-full rounded border p-2 text-left text-xs transition-colors ${
                    selectedFeatureId === fid
                      ? "border-[var(--color-primary)] bg-[var(--color-muted)]"
                      : "border-[var(--color-border)] hover:bg-[var(--color-muted)]/60"
                  }`}
                >
                  <div className="font-mono-tech font-semibold text-[var(--color-foreground)]">
                    {label}
                  </div>
                  <div className="mt-0.5 text-[var(--color-muted-foreground)]">
                    Type: {ftype.replace(/_/g, " ")}
                    {props.distance_km !== undefined ? ` • ${String(props.distance_km)} km` : ""}
                    {props.verification_status ? ` • ${String(props.verification_status)}` : ""}
                  </div>
                </button>
              </li>
            );
          })}
        </ul>
      </Card>
    </div>
  );
}
