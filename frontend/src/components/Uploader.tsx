import { useRef } from "react";

interface Props {
  onPick: (file: File) => void;
  onDemo: () => void;
  disabled?: boolean;
}

export function Uploader({ onPick, onDemo, disabled }: Props) {
  const ref = useRef<HTMLInputElement>(null);
  return (
    <div className="section">
      <h2>Source</h2>
      <div className="file-input" onClick={() => ref.current?.click()}>
        Click or drop a video file (.mp4, .mov, .avi, .webm)
        <input
          ref={ref}
          type="file"
          accept="video/mp4,video/quicktime,video/x-msvideo,video/webm,.mp4,.mov,.avi,.webm,.mkv"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) onPick(f);
            e.target.value = "";
          }}
          disabled={disabled}
        />
      </div>
      <button className="secondary" onClick={onDemo} disabled={disabled}>
        Load demo data
      </button>
    </div>
  );
}
