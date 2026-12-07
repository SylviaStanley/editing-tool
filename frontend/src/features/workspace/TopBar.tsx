import { useEffect, useRef, useState } from "react";
import type { Project } from "../../api/types";
import { features } from "../../state/features";
import { Icon } from "../../components/Icon";
import { Logo } from "../../components/Logo";
import { IconButton, Tooltip } from "../../components/Tooltip";

export function TopBar({ project, mode, onMode, onHome, onRename, onSave, onRestore, onDuplicate, onUndo, onRedo, onSystem, onExport, onPublish, canExport }: {
  project: Project;
  mode: "manual" | "auto";
  onMode: (m: "manual" | "auto") => void;
  onHome: () => void;
  onRename: (name: string) => void;
  onSave: () => void;
  onRestore: () => void;
  onDuplicate: () => void;
  onUndo: () => void;
  onRedo: () => void;
  onSystem: () => void;
  onExport: () => void;
  onPublish: () => void;
  canExport: boolean;
}) {
  const [editing, setEditing] = useState(false);
  const [menu, setMenu] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!menu) return;
    const close = (e: MouseEvent) => !menuRef.current?.contains(e.target as Node) && setMenu(false);
    window.addEventListener("mousedown", close);
    return () => window.removeEventListener("mousedown", close);
  }, [menu]);

  const item = (label: string, icon: Parameters<typeof Icon>[0]["name"], fn: () => void, hint?: string, disabled?: boolean) => (
    <button disabled={disabled} className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm text-mist-100 hover:bg-white/5 disabled:opacity-40"
      onClick={() => { setMenu(false); fn(); }}>
      <Icon name={icon} size={16} className="text-mist-400" /> <span className="flex-1">{label}</span>
      {hint && <span className="text-[11px] text-mist-400">{hint}</span>}
    </button>
  );

  return (
    <header className="flex items-center gap-3 px-5 py-3">
      <Tooltip label="All projects">
        <button className="flex items-center gap-2 rounded-xl px-1.5 py-1 hover:bg-white/5" onClick={onHome} aria-label="All projects" data-testid="home-button">
          <Logo />
          <span className="hidden text-sm font-semibold tracking-tight lg:inline">Clip &amp; Ship</span>
        </button>
      </Tooltip>
      <span className="h-5 w-px bg-white/10" />

      <div className="relative flex items-center" ref={menuRef}>
        {editing ? (
          <form onSubmit={(e) => {
            e.preventDefault();
            const v = String(new FormData(e.currentTarget).get("name") ?? "").trim();
            if (v && v !== project.name) onRename(v);
            setEditing(false);
          }}>
            <input name="name" defaultValue={project.name} autoFocus maxLength={120} onBlur={(e) => e.currentTarget.form?.requestSubmit()}
              className="input w-64 py-1.5" data-testid="project-name-input" onKeyDown={(e) => e.key === "Escape" && setEditing(false)} />
          </form>
        ) : (
          <button className="btn-ghost max-w-xs px-2 py-1.5" onClick={() => setMenu(!menu)} data-testid="project-menu">
            <span className="truncate font-medium text-mist-100" data-testid="project-name">{project.name}</span>
            <Icon name="chevronDown" size={14} />
          </button>
        )}
        {menu && (
          <div className="panel absolute left-0 top-full z-30 mt-2 w-60 p-1.5 shadow-2xl animate-fade-up">
            {item("Rename", "edit", () => setEditing(true))}
            {item("Save", "save", onSave, "⌘S")}
            {item("Restore last saved", "undo", onRestore, undefined, !project.dirty)}
            {item("Duplicate", "copy", onDuplicate)}
            <div className="my-1 h-px bg-white/5" />
            {item("All projects", "home", onHome)}
            {item("System check", "pulse", onSystem)}
          </div>
        )}
        <span className="ml-1 text-xs text-mist-400" data-testid="save-state">
          {project.dirty ? "Autosaved" : "Saved ✓"}
        </span>
      </div>

      <div className="ml-2 flex items-center">
        <IconButton label="Undo (⌘Z)" onClick={onUndo} disabled={!project.can_undo} testId="undo"><Icon name="undo" /></IconButton>
        <IconButton label="Redo (⇧⌘Z)" onClick={onRedo} disabled={!project.can_redo} testId="redo"><Icon name="redo" /></IconButton>
      </div>

      <div className="mx-auto flex rounded-xl bg-ink-950/70 p-1 ring-1 ring-white/5" role="radiogroup" aria-label="Editing mode">
        {(["manual", "auto"] as const).map((m) => (
          <Tooltip key={m} label={m === "manual" ? "Arrange and edit clips yourself" : "Build a video from clips named Scene 1, Scene 2…"}>
            <button role="radio" aria-checked={mode === m} onClick={() => onMode(m)} data-testid={`mode-${m}`}
              className={`rounded-lg px-4 py-1.5 text-sm transition ${mode === m ? "bg-ink-700 text-mist-100 shadow" : "text-mist-400 hover:text-mist-100"}`}>
              {m === "manual" ? "Manual Edit" : "Auto Edit"}
            </button>
          </Tooltip>
        ))}
      </div>

      <div className="flex items-center gap-2">
        <Tooltip label={canExport ? "Save the finished video as an MP4" : "Add clips to the timeline first"}>
          <button className="btn-outline" disabled={!canExport} onClick={onExport} data-testid="export-button"><Icon name="export" size={16} /> Export</button>
        </Tooltip>
{features.publishing && (
        <Tooltip label="Upload to YouTube, Instagram or Facebook">
          <button className="btn-primary" onClick={onPublish} data-testid="publish-button"><Icon name="send" size={16} /> Publish</button>
        </Tooltip>
        )}
      </div>
    </header>
  );
}
