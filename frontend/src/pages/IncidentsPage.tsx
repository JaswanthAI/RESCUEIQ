import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, UploadCloud } from "lucide-react";
import { apiRequest, uploadEvidenceWithProgress } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import type { EvidenceItem, IncidentItem } from "../types/rescueiq";
import { Card, SectionHeader, SeverityBadge } from "../components/ui/Primitives";

export function IncidentsPage({
  selectedIncidentId,
  onSelectIncident,
}: {
  selectedIncidentId: string;
  onSelectIncident: (id: string) => void;
}) {
  const qc = useQueryClient();
  const { hasPermission } = useAuth();
  const [title, setTitle] = useState("");
  const [disasterType, setDisasterType] = useState("urban_flood");
  const [severity, setSeverity] = useState("Critical");
  const [lat, setLat] = useState("29.7604");
  const [lon, setLon] = useState("-95.3698");
  const [description, setDescription] = useState("");

  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);
  const [gnssLat, setGnssLat] = useState("29.7609");
  const [gnssLon, setGnssLon] = useState("-95.3702");
  const [altitudeM, setAltitudeM] = useState("65");
  const [isThermal, setIsThermal] = useState(false);

  const incidentsQuery = useQuery({
    queryKey: ["incidents"],
    queryFn: () => apiRequest<IncidentItem[]>("/incidents"),
  });

  const evidenceQuery = useQuery({
    queryKey: ["evidence", selectedIncidentId],
    queryFn: () => apiRequest<EvidenceItem[]>(`/incidents/${selectedIncidentId}/evidence`),
    enabled: Boolean(selectedIncidentId),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest<IncidentItem>("/incidents", {
        method: "POST",
        body: JSON.stringify({
          title,
          disaster_type: disasterType,
          severity,
          description,
          center_lat: lat ? Number(lat) : null,
          center_lon: lon ? Number(lon) : null,
        }),
      }),
    onSuccess: (created) => {
      setTitle("");
      setDescription("");
      onSelectIncident(created.id);
      void qc.invalidateQueries({ queryKey: ["incidents"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });

  const handleFiles = async (files: FileList | null) => {
    if (!files || !files.length || !selectedIncidentId) return;
    const file = files[0];
    const fd = new FormData();
    fd.append("file", file);
    if (gnssLat) fd.append("gnss_lat", gnssLat);
    if (gnssLon) fd.append("gnss_lon", gnssLon);
    if (altitudeM) fd.append("altitude_m", altitudeM);
    fd.append("is_thermal", String(isThermal));
    fd.append("process_sync", "true");

    setUploadProgress(0);
    setUploadMsg(null);
    try {
      await uploadEvidenceWithProgress(selectedIncidentId, fd, setUploadProgress);
      setUploadMsg(`Ingested and processed '${file.name}' successfully.`);
      void qc.invalidateQueries({ queryKey: ["evidence", selectedIncidentId] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    } catch (err) {
      setUploadMsg(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploadProgress(null);
    }
  };

  return (
    <div className="space-y-4">
      <SectionHeader
        title="Incident Management & Multi-Source Ingestion"
        subtitle="Create incidents, preserve original UAV/thermal/GeoJSON/CSV/shapefile evidence, and inspect extracted metadata."
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {hasPermission("incidents:write") && (
          <Card className="lg:col-span-5">
            <h2 className="font-mono-tech mb-3 text-sm font-semibold">Create New Incident</h2>
            <form
              onSubmit={(e: React.FormEvent) => {
                e.preventDefault();
                createMutation.mutate();
              }}
              className="space-y-3"
            >
              <div>
                <label htmlFor="inc-title" className="mb-1 block text-xs font-medium">
                  Incident Title
                </label>
                <input
                  id="inc-title"
                  required
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g. River Basin Flash Flood Sector 7"
                  className="w-full rounded border border-[var(--color-border)] bg-[var(--color-background)] px-2.5 py-1.5 text-sm"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="inc-type" className="mb-1 block text-xs font-medium">
                    Disaster Type
                  </label>
                  <select
                    id="inc-type"
                    value={disasterType}
                    onChange={(e) => setDisasterType(e.target.value)}
                    className="w-full rounded border border-[var(--color-border)] bg-[var(--color-background)] px-2 py-1.5 text-sm"
                  >
                    <option value="urban_flood">Urban Flood</option>
                    <option value="cyclone">Cyclone / Storm Surge</option>
                    <option value="earthquake">Earthquake</option>
                    <option value="landslide">Landslide</option>
                    <option value="wildfire">Wildfire</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="inc-sev" className="mb-1 block text-xs font-medium">
                    Severity
                  </label>
                  <select
                    id="inc-sev"
                    value={severity}
                    onChange={(e) => setSeverity(e.target.value)}
                    className="w-full rounded border border-[var(--color-border)] bg-[var(--color-background)] px-2 py-1.5 text-sm"
                  >
                    <option value="Critical">Critical</option>
                    <option value="High">High</option>
                    <option value="Moderate">Moderate</option>
                    <option value="Low">Low</option>
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="inc-lat" className="mb-1 block text-xs font-medium">
                    Center Latitude
                  </label>
                  <input
                    id="inc-lat"
                    value={lat}
                    onChange={(e) => setLat(e.target.value)}
                    className="w-full rounded border border-[var(--color-border)] bg-[var(--color-background)] px-2.5 py-1.5 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="inc-lon" className="mb-1 block text-xs font-medium">
                    Center Longitude
                  </label>
                  <input
                    id="inc-lon"
                    value={lon}
                    onChange={(e) => setLon(e.target.value)}
                    className="w-full rounded border border-[var(--color-border)] bg-[var(--color-background)] px-2.5 py-1.5 text-sm"
                  />
                </div>
              </div>
              <div>
                <label htmlFor="inc-desc" className="mb-1 block text-xs font-medium">
                  Operational Notes
                </label>
                <textarea
                  id="inc-desc"
                  rows={2}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="w-full rounded border border-[var(--color-border)] bg-[var(--color-background)] px-2.5 py-1.5 text-sm"
                />
              </div>
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="inline-flex items-center gap-1.5 rounded bg-[var(--color-primary)] px-3 py-2 text-xs font-semibold text-white"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                {createMutation.isPending ? "Creating..." : "Create Incident"}
              </button>
            </form>
          </Card>
        )}

        {hasPermission("evidence:upload") && (
          <Card className="lg:col-span-7">
            <h2 className="font-mono-tech mb-2 text-sm font-semibold">
              Multi-Source Evidence Ingestion (Selected: {selectedIncidentId})
            </h2>
            <p className="mb-3 text-xs text-[var(--color-muted-foreground)]">
              Supports UAV images (PNG/JPG/TIFF), UAV video (MP4/MOV/AVI/WEBM), GeoJSON, CSV, and Shapefile ZIPs. Magic-byte and MIME signatures are validated server-side.
            </p>
            <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
              <div>
                <label htmlFor="ev-lat" className="mb-1 block text-[11px] font-medium">
                  GNSS Lat
                </label>
                <input
                  id="ev-lat"
                  value={gnssLat}
                  onChange={(e) => setGnssLat(e.target.value)}
                  className="w-full rounded border border-[var(--color-border)] bg-[var(--color-background)] px-2 py-1 text-xs"
                />
              </div>
              <div>
                <label htmlFor="ev-lon" className="mb-1 block text-[11px] font-medium">
                  GNSS Lon
                </label>
                <input
                  id="ev-lon"
                  value={gnssLon}
                  onChange={(e) => setGnssLon(e.target.value)}
                  className="w-full rounded border border-[var(--color-border)] bg-[var(--color-background)] px-2 py-1 text-xs"
                />
              </div>
              <div>
                <label htmlFor="ev-alt" className="mb-1 block text-[11px] font-medium">
                  Drone Altitude (m)
                </label>
                <input
                  id="ev-alt"
                  value={altitudeM}
                  onChange={(e) => setAltitudeM(e.target.value)}
                  className="w-full rounded border border-[var(--color-border)] bg-[var(--color-background)] px-2 py-1 text-xs"
                />
              </div>
              <label className="mt-5 flex items-center gap-2 text-xs">
                <input
                  type="checkbox"
                  checked={isThermal}
                  onChange={(e) => setIsThermal(e.target.checked)}
                />
                Thermal Sensor
              </label>
            </div>

            <div
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                void handleFiles(e.dataTransfer.files);
              }}
              className="flex flex-col items-center justify-center rounded-lg border-2 border-dashed border-[var(--color-border)] bg-[var(--color-muted)]/30 p-6 text-center"
            >
              <UploadCloud className="h-8 w-8 text-[var(--color-secondary)]" aria-hidden="true" />
              <p className="mt-2 text-xs font-medium">
                Drag and drop disaster media or geospatial file here, or select from disk
              </p>
              <input
                type="file"
                aria-label="Upload disaster evidence file"
                onChange={(e) => void handleFiles(e.target.files)}
                className="mt-3 text-xs"
              />
              {uploadProgress !== null && (
                <div className="mt-3 w-full max-w-xs">
                  <div className="text-xs font-mono-tech">Uploading: {uploadProgress}%</div>
                </div>
              )}
              {uploadMsg && (
                <div role="status" className="mt-2 text-xs font-medium text-[var(--color-primary)]">
                  {uploadMsg}
                </div>
              )}
            </div>
          </Card>
        )}
      </div>

      {/* Incidents Table */}
      <Card>
        <h2 className="font-mono-tech mb-3 text-sm font-semibold">Registered Incidents</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[var(--color-border)] text-[var(--color-muted-foreground)]">
              <tr>
                <th className="py-2 pr-3">Title</th>
                <th className="py-2 pr-3">Type</th>
                <th className="py-2 pr-3">Severity</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 pr-3">Coordinates</th>
                <th className="py-2">Action</th>
              </tr>
            </thead>
            <tbody>
              {(incidentsQuery.data || []).map((inc) => (
                <tr key={inc.id} className="border-b border-[var(--color-border)]/50">
                  <td className="py-2 pr-3 font-medium">
                    {inc.title}
                    {inc.is_demonstration && (
                      <span className="ml-2 rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] text-amber-700 dark:text-amber-300">
                        DEMO
                      </span>
                    )}
                  </td>
                  <td className="py-2 pr-3">{inc.disaster_type}</td>
                  <td className="py-2 pr-3">
                    <SeverityBadge severity={inc.severity} />
                  </td>
                  <td className="py-2 pr-3 uppercase">{inc.status}</td>
                  <td className="font-mono-tech py-2 pr-3">
                    {inc.center_lat !== null && inc.center_lon !== null
                      ? `${inc.center_lat.toFixed(4)}, ${inc.center_lon.toFixed(4)}`
                      : "N/A"}
                  </td>
                  <td className="py-2">
                    <button
                      type="button"
                      onClick={() => onSelectIncident(inc.id)}
                      className="rounded border border-[var(--color-border)] px-2 py-1 text-xs hover:bg-[var(--color-muted)]"
                    >
                      {selectedIncidentId === inc.id ? "Selected" : "Select"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Evidence Records */}
      <Card>
        <h2 className="font-mono-tech mb-3 text-sm font-semibold">
          Preserved Evidence Files ({evidenceQuery.data?.length || 0})
        </h2>
        <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
          {(evidenceQuery.data || []).map((ev) => (
            <div key={ev.id} className="rounded border border-[var(--color-border)] p-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-mono-tech font-semibold">{ev.filename}</span>
                <span className="rounded bg-[var(--color-muted)] px-1.5 py-0.5 uppercase">
                  {ev.media_type}
                </span>
              </div>
              <div className="font-mono-tech mt-1 text-[11px] text-[var(--color-muted-foreground)]">
                SHA-256: {ev.sha256.slice(0, 20)}... • {(ev.size_bytes / 1024).toFixed(1)} KB
              </div>
              <div className="mt-1 text-[11px] text-[var(--color-muted-foreground)]">
                GNSS: {ev.gnss_lat ?? "N/A"}, {ev.gnss_lon ?? "N/A"} • Alt: {ev.altitude_m ?? "N/A"} m
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
