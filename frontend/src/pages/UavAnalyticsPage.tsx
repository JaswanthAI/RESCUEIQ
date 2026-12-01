import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Play, Video } from "lucide-react";
import { apiRequest, downloadAuthenticatedFile } from "../lib/api";
import type { EvidenceItem } from "../types/rescueiq";
import { Card, SectionHeader } from "../components/ui/Primitives";

export function UavAnalyticsPage({ incidentId }: { incidentId: string }) {
  const qc = useQueryClient();
  const [sampleFps, setSampleFps] = useState("2");
  const [maxFrames, setMaxFrames] = useState("300");

  const { data: evidences = [] } = useQuery({
    queryKey: ["evidence", incidentId],
    queryFn: () => apiRequest<EvidenceItem[]>(`/incidents/${incidentId}/evidence`),
    enabled: Boolean(incidentId),
  });

  const { data: tracks = [] } = useQuery({
    queryKey: ["tracks", incidentId],
    queryFn: () =>
      apiRequest<
        Array<{
          id: string;
          tracking_id: string;
          first_frame: number;
          last_frame: number;
          first_timestamp_sec: number;
          last_timestamp_sec: number;
          frame_observations: number;
          mean_confidence: number;
        }>
      >(`/incidents/${incidentId}/tracks`),
    enabled: Boolean(incidentId),
  });

  const runCv = useMutation({
    mutationFn: (evidenceId: string) =>
      apiRequest(
        `/incidents/${incidentId}/uav/${evidenceId}/analyze?sample_fps=${sampleFps}&max_frames=${maxFrames}`,
        { method: "POST" },
      ),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["evidence", incidentId] });
      void qc.invalidateQueries({ queryKey: ["tracks", incidentId] });
      void qc.invalidateQueries({ queryKey: ["survivors", incidentId] });
    },
  });

  const uavItems = evidences.filter((e) =>
    ["uav_video", "uav_image", "thermal_image"].includes(e.media_type),
  );

  return (
    <div className="space-y-4">
      <SectionHeader
        title="UAV Video & Imagery Analytics"
        subtitle="Configurable frame sampling, YOLO + OpenCV detection, ByteTrack tracking ID overlays, and downloadable annotated MP4 export."
        actions={
          <div className="flex items-center gap-2 text-xs">
            <label htmlFor="uav-fps" className="font-medium">
              Sample FPS
            </label>
            <input
              id="uav-fps"
              value={sampleFps}
              onChange={(e) => setSampleFps(e.target.value)}
              className="w-16 rounded border border-[var(--color-border)] bg-[var(--color-background)] px-2 py-1"
            />
            <label htmlFor="uav-max" className="font-medium">
              Max Frames
            </label>
            <input
              id="uav-max"
              value={maxFrames}
              onChange={(e) => setMaxFrames(e.target.value)}
              className="w-20 rounded border border-[var(--color-border)] bg-[var(--color-background)] px-2 py-1"
            />
          </div>
        }
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {uavItems.map((ev) => {
          const outName = ev.processed_path
            ? ev.processed_path.replace(/\\/g, "/").split("/").pop()
            : null;
          return (
            <Card key={ev.id} className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Video className="h-4 w-4 text-[var(--color-secondary)]" aria-hidden="true" />
                  <span className="font-mono-tech text-sm font-semibold">{ev.filename}</span>
                </div>
                <span className="rounded bg-[var(--color-muted)] px-2 py-0.5 text-xs uppercase">
                  {ev.media_type}
                </span>
              </div>

              <div className="font-mono-tech text-xs text-[var(--color-muted-foreground)]">
                Metadata: {JSON.stringify(ev.extracted_metadata).slice(0, 180)}
              </div>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => runCv.mutate(ev.id)}
                  disabled={runCv.isPending}
                  className="inline-flex items-center gap-1.5 rounded bg-[var(--color-primary)] px-3 py-1.5 text-xs font-semibold text-white"
                >
                  <Play className="h-3.5 w-3.5" aria-hidden="true" />
                  {runCv.isPending ? "Processing..." : "Run Detection & Tracking"}
                </button>
                {outName && (
                  <button
                    type="button"
                    onClick={() =>
                      void downloadAuthenticatedFile(`/media/processed/${outName}`, outName)
                    }
                    className="inline-flex items-center gap-1.5 rounded border border-[var(--color-border)] px-3 py-1.5 text-xs font-semibold hover:bg-[var(--color-muted)]"
                  >
                    <Download className="h-3.5 w-3.5" aria-hidden="true" />
                    Download Annotated Media
                  </button>
                )}
              </div>
            </Card>
          );
        })}
      </div>

      <Card>
        <h2 className="font-mono-tech mb-2 text-sm font-semibold">
          ByteTrack Multi-Object Tracking Summary ({tracks.length} unique tracks)
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[var(--color-border)] text-[var(--color-muted-foreground)]">
              <tr>
                <th className="py-2 pr-3">Tracking ID</th>
                <th className="py-2 pr-3">Frames</th>
                <th className="py-2 pr-3">Time Span</th>
                <th className="py-2 pr-3">Observations</th>
                <th className="py-2">Mean Confidence</th>
              </tr>
            </thead>
            <tbody>
              {tracks.map((tr) => (
                <tr key={tr.id} className="border-b border-[var(--color-border)]/40">
                  <td className="font-mono-tech py-2 pr-3 font-semibold">{tr.tracking_id}</td>
                  <td className="py-2 pr-3">
                    {tr.first_frame} → {tr.last_frame}
                  </td>
                  <td className="py-2 pr-3">
                    {tr.first_timestamp_sec}s → {tr.last_timestamp_sec}s
                  </td>
                  <td className="py-2 pr-3">{tr.frame_observations}</td>
                  <td className="font-mono-tech py-2">{(tr.mean_confidence * 100).toFixed(1)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
