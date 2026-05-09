import { useEffect, useMemo, useState } from "react";
import { Uploader } from "./components/Uploader";
import { ControlsPanel, HeatmapControls } from "./components/ControlsPanel";
import { HeatmapCanvas } from "./components/HeatmapCanvas";
import {
  createDemoJob,
  getJobResult,
  JobStatus,
  pollJob,
  ProcessingResult,
  uploadVideo,
} from "./lib/api";

const DEFAULT_CONTROLS: HeatmapControls = {
  radius: 38,
  intensity: 1.0,
  opacity: 0.78,
  minDurationFrames: 10,
};

export function App() {
  const [status, setStatus] = useState<JobStatus | null>(null);
  const [result, setResult] = useState<ProcessingResult | null>(null);
  const [controls, setControls] = useState<HeatmapControls>(DEFAULT_CONTROLS);
  const [error, setError] = useState<string | null>(null);
  const busy = status?.state === "pending" || status?.state === "running";

  async function runJob(jobP: Promise<JobStatus>) {
    setError(null);
    setResult(null);
    try {
      const initial = await jobP;
      setStatus(initial);
      const final = await pollJob(initial.job_id, setStatus);
      if (final.state === "error") {
        setError(final.message);
        return;
      }
      const r = await getJobResult(final.job_id);
      setResult(r);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  const handleUpload = (f: File) => runJob(uploadVideo(f));
  const handleDemo = () => runJob(createDemoJob());

  const stats = useMemo(() => {
    if (!result) return null;
    const totalPts = result.tracks.reduce((a, t) => a + t.points.length, 0);
    const avgDur =
      result.tracks.length === 0
        ? 0
        : result.tracks.reduce(
            (a, t) =>
              a +
              (t.points.length > 0
                ? t.points[t.points.length - 1].frame - t.points[0].frame + 1
                : 0),
            0
          ) / result.tracks.length;
    return {
      tracks: result.tracks.length,
      totalPts,
      avgDur: Math.round(avgDur),
      duration: (result.frame_count / (result.fps || 1)).toFixed(1),
    };
  }, [result]);

  useEffect(() => {
    document.title = result ? "Heatmap · ready" : "Store Heatmap";
  }, [result]);

  return (
    <div className="app">
      <aside className="sidebar">
        <h1>Store Heatmap</h1>
        <div className="subtitle">YOLOv8 + ByteTrack · interactive heatmap</div>

        <Uploader onPick={handleUpload} onDemo={handleDemo} disabled={busy} />

        {status && (
          <div
            className={`status ${
              status.state === "error" ? "error" : status.state === "done" ? "done" : ""
            }`}
          >
            <div>
              <strong>{status.state}</strong> — {status.message}
            </div>
            <div className="bar">
              <div style={{ width: `${Math.round(status.progress * 100)}%` }} />
            </div>
          </div>
        )}
        {error && <div className="status error">Error: {error}</div>}

        {stats && (
          <div className="section">
            <h2>Result</h2>
            <div className="stats">
              <div className="stat">
                <div className="k">Tracks</div>
                <div className="v">{stats.tracks}</div>
              </div>
              <div className="stat">
                <div className="k">Points</div>
                <div className="v">{stats.totalPts.toLocaleString()}</div>
              </div>
              <div className="stat">
                <div className="k">Avg duration</div>
                <div className="v">{stats.avgDur}f</div>
              </div>
              <div className="stat">
                <div className="k">Video length</div>
                <div className="v">{stats.duration}s</div>
              </div>
            </div>
          </div>
        )}

        <ControlsPanel
          value={controls}
          onChange={setControls}
          onReset={() => setControls(DEFAULT_CONTROLS)}
          disabled={!result}
        />
      </aside>

      <main className="main">
        {result ? (
          <HeatmapCanvas result={result} controls={controls} />
        ) : (
          <div className="empty">
            <p>
              Upload a store video, or load the demo dataset to explore the heatmap.
            </p>
            <p style={{ fontSize: 12, marginTop: 20 }}>
              Sliders (intensity, sensitivity, opacity, min track duration) update
              the heatmap in real time — no reprocessing required.
            </p>
          </div>
        )}
      </main>
    </div>
  );
}
