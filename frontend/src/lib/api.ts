// API client. All calls are relative so Vite's dev proxy and CloudFront
// in production route them to the FastAPI backend transparently.

export interface TrackPoint {
  frame: number;
  t: number;
  x: number;
  y: number;
  foot_x: number;
  foot_y: number;
  w: number;
  h: number;
  conf: number;
}

export interface Track {
  track_id: number;
  points: TrackPoint[];
}

export interface ProcessingResult {
  width: number;
  height: number;
  fps: number;
  frame_count: number;
  tracks: Track[];
  reference_frame_b64: string | null;
}

export interface JobStatus {
  job_id: string;
  state: "pending" | "running" | "done" | "error";
  progress: number;
  message: string;
}

export async function createDemoJob(): Promise<JobStatus> {
  const r = await fetch("/api/jobs/demo", { method: "POST" });
  if (!r.ok) throw new Error(`demo job failed: ${r.status}`);
  return r.json();
}

export async function uploadVideo(file: File): Promise<JobStatus> {
  const fd = new FormData();
  fd.append("video", file);
  const r = await fetch("/api/jobs", { method: "POST", body: fd });
  if (!r.ok) {
    const detail = await r.text();
    throw new Error(`upload failed (${r.status}): ${detail}`);
  }
  return r.json();
}

export async function getJob(id: string): Promise<JobStatus> {
  const r = await fetch(`/api/jobs/${id}`);
  if (!r.ok) throw new Error(`job ${id} not found`);
  return r.json();
}

export async function getJobResult(id: string): Promise<ProcessingResult> {
  const r = await fetch(`/api/jobs/${id}/result`);
  if (!r.ok) throw new Error(`result ${id} not ready`);
  return r.json();
}

// Poll until terminal state (done/error).
export async function pollJob(
  id: string,
  onProgress: (s: JobStatus) => void,
  intervalMs = 800
): Promise<JobStatus> {
  while (true) {
    const s = await getJob(id);
    onProgress(s);
    if (s.state === "done" || s.state === "error") return s;
    await new Promise((r) => setTimeout(r, intervalMs));
  }
}
