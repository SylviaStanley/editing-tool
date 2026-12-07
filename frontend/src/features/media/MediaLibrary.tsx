import { useEffect, useRef, useState, type DragEvent } from "react";
import { api, urls } from "../../api/client";
import type { ImportResult, Job, Media } from "../../api/types";
import { Icon } from "../../components/Icon";
import { ConfirmDialog, Modal } from "../../components/Modal";
import { useToast } from "../../components/Toasts";
import { Tooltip } from "../../components/Tooltip";
import { formatTime, resolutionLabel } from "../../state/format";
import { FileBrowser } from "./FileBrowser";
import { endDrag, startDrag } from "../workspace/Storyboard";

interface Upload { name: string; progress: number }

export function MediaLibrary({ projectId, media, jobs, selectedId, onSelect, onChanged, onAddToTimeline, sceneOf }: {
  projectId: string;
  media: Media[];
  jobs: Job[];
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  onChanged: () => void;
  onAddToTimeline: (ids: string[]) => void;
  sceneOf?: (mediaId: string) => number | null;
}) {
  const toast = useToast();
  const [browser, setBrowser] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [uploads, setUploads] = useState<Upload[]>([]);
  const [errors, setErrors] = useState<ImportResult["errors"]>([]);
  const [removing, setRemoving] = useState<Media | null>(null);
  const [removingAll, setRemovingAll] = useState(false);
  const [checked, setChecked] = useState<Set<string>>(new Set());
  const [removingChecked, setRemovingChecked] = useState(false);
  const visible = media.filter((m) => m.kind !== "audio");
  const usable = visible.filter((m) => m.status !== "error" && m.status !== "missing");
  const checkedList = visible.filter((m) => checked.has(m.id));
  const allChecked = visible.length > 0 && checkedList.length === visible.length;
  const toggle = (id: string) => setChecked((c) => { const n = new Set(c); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  // Forget ticks for files that are no longer in the project.
  useEffect(() => {
    setChecked((c) => { const ids = new Set(media.map((m) => m.id)); const n = new Set([...c].filter((x) => ids.has(x))); return n.size === c.size ? c : n; });
  }, [media]);

  // Esc deselects the selected file (unless a dialog is open or you're typing).
  useEffect(() => {
    if (!selectedId && checked.size === 0) return;
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.key !== "Escape" || document.querySelector('[role="dialog"]') || ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName)) return;
      onSelect(null);
      setChecked(new Set());
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selectedId, onSelect, checked.size]);
  const depth = useRef(0);

  const report = (r: ImportResult) => {
    if (r.imported.length) toast(`Imported ${r.imported.length} video${r.imported.length === 1 ? "" : "s"}`, "success");
    if (r.errors.length) setErrors(r.errors);
    if (r.skipped?.length) toast(`Skipped ${r.skipped.length} non-video file${r.skipped.length === 1 ? "" : "s"}`);
    onChanged();
  };

  const importFiles = async (paths: string[]) => {
    setBrowser(false);
    try {
      report(await api.importPaths(projectId, paths));
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const importFolder = async (folder: string) => {
    setBrowser(false);
    try {
      report(await api.importFolder(projectId, folder));
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const onDrop = async (e: DragEvent) => {
    e.preventDefault();
    depth.current = 0;
    setDragOver(false);
    const files = [...e.dataTransfer.files];
    if (!files.length) return;
    const errs: ImportResult["errors"] = [];
    let ok = 0;
    for (const f of files) {
      setUploads((u) => [...u, { name: f.name, progress: 0 }]);
      try {
        await api.upload(projectId, f, (p) => setUploads((u) => u.map((x) => (x.name === f.name ? { ...x, progress: p } : x))));
        ok++;
        onChanged();
      } catch (err) {
        errs.push({ file: f.name, error: (err as Error).message });
      } finally {
        setUploads((u) => u.filter((x) => x.name !== f.name));
      }
    }
    if (ok) toast(`Copied ${ok} video${ok === 1 ? "" : "s"} into the project`, "success");
    if (errs.length) setErrors(errs);
  };

  const jobFor = (id: string) => jobs.find((j) => j.media_id === id);

  return (
    <section
      className={`panel relative flex min-h-0 flex-col transition ${dragOver ? "border-cyan-glow/60 bg-cyan-glow/5" : ""}`}
      onDragEnter={(e) => { e.preventDefault(); depth.current++; setDragOver(true); }}
      onDragLeave={() => { depth.current--; if (depth.current <= 0) setDragOver(false); }}
      onDragOver={(e) => e.preventDefault()}
      onDrop={onDrop}
      data-testid="media-library"
    >
      <div className="flex items-center justify-between px-4 pb-2 pt-4">
        <h2 className="label">Media</h2>
        <Tooltip label="Pick videos or a folder from your computer">
          <button className="btn-outline px-2.5 py-1.5 text-xs" onClick={() => setBrowser(true)} data-testid="import-button">
            <Icon name="plus" size={14} /> Import
          </button>
        </Tooltip>
      </div>

      {visible.length > 0 && (
        <div className="mx-4 mb-2 flex items-center gap-3 whitespace-nowrap text-[11px] text-mist-400">
          <label className="flex cursor-pointer items-center gap-1.5 text-mist-300 hover:text-mist-100">
            <input type="checkbox" className="accent-cyan-400" checked={allChecked} data-testid="media-select-all"
              ref={(el) => { if (el) el.indeterminate = checkedList.length > 0 && !allChecked; }}
              onChange={() => setChecked(allChecked ? new Set() : new Set(visible.map((m) => m.id)))} />
            Select all
          </label>
          <span>{visible.length} file{visible.length === 1 ? "" : "s"}</span>
          <button className="ml-auto hover:text-red-300" onClick={() => setRemovingAll(true)} data-testid="remove-all-media">Remove all</button>
        </div>
      )}
      {checkedList.length > 0 && (
        <div className="mx-3 mb-2 flex flex-wrap items-center gap-2 rounded-lg bg-cyan-glow/10 px-3 py-2 text-xs ring-1 ring-cyan-glow/30" data-testid="media-bulk-bar">
          <span className="font-medium text-mist-100">{checkedList.length} selected</span>
          <button className="btn-outline px-2 py-1 text-xs" data-testid="bulk-add"
            disabled={!checkedList.some((m) => usable.includes(m))}
            onClick={() => { onAddToTimeline(checkedList.filter((m) => usable.includes(m)).map((m) => m.id)); setChecked(new Set()); }}>
            <Icon name="plus" size={12} /> Add to timeline
          </button>
          <button className="px-2 py-1 text-xs text-mist-300 hover:text-red-300" data-testid="bulk-remove" onClick={() => setRemovingChecked(true)}>
            <Icon name="trash" size={12} /> Remove
          </button>
          <button className="ml-auto text-mist-400 hover:text-mist-100" onClick={() => setChecked(new Set())} data-testid="bulk-clear">Clear</button>
        </div>
      )}

      <div className="min-h-0 flex-1 overflow-y-auto px-3 pb-3">
        {media.length === 0 && uploads.length === 0 ? (
          <button onClick={() => setBrowser(true)} className="mt-2 flex w-full flex-col items-center gap-2 rounded-xl border border-dashed border-white/10 px-4 py-10 text-center text-sm text-mist-400 transition hover:border-cyan-glow/30 hover:text-mist-100">
            <Icon name="upload" size={22} />
            <span>Import videos</span>
            <span className="text-xs">or drop files here</span>
            <span className="text-[11px] text-mist-400/80">MP4 · MOV · MKV · WebM</span>
          </button>
        ) : (
          <>
          <ul className="grid grid-cols-2 gap-2.5" data-testid="media-grid" onClick={(e) => { if (e.target === e.currentTarget) { onSelect(null); setChecked(new Set()); } }}>
            {visible.map((m) => {
              const job = jobFor(m.id);
              const bad = m.status === "error" || m.status === "missing";
              return (
                <li key={m.id} className="group relative">
                  <button
                    draggable={!bad && m.kind !== "audio"}
                    onDragStart={(e) => startDrag(e, "media", m.id)}
                    onDragEnd={endDrag}
                    onDoubleClick={() => !bad && m.kind !== "audio" && onAddToTimeline([m.id])}
                    onClick={(e) => { if (e.metaKey || e.ctrlKey || e.shiftKey || checked.size > 0) toggle(m.id); else onSelect(selectedId === m.id ? null : m.id); }}
                    className={`block w-full overflow-hidden rounded-xl border text-left transition ${
                      checked.has(m.id) ? "border-cyan-glow bg-cyan-glow/10 ring-2 ring-cyan-glow/40"
                        : selectedId === m.id ? "border-cyan-glow/70 ring-2 ring-cyan-glow/20" : "border-white/5 hover:border-white/20"
                    }`}
                    data-testid={`media-${m.name}`}
                    title={selectedId === m.id ? `${m.path}\nClick again or press Esc to deselect` : m.path}
                  >
                    <div className="relative aspect-video bg-ink-900">
                      {m.has_thumb ? (
                        <img src={urls.thumb(m.id)} alt="" className="h-full w-full object-cover" draggable={false} />
                      ) : (
                        <div className="flex h-full items-center justify-center text-ink-500 animate-pulse-soft"><Icon name="film" /></div>
                      )}
                      <span className="absolute bottom-1 right-1 rounded-md bg-ink-950/80 px-1.5 py-0.5 font-mono text-[10px] text-mist-100">
                        {formatTime(m.duration)}
                      </span>
                      {!m.has_audio && (
                        <span className="absolute left-1 top-1 rounded-md bg-ink-950/80 p-0.5 text-mist-300" title="No audio track"><Icon name="mute" size={12} /></span>
                      )}
                      {sceneOf && sceneOf(m.id) != null && (
                        <span className="absolute bottom-1 left-1 rounded-md bg-ink-950/85 px-1.5 py-0.5 text-[10px] font-semibold text-cyan-glow" data-testid={`scene-badge-${m.name}`}>
                          Scene {sceneOf(m.id)}
                        </span>
                      )}
                      {m.imported_copy && (
                        <span className="absolute right-1 top-1 rounded-md bg-ink-950/80 px-1 py-0.5 text-[9px] text-mist-300" title="Copied into the project by drag-and-drop">copy</span>
                      )}
                      {job && (
                        <div className="absolute inset-x-0 bottom-0 h-1 bg-ink-950/60">
                          <div className="h-full bg-cyan-glow transition-all" style={{ width: `${Math.round(job.progress * 100)}%` }} />
                        </div>
                      )}
                      {bad && (
                        <div className="absolute inset-0 flex items-center justify-center bg-ink-950/70 text-red-300" title={m.error ?? ""}>
                          <Icon name="alert" />
                        </div>
                      )}
                    </div>
                    <div className="py-1.5 pl-2 pr-7">
                      <div className="truncate text-xs font-medium">{m.name}</div>
                      <div className="truncate text-[10px] text-mist-400">
                        {bad ? <span className="text-red-300">{m.status === "missing" ? "File missing" : "Error"}</span>
                          : `${resolutionLabel(m.width, m.height)} · ${m.fps ? `${Math.round(m.fps * 100) / 100} fps` : "? fps"}`}
                      </div>
                    </div>
                  </button>
                  <input type="checkbox" className="absolute bottom-3 right-2 h-3.5 w-3.5 cursor-pointer accent-cyan-400"
                    checked={checked.has(m.id)} onChange={() => toggle(m.id)}
                    aria-label={`Select ${m.name}`} title="Tick to select several files" data-testid={`check-${m.name}`} />
                  {!bad && m.kind !== "audio" && (
                    <button
                      className="absolute left-1.5 top-[calc(56.25%-30px)] rounded-md bg-ink-950/85 p-1 text-mist-300 opacity-70 ring-1 ring-white/10 hover:text-cyan-glow hover:opacity-100 group-hover:opacity-100"
                      aria-label={`Add ${m.name} to timeline`} title="Add to timeline"
                      onClick={() => onAddToTimeline([m.id])} data-testid={`add-${m.name}`}
                    >
                      <Icon name="plus" size={14} />
                    </button>
                  )}
                  <button
                    className="absolute right-1.5 top-1.5 rounded-md bg-ink-950/80 p-1 text-mist-400 opacity-70 ring-1 ring-white/10 hover:text-red-300 hover:opacity-100 group-hover:opacity-100"
                    aria-label={`Remove ${m.name} from project`}
                    title="Remove from this project (your original file is not deleted)"
                    data-testid={`remove-media-${m.name}`}
                    onClick={() => setRemoving(m)}
                  >
                    <Icon name="trash" size={14} />
                  </button>
                </li>
              );
            })}
            {uploads.map((u) => (
              <li key={u.name} className="overflow-hidden rounded-xl border border-white/5">
                <div className="flex aspect-video flex-col items-center justify-center gap-2 bg-ink-900 px-3">
                  <span className="w-full truncate text-center text-[10px] text-mist-400">{u.name}</span>
                  <div className="h-1 w-full rounded bg-ink-700">
                    <div className="h-full rounded bg-cyan-glow" style={{ width: `${Math.round(u.progress * 100)}%` }} />
                  </div>
                </div>
              </li>
            ))}
          </ul>
          {media.some((m) => m.kind === "audio") && (
            <div className="mt-4">
              <h3 className="label mb-1.5">Audio</h3>
              <ul className="space-y-1" data-testid="audio-list">
                {media.filter((m) => m.kind === "audio").map((m) => (
                  <li key={m.id} className="group flex items-center gap-2 rounded-lg border border-white/5 px-2 py-1.5 text-xs">
                    <Icon name="volume" size={14} className="text-cyan-glow" />
                    <span className="flex-1 truncate" title={m.path}>{m.name}</span>
                    <span className="font-mono text-mist-400">{formatTime(m.duration)}</span>
                    <button className="text-mist-400 opacity-70 hover:text-red-300 hover:opacity-100" aria-label={`Remove ${m.name}`} title="Remove from this project (your original file is not deleted)" onClick={() => setRemoving(m)}>
                      <Icon name="trash" size={12} />
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          </>
        )}
      </div>

      {dragOver && (
        <div className="pointer-events-none absolute inset-2 flex flex-col items-center justify-center gap-1 rounded-xl border-2 border-dashed border-cyan-glow/60 bg-ink-950/80 text-sm text-cyan-glow">
          <Icon name="upload" size={24} />
          Drop to copy into this project
          <span className="text-xs text-mist-400">Tip: “Import” uses files in place without copying</span>
        </div>
      )}

      {browser && <FileBrowser onClose={() => setBrowser(false)} onPickFiles={importFiles} onPickFolder={importFolder} />}
      {errors.length > 0 && (
        <Modal title="Some files couldn't be imported" onClose={() => setErrors([])}
          footer={<button className="btn-primary" onClick={() => setErrors([])}>OK</button>}>
          <ul className="space-y-2 text-sm" data-testid="import-errors">
            {errors.map((e, i) => (
              <li key={i} className="flex gap-2 rounded-lg bg-red-500/5 px-3 py-2 text-red-200">
                <Icon name="alert" size={16} className="mt-0.5 shrink-0" /> <span>{e.error}</span>
              </li>
            ))}
          </ul>
        </Modal>
      )}
      {removing && (
        <ConfirmDialog
          title="Remove from project?"
          confirmLabel="Remove"
          message={removing.imported_copy
            ? <>The copy of <strong className="text-mist-100">{removing.name}</strong> stored in this project will be deleted.</>
            : <><strong className="text-mist-100">{removing.name}</strong> will be removed from this project. The original file is not touched.</>}
          onCancel={() => setRemoving(null)}
          onConfirm={async () => {
            const m = removing;
            setRemoving(null);
            try {
              await api.removeMedia(m.id);
              onChanged();
            } catch (e) {
              toast((e as Error).message, "error");
            }
          }}
        />
      )}
      {removingChecked && (
        <ConfirmDialog
          title={`Remove ${checkedList.length} file${checkedList.length === 1 ? "" : "s"} from this project?`}
          confirmLabel={`Remove ${checkedList.length}`}
          danger
          message={<>The selected files leave this project, and their clips leave the timeline. <strong className="text-mist-100">Your original files are not touched.</strong> Copies made by drag-and-drop are deleted.</>}
          onCancel={() => setRemovingChecked(false)}
          onConfirm={async () => {
            setRemovingChecked(false);
            const ids = checkedList.map((m) => m.id);
            let ok = 0;
            for (const id of ids) {
              try { await api.removeMedia(id); ok++; } catch (e) { toast((e as Error).message, "error"); }
            }
            if (ok) toast(`Removed ${ok} file${ok === 1 ? "" : "s"} from the project`, "success");
            if (selectedId && ids.includes(selectedId)) onSelect(null);
            setChecked(new Set());
            onChanged();
          }}
        />
      )}
      {removingAll && (
        <ConfirmDialog
          title="Remove all files from this project?"
          confirmLabel={`Remove all ${media.length}`}
          danger
          message={<>All {media.length} files leave this project, and their clips leave the timeline. <strong className="text-mist-100">Your original files are not touched</strong>, so you can import them again any time. Copies made by drag-and-drop are deleted. This can't be undone.</>}
          onCancel={() => setRemovingAll(false)}
          onConfirm={async () => {
            setRemovingAll(false);
            try {
              const r = await api.removeAllMedia(projectId);
              toast(`Removed ${r.removed} files from the project`, "success");
              onSelect(null);
              onChanged();
            } catch (e) {
              toast((e as Error).message, "error");
            }
          }}
        />
      )}
    </section>
  );
}
