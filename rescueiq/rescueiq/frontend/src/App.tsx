import { useEffect, useState } from "react";

const API = import.meta.env.VITE_API_URL ?? "http://localhost:8080";
type Det = { id: string; confidence: number; lat: number | null; lon: number | null; verification: string };
type Inc = { id: string; name: string };

export default function App() {
  const [key, setKey] = useState("");
  const [incs, setIncs] = useState<Inc[]>([]);
  const [sel, setSel] = useState<string>("");
  const [dets, setDets] = useState<Det[]>([]);
  const [analysis, setAnalysis] = useState<any>(null);
  const [err, setErr] = useState("");
  const call = async (p: string, init: RequestInit = {}) => {
    const r = await fetch(API + p, { ...init, headers: { "X-API-Key": key, "Content-Type": "application/json" } });
    if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
    return r.json();
  };
  const load = () => call("/api/v1/incidents").then(setIncs).catch((e) => setErr(String(e)));
  useEffect(() => { if (sel) call(`/api/v1/incidents/${sel}/detections`).then(setDets).catch((e) => setErr(String(e))); }, [sel]);

  return (
    <main style={{ fontFamily: "system-ui", maxWidth: 960, margin: "0 auto", padding: 16 }}>
      <h1>RescueIQ</h1>
      <p role="note">Potential survivor detections are unverified candidates. Human verification is required before any deployment.</p>
      <label>API key <input value={key} onChange={(e) => setKey(e.target.value)} type="password" /></label>{" "}
      <button onClick={load}>Load incidents</button>
      {err && <p role="alert">{err}</p>}
      <h2>Incidents</h2>
      <ul>{incs.map((i) => <li key={i.id}><button onClick={() => setSel(i.id)}>{i.name}</button></li>)}</ul>
      {sel && <>
        <h2>Potential survivor detections ({dets.length})</h2>
        <table><thead><tr><th>ID</th><th>Confidence</th><th>Lat/Lon</th><th>Status</th><th>Action</th></tr></thead>
          <tbody>{dets.map((d) => (<tr key={d.id}><td>{d.id}</td><td>{d.confidence.toFixed(2)}</td>
            <td>{d.lat ?? "n/a"}, {d.lon ?? "n/a"}</td><td>{d.verification}</td>
            <td>{d.verification === "unverified" && <>
              <button onClick={() => call(`/api/v1/detections/${d.id}/verify`, { method: "POST", body: JSON.stringify({ decision: "verified" }) }).then(() => call(`/api/v1/incidents/${sel}/detections`).then(setDets))}>Verify</button>
              <button onClick={() => call(`/api/v1/detections/${d.id}/verify`, { method: "POST", body: JSON.stringify({ decision: "rejected" }) }).then(() => call(`/api/v1/incidents/${sel}/detections`).then(setDets))}>Reject</button></>}</td></tr>))}
          </tbody></table>
        <button onClick={() => call(`/api/v1/incidents/${sel}/analyze`, { method: "POST" }).then(setAnalysis).catch((e) => setErr(String(e)))}>Run multi-agent analysis</button>
        {analysis && <section aria-label="Agent execution">
          <h2>Agent Intelligence</h2>
          <ul>{analysis.traces.map((t: any) => <li key={t.agent_id}>{t.agent_id}: <strong>{t.status}</strong> ({t.duration_ms.toFixed(1)} ms){t.error ? ` – ${t.error}` : ""}</li>)}</ul>
          {analysis.results.risk && <p>Risk: {analysis.results.risk.score} / 100 ({analysis.results.risk.level}) – {analysis.results.risk.explanation}</p>}
        </section>}
      </>}
    </main>
  );
}
