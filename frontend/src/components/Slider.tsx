import { useEffect, useState } from "react";

/** Range slider that shows changes live but commits once, when the user lets go. */
export function Slider({ label, value, min, max, step, format, onCommit, onLive, testId, hint }: {
  label: string; value: number; min: number; max: number; step: number;
  format?: (v: number) => string; onCommit: (v: number) => void; onLive?: (v: number) => void; testId?: string; hint?: string;
}) {
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  const commit = () => { if (v !== value) onCommit(v); };
  return (
    <label className="block space-y-1" title={hint}>
      <span className="flex justify-between text-xs text-mist-300">
        <span>{label}</span>
        <span className="font-mono text-mist-400">{format ? format(v) : v}</span>
      </span>
      <input type="range" className="seek w-full" min={min} max={max} step={step} value={v} aria-label={label} data-testid={testId}
        onChange={(e) => { const n = Number(e.target.value); setV(n); onLive?.(n); }}
        onPointerUp={commit} onKeyUp={commit} onBlur={commit} />
    </label>
  );
}

export function NumberField({ label, value, min, max, step = 0.1, onCommit, suffix, testId }: {
  label: string; value: number; min?: number; max?: number; step?: number; onCommit: (v: number) => void; suffix?: string; testId?: string;
}) {
  const [v, setV] = useState(String(value));
  useEffect(() => setV(String(Math.round(value * 1000) / 1000)), [value]);
  const commit = () => {
    const n = Number(v);
    if (Number.isFinite(n) && n !== value) onCommit(n);
    else setV(String(Math.round(value * 1000) / 1000));
  };
  return (
    <label className="block space-y-1">
      <span className="text-xs text-mist-300">{label}</span>
      <span className="flex items-center gap-1">
        <input className="input py-1.5 font-mono text-xs" type="number" min={min} max={max} step={step} value={v} data-testid={testId}
          onChange={(e) => setV(e.target.value)} onBlur={commit} onKeyDown={(e) => e.key === "Enter" && commit()} />
        {suffix && <span className="text-xs text-mist-400">{suffix}</span>}
      </span>
    </label>
  );
}

export function Section({ title, children, hint }: { title: string; children: React.ReactNode; hint?: string }) {
  return (
    <div className="space-y-2.5 border-t border-white/5 pt-3 first:border-0 first:pt-0">
      <h3 className="label" title={hint}>{title}</h3>
      {children}
    </div>
  );
}

export function Advanced({ children, label = "Advanced" }: { children: React.ReactNode; label?: string }) {
  const [open, setOpen] = useState(false);
  return (
    <div>
      <button className="text-xs text-mist-400 hover:text-cyan-glow" onClick={() => setOpen(!open)} aria-expanded={open}>
        {open ? "▾" : "▸"} {label}
      </button>
      {open && <div className="mt-2 space-y-3 animate-fade-up">{children}</div>}
    </div>
  );
}
