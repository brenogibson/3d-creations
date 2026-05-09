export interface HeatmapControls {
  radius: number;
  intensity: number;
  opacity: number;
  minDurationFrames: number;
}

interface Props {
  value: HeatmapControls;
  onChange: (v: HeatmapControls) => void;
  onReset: () => void;
  disabled?: boolean;
}

function Slider(props: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  unit?: string;
  onChange: (v: number) => void;
  disabled?: boolean;
}) {
  const { label, value, min, max, step, unit, onChange, disabled } = props;
  return (
    <div className="control">
      <label>
        <span>{label}</span>
        <span className="value">
          {value.toFixed(step < 1 ? 2 : 0)}
          {unit ? ` ${unit}` : ""}
        </span>
      </label>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(Number(e.target.value))}
      />
    </div>
  );
}

export function ControlsPanel({ value, onChange, onReset, disabled }: Props) {
  const set = <K extends keyof HeatmapControls>(k: K, v: HeatmapControls[K]) =>
    onChange({ ...value, [k]: v });

  return (
    <div className="section">
      <h2>Heatmap controls</h2>
      <Slider
        label="Intensity"
        value={value.intensity}
        min={0.1}
        max={4}
        step={0.05}
        onChange={(v) => set("intensity", v)}
        disabled={disabled}
      />
      <Slider
        label="Sensitivity (radius)"
        value={value.radius}
        min={8}
        max={120}
        step={1}
        unit="px"
        onChange={(v) => set("radius", v)}
        disabled={disabled}
      />
      <Slider
        label="Overlay opacity"
        value={value.opacity}
        min={0}
        max={1}
        step={0.01}
        onChange={(v) => set("opacity", v)}
        disabled={disabled}
      />
      <Slider
        label="Min track duration"
        value={value.minDurationFrames}
        min={0}
        max={120}
        step={1}
        unit="frames"
        onChange={(v) => set("minDurationFrames", v)}
        disabled={disabled}
      />
      <button className="secondary" onClick={onReset} disabled={disabled}>
        Reset defaults
      </button>
    </div>
  );
}
