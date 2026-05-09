// Client-side heatmap renderer.
//
// We pre-bake a small radial-gradient sprite (the "kernel") once per radius
// change, and stamp it at every foot point into a greyscale accumulator.
// Then we colormap the accumulator with a jet-like palette.
//
// Why do it this way instead of computing a per-pixel Gaussian on every
// frame? Because this approach is O(N * r^2) where N = number of points,
// not O(W*H). With ~3k points on a 1280x720 canvas it stays under 10ms,
// which is what makes the sliders feel instant.

import type { Track } from "./api";

export interface HeatmapOptions {
  width: number;
  height: number;
  radius: number;       // "sensitivity": larger radius = smoother, broader hotspots
  intensity: number;    // overall multiplier on the accumulator
  opacity: number;      // 0..1 overlay alpha on top of the reference image
  minDurationFrames: number; // filter tracks shorter than this (live-adjustable)
}

// --- colormap: "jet-like" that looks good on dark backgrounds ---------------
const GRADIENT_STOPS: Array<[number, [number, number, number]]> = [
  [0.0,  [0,   0,   0]],     // transparent black
  [0.1,  [10,  30,  90]],
  [0.25, [30,  90,  200]],
  [0.45, [40,  180, 220]],
  [0.6,  [70,  220, 120]],
  [0.75, [240, 220, 40]],
  [0.9,  [240, 110, 40]],
  [1.0,  [230, 40,  40]],
];

function buildPalette(): Uint8ClampedArray {
  const p = new Uint8ClampedArray(256 * 4);
  for (let i = 0; i < 256; i++) {
    const v = i / 255;
    // find segment
    let a = GRADIENT_STOPS[0];
    let b = GRADIENT_STOPS[GRADIENT_STOPS.length - 1];
    for (let s = 0; s < GRADIENT_STOPS.length - 1; s++) {
      if (v >= GRADIENT_STOPS[s][0] && v <= GRADIENT_STOPS[s + 1][0]) {
        a = GRADIENT_STOPS[s];
        b = GRADIENT_STOPS[s + 1];
        break;
      }
    }
    const t = (v - a[0]) / Math.max(1e-6, b[0] - a[0]);
    const r = a[1][0] + (b[1][0] - a[1][0]) * t;
    const g = a[1][1] + (b[1][1] - a[1][1]) * t;
    const bl = a[1][2] + (b[1][2] - a[1][2]) * t;
    p[i * 4] = r;
    p[i * 4 + 1] = g;
    p[i * 4 + 2] = bl;
    // alpha ramps up quickly then plateaus — avoids dim wash over whole image
    p[i * 4 + 3] = Math.min(255, Math.round(v * 520));
  }
  return p;
}
const PALETTE = buildPalette();

// --- kernel sprite cache ---------------------------------------------------
let kernelCache: { radius: number; canvas: HTMLCanvasElement } | null = null;

function getKernel(radius: number): HTMLCanvasElement {
  if (kernelCache && kernelCache.radius === radius) return kernelCache.canvas;
  const size = radius * 2;
  const c = document.createElement("canvas");
  c.width = size;
  c.height = size;
  const ctx = c.getContext("2d")!;
  const g = ctx.createRadialGradient(radius, radius, 0, radius, radius, radius);
  // Opacity falloff is what gives the heatmap its Gaussian-ish look.
  g.addColorStop(0, "rgba(0,0,0,1)");
  g.addColorStop(0.5, "rgba(0,0,0,0.5)");
  g.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, size, size);
  kernelCache = { radius, canvas: c };
  return c;
}

// --- main render ----------------------------------------------------------
export function renderHeatmap(
  target: HTMLCanvasElement,
  tracks: Track[],
  opts: HeatmapOptions
): { points: number; tracksUsed: number; peak: number } {
  const { width, height, radius, intensity, opacity, minDurationFrames } = opts;

  target.width = width;
  target.height = height;
  const ctx = target.getContext("2d", { willReadFrequently: true })!;
  ctx.clearRect(0, 0, width, height);

  // 1) Accumulator pass: stamp kernel for each foot point on an offscreen
  //    greyscale canvas (we use the alpha channel to accumulate).
  const acc = document.createElement("canvas");
  acc.width = width;
  acc.height = height;
  const actx = acc.getContext("2d", { willReadFrequently: true })!;
  const kernel = getKernel(radius);

  let pointCount = 0;
  let tracksUsed = 0;
  actx.globalCompositeOperation = "lighter";
  actx.globalAlpha = Math.max(0.01, Math.min(1, 0.15 * intensity));

  for (const tr of tracks) {
    const dur =
      tr.points.length > 0
        ? tr.points[tr.points.length - 1].frame - tr.points[0].frame + 1
        : 0;
    if (dur < minDurationFrames) continue;
    tracksUsed++;
    for (const p of tr.points) {
      actx.drawImage(kernel, p.foot_x - radius, p.foot_y - radius);
      pointCount++;
    }
  }

  // 2) Colormap pass: read the accumulator's alpha channel and look up the
  //    palette, writing RGBA into the target canvas.
  const src = actx.getImageData(0, 0, width, height);
  const out = ctx.createImageData(width, height);

  // Normalize by peak alpha so the map uses the full palette range.
  let peak = 0;
  for (let i = 3; i < src.data.length; i += 4) {
    const v = src.data[i];
    if (v > peak) peak = v;
  }
  const norm = peak > 0 ? 255 / peak : 1;
  const opacity255 = Math.max(0, Math.min(1, opacity));

  for (let i = 0, j = 0; i < src.data.length; i += 4, j += 4) {
    const a = src.data[i + 3];
    if (a === 0) continue;
    const idx = Math.min(255, Math.round(a * norm));
    out.data[j] = PALETTE[idx * 4];
    out.data[j + 1] = PALETTE[idx * 4 + 1];
    out.data[j + 2] = PALETTE[idx * 4 + 2];
    out.data[j + 3] = Math.round(PALETTE[idx * 4 + 3] * opacity255);
  }
  ctx.putImageData(out, 0, 0);

  return { points: pointCount, tracksUsed, peak };
}
