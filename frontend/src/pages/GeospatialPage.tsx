import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { apiRequest } from "../lib/api";
import type { GeoIntelligencePayload, IncidentItem, RouteAssessmentItem } from "../types/rescueiq";
import { TacticalMap } from "../components/map/TacticalMap";
import { Card, SectionHeader, StatCard } from "../components/ui/Primitives";

export function GeospatialPage({
  incident,
}: {
  incident: IncidentItem | undefined;
}) {
  const incidentId = incident?.id || "";
  const [px, setPx] = useState("960");
  const [py, setPy] = useState("540");
  const [alt, setAlt] = useState("75");

  const { data: geo } = useQuery({
    queryKey: ["geointel", incidentId],
    queryFn: () => apiRequest<GeoIntelligencePayload>(`/incidents/${incidentId}/geointelligence`),
    enabled: Boolean(incidentId),
  });

  const { data: routes = [] } = useQuery({
    queryKey: ["routes", incidentId],
    queryFn: () => apiRequest<RouteAssessmentItem[]>(`/incidents/${incidentId}/routes`),
    enabled: Boolean(incidentId),
  });

  const georefMut = useMutation({
    mutationFn: () =>
      apiRequest<Record<string, unknown>>("/georeference/project", {
        method: "POST",
        body: JSON.stringify({
          incident_id: incidentId,
          pixel_x: Number(px),
          pixel_y: Number(py),
          gnss_lat: incident?.center_lat ?? 29.7604,
          gnss_lon: incident?.center_lon ?? -95.3698,
          altitude_m: Number(alt),
          roll_deg: 0,
          pitch_deg: -88,
          yaw_deg: 0,
        }),
      }),
  });

  return (
    <div className="space-y-4">
      <SectionHeader
        title="Geospatial Intelligence & Camera Georeferencing"
        subtitle="Projected UTM spatial intersections, PostGIS/GeoPandas facility analysis, and pinhole camera ground projection."
      />

      {geo && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard label="Projected CRS" value={geo.projected_crs} hint="Metric UTM computation" />
          <StatCard label="Exposed Roads" value={geo.exposed_roads_count} tone="warning" />
          <StatCard label="Exposed Buildings" value={geo.exposed_buildings_count} tone="warning" />
          <StatCard
            label="Mean Location Uncertainty"
            value={geo.mean_location_uncertainty_m ? `±${geo.mean_location_uncertainty_m} m` : "N/A"}
          />
        </div>
      )}

      <TacticalMap
        centerLat={incident?.center_lat ?? 29.7604}
        centerLon={incident?.center_lon ?? -95.3698}
        featureCollection={geo?.geojson_feature_collection}
        routes={routes}
      />

      <Card>
        <h2 className="font-mono-tech mb-2 text-sm font-semibold">
          Pinhole Camera Pixel-to-Ground Projection Tester
        </h2>
        <form
          onSubmit={(e: React.FormEvent) => {
            e.preventDefault();
            georefMut.mutate();
          }}
          className="flex flex-wrap items-end gap-3"
        >
          <div>
            <label htmlFor="geo-px" className="mb-1 block text-xs">
              Pixel X
            </label>
            <input
              id="geo-px"
              value={px}
              onChange={(e) => setPx(e.target.value)}
              className="w-24 rounded border border-[var(--color-border)] bg-[var(--color-background)] px-2 py-1 text-xs"
            />
          </div>
          <div>
            <label htmlFor="geo-py" className="mb-1 block text-xs">
              Pixel Y
            </label>
            <input
              id="geo-py"
              value={py}
              onChange={(e) => setPy(e.target.value)}
              className="w-24 rounded border border-[var(--color-border)] bg-[var(--color-background)] px-2 py-1 text-xs"
            />
          </div>
          <div>
            <label htmlFor="geo-alt" className="mb-1 block text-xs">
              Altitude AGL (m)
            </label>
            <input
              id="geo-alt"
              value={alt}
              onChange={(e) => setAlt(e.target.value)}
              className="w-24 rounded border border-[var(--color-border)] bg-[var(--color-background)] px-2 py-1 text-xs"
            />
          </div>
          <button
            type="submit"
            className="rounded bg-[var(--color-primary)] px-3 py-1.5 text-xs font-semibold text-white"
          >
            Project to WGS84 / UTM
          </button>
        </form>
        {georefMut.data && (
          <pre className="font-mono-tech mt-3 overflow-x-auto rounded bg-[var(--color-muted)] p-3 text-[11px]">
            {JSON.stringify(georefMut.data, null, 2)}
          </pre>
        )}
      </Card>
    </div>
  );
}
