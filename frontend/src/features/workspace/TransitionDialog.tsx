import { useState } from "react";
import type { AudioMode, Clip, TransitionType } from "../../api/types";
import { Modal } from "../../components/Modal";
import { TRANSITIONS, maxTransition } from "../../state/timeline";

export function TransitionDialog({ clip, next, zoomSupported, onApply, onApplyAll, onClose }: {
  clip: Clip; next: Clip; zoomSupported: boolean;
  onApply: (t: { type: TransitionType; duration: number; audioMode: AudioMode } | null, preview?: boolean) => void;
  onApplyAll: (t: { type: TransitionType; duration: number; audioMode: AudioMode } | null) => void;
  onClose: () => void;
}) {
  const max = maxTransition(clip, next);
  const [type, setType] = useState<TransitionType>(clip.transitionOut?.type ?? "crossfade");
  const [duration, setDuration] = useState(Math.min(clip.transitionOut?.duration ?? 0.8, max));
  const [audioMode, setAudioMode] = useState<AudioMode>(clip.transitionOut?.audioMode ?? "crossfade");
  const value = type === "none" ? null : { type, duration, audioMode };
  return (
    <Modal title="Transition" onClose={onClose} wide footer={
      <>
        <button className="btn-ghost mr-auto" onClick={() => onApply(value, true)} disabled={type === "none"} data-testid="preview-transition">
          Apply &amp; preview
        </button>
        <button className="btn-outline" onClick={() => onApplyAll(value)} data-testid="apply-all-transitions">Apply to all clips</button>
        <button className="btn-primary" onClick={() => onApply(value)} data-testid="apply-transition">Apply</button>
      </>
    }>
      <div className="grid grid-cols-3 gap-2" role="radiogroup" aria-label="Transition type">
        {TRANSITIONS.map((t) => {
          const disabled = t.id === "zoom" && !zoomSupported;
          return (
            <button key={t.id} role="radio" aria-checked={type === t.id} disabled={disabled} onClick={() => setType(t.id)}
              title={disabled ? "Your FFmpeg is too old for Zoom. Update FFmpeg to version 5 or newer." : t.hint}
              className={`rounded-xl border px-3 py-2.5 text-left text-sm transition disabled:opacity-35 ${
                type === t.id ? "border-cyan-glow/60 bg-cyan-glow/10 text-mist-100" : "border-white/5 text-mist-300 hover:border-white/20"}`}
              data-testid={`tt-${t.id}`}>
              <div className="font-medium">{t.label}</div>
              <div className="text-[11px] text-mist-400">{t.hint}</div>
            </button>
          );
        })}
      </div>
      {type !== "none" && (
        <div className="mt-5 grid grid-cols-2 gap-6">
          <label className="block space-y-2">
            <span className="flex items-center justify-between">
              <span className="label">Duration</span>
              <span className="flex items-center gap-1 text-xs text-mist-300">
                <input type="number" className="input w-20 px-2 py-1 text-xs" min={0.1} max={Math.max(0.1, max)} step={0.1}
                  value={Math.round(duration * 100) / 100} data-testid="transition-duration"
                  onChange={(e) => { const v = Number(e.target.value); if (Number.isFinite(v)) setDuration(Math.min(Math.max(0.1, v), Math.max(0.1, max))); }} />
                s
              </span>
            </span>
            <input type="range" className="seek w-full" min={0.1} max={Math.max(0.1, max)} step={0.05} value={duration}
              onChange={(e) => setDuration(Number(e.target.value))} aria-label="Transition duration" />
            <span className="block text-[11px] text-mist-400">Up to {max.toFixed(2)}s, so the transition never eats more than ~half of the shorter clip.</span>
          </label>
          <fieldset className="space-y-1.5">
            <legend className="label mb-1">Audio during the transition</legend>
            {([
              ["crossfade", "Crossfade audio", "Sounds blend. Shortens the video slightly."],
              ["preserve", "Keep all narration", "Holds the edge frames so no speech overlaps or is cut."],
              ["cut", "Clean audio cut", "Picture blends, sound switches in the middle."],
            ] as const).map(([id, label, hint]) => (
              <label key={id} className="flex cursor-pointer items-start gap-2 text-sm">
                <input type="radio" name="am" checked={audioMode === id} onChange={() => setAudioMode(id)} className="mt-1 accent-cyan-400" />
                <span><span className="text-mist-100">{label}</span><span className="block text-[11px] text-mist-400">{hint}</span></span>
              </label>
            ))}
          </fieldset>
        </div>
      )}
    </Modal>
  );
}
