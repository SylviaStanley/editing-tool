import { useState, type ReactNode } from "react";
import { Icon, type IconName } from "../../components/Icon";
import { features } from "../../state/features";

export type Category = "arrange" | "fix" | "enhance" | "publish";

const CATEGORIES: { id: Category; label: string; icon: IconName; hint: string }[] = [
  { id: "arrange", label: "Arrange", icon: "arrange", hint: "Trim, split, speed, freeze frames and transitions" },
  { id: "fix", label: "Fix", icon: "fix", hint: "Rotate, crop and clip sound" },
  { id: "enhance", label: "Enhance", icon: "enhance", hint: "Colour, aspect ratio, music, noise and text" },
  features.publishing
    ? { id: "publish", label: "Publish", icon: "send", hint: "Export and share to YouTube, Instagram and Facebook" }
    : { id: "publish", label: "Export", icon: "export", hint: "Save the finished video as an MP4" },
];

export function QuickActions({ panels }: { panels: Record<Category, ReactNode> }) {
  const [active, setActive] = useState<Category>("arrange");
  return (
    <aside className="panel flex min-h-0 flex-col" data-testid="quick-actions">
      <h2 className="label px-4 pb-2 pt-4">Quick actions</h2>
      <div className="grid grid-cols-4 gap-1 px-3" role="tablist">
        {CATEGORIES.map((c) => (
          <button key={c.id} role="tab" aria-selected={active === c.id} onClick={() => setActive(c.id)} title={c.hint}
            data-testid={`tab-${c.id}`}
            className={`flex flex-col items-center gap-1 rounded-xl px-1 py-2 text-[11px] transition ${
              active === c.id ? "bg-cyan-glow/10 text-cyan-glow ring-1 ring-cyan-glow/30" : "text-mist-300 hover:bg-white/5"}`}>
            <Icon name={c.icon} size={17} /> {c.label}
          </button>
        ))}
      </div>
      <div className="mt-3 min-h-0 flex-1 overflow-y-auto px-4 pb-4 animate-fade-up" key={active}>
        {panels[active]}
      </div>
    </aside>
  );
}
