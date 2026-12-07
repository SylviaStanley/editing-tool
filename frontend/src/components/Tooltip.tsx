import { useState, type ReactNode } from "react";

/** Lightweight tooltip, shown on hover and keyboard focus. */
export function Tooltip({ label, children, side = "bottom" }: { label: string; children: ReactNode; side?: "top" | "bottom" | "left" }) {
  const [open, setOpen] = useState(false);
  const pos =
    side === "top" ? "bottom-full mb-2 left-1/2 -translate-x-1/2"
    : side === "left" ? "right-full mr-2 top-1/2 -translate-y-1/2"
    : "top-full mt-2 left-1/2 -translate-x-1/2";
  return (
    <span
      className="relative inline-flex"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)}
      onBlur={() => setOpen(false)}
    >
      {children}
      {open && (
        <span role="tooltip" className={`pointer-events-none absolute z-50 whitespace-nowrap rounded-lg border border-white/10 bg-ink-950/95 px-2.5 py-1.5 text-xs text-mist-100 shadow-xl animate-fade-up ${pos}`}>
          {label}
        </span>
      )}
    </span>
  );
}

export function IconButton({ label, onClick, disabled, children, active, testId }: {
  label: string; onClick?: () => void; disabled?: boolean; children: ReactNode; active?: boolean; testId?: string;
}) {
  return (
    <Tooltip label={label}>
      <button
        type="button"
        aria-label={label}
        data-testid={testId}
        onClick={onClick}
        disabled={disabled}
        className={`btn-ghost h-9 w-9 p-0 ${active ? "bg-cyan-glow/10 text-cyan-glow" : ""}`}
      >
        {children}
      </button>
    </Tooltip>
  );
}
