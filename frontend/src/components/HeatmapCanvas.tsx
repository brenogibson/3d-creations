import { useEffect, useRef, useState } from "react";
import type { ProcessingResult } from "../lib/api";
import { renderHeatmap } from "../lib/heatmap";
import type { HeatmapControls } from "./ControlsPanel";

interface Props {
  result: ProcessingResult;
  controls: HeatmapControls;
}

export function HeatmapCanvas({ result, controls }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [stats, setStats] = useState({ points: 0, tracksUsed: 0, peak: 0 });

  useEffect(() => {
    if (!canvasRef.current) return;
    // Schedule inside requestAnimationFrame so rapid slider drags coalesce.
    let cancelled = false;
    const handle = requestAnimationFrame(() => {
      if (cancelled || !canvasRef.current) return;
      const s = renderHeatmap(canvasRef.current, result.tracks, {
        width: result.width,
        height: result.height,
        radius: controls.radius,
        intensity: controls.intensity,
        opacity: controls.opacity,
        minDurationFrames: controls.minDurationFrames,
      });
      setStats(s);
    });
    return () => {
      cancelled = true;
      cancelAnimationFrame(handle);
    };
  }, [result, controls]);

  // We render into the canvas at video-native resolution and let CSS scale it
  // so the heatmap stays crisp regardless of the viewport size.
  const aspect = result.width / result.height;
  const maxW = Math.min(window.innerWidth - 420, 1600);
  const maxH = window.innerHeight - 80;
  let w = maxW;
  let h = maxW / aspect;
  if (h > maxH) {
    h = maxH;
    w = maxH * aspect;
  }

  return (
    <div>
      <div
        className="canvas-wrap"
        style={{ width: w, height: h }}
      >
        {result.reference_frame_b64 ? (
          <img
            src={result.reference_frame_b64}
            alt="reference frame"
            style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }}
          />
        ) : (
          <div className="bg" />
        )}
        <canvas
          ref={canvasRef}
          style={{
            position: "absolute",
            inset: 0,
            width: "100%",
            height: "100%",
          }}
        />
      </div>
      <div
        style={{
          position: "absolute",
          bottom: 24,
          right: 32,
          background: "rgba(0,0,0,0.55)",
          padding: "6px 10px",
          borderRadius: 4,
          fontSize: 11,
          color: "#ccc",
          fontVariantNumeric: "tabular-nums",
        }}
      >
        {stats.tracksUsed} tracks • {stats.points.toLocaleString()} points • peak {stats.peak}
      </div>
    </div>
  );
}
