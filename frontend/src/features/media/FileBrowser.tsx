import { useCallback, useEffect, useState } from "react";
import { api } from "../../api/client";
import type { FsEntry, FsListing } from "../../api/types";
import { Icon } from "../../components/Icon";
import { Modal } from "../../components/Modal";
import { formatBytes } from "../../state/format";

const LAST_DIR_KEY = "clipship.lastDir";

/** In-app file browser. Picks files by their real path so they're used in place (no copying). */
export function FileBrowser({ onClose, onPickFiles, onPickFolder, folderOnly, title = "Import videos", kind = "video" }: {
  onClose: () => void;
  onPickFiles?: (paths: string[]) => void;
  onPickFolder?: (path: string) => void;
  folderOnly?: boolean;
  title?: string;
  kind?: "video" | "audio";
}) {
  const [roots, setRoots] = useState<FsEntry[]>([]);
  const [listing, setListing] = useState<FsListing | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");

  const open = useCallback(async (path: string) => {
    setError(null);
    try {
      const l = await api.fsList(path, kind);
      setListing(l);
      setSelected(new Set());
      setQuery("");
      localStorage.setItem(LAST_DIR_KEY, l.path);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [kind]);

  useEffect(() => {
    api.fsRoots().then((r) => {
      setRoots(r.roots);
      const last = localStorage.getItem(LAST_DIR_KEY);
      open(last ?? r.roots[0]?.path ?? "/").catch(() => r.roots[0] && open(r.roots[0].path));
    });
  }, [open]);

  const toggle = (p: string) =>
    setSelected((s) => {
      const n = new Set(s);
      n.has(p) ? n.delete(p) : n.add(p);
      return n;
    });

  const q = query.trim().toLowerCase();
  const dirs = (listing?.dirs ?? []).filter((d) => !q || d.name.toLowerCase().includes(q));
  const files = (listing?.files ?? []).filter((f) => !q || f.name.toLowerCase().includes(q));
  const allSelected = files.length > 0 && files.every((f) => selected.has(f.path));

  return (
    <Modal
      title={title}
      onClose={onClose}
      wide
      footer={
        <>
          <span className="mr-auto min-w-0 self-center text-xs text-mist-400">
            Files are used from where they are. Nothing is copied.
          </span>
          {onPickFolder && (
            <button
              className="btn-outline"
              disabled={!listing || listing.files.length === 0}
              onClick={() => listing && onPickFolder(listing.path)}
              data-testid="import-folder"
            >
              <Icon name="folder" size={16} /> {folderOnly ? "Use this folder" : "Import whole folder"}
            </button>
          )}
          {!folderOnly && onPickFiles && (
            <button className="btn-primary" disabled={selected.size === 0} onClick={() => onPickFiles([...selected])} data-testid="import-selected">
              Import {selected.size || ""} selected
            </button>
          )}
        </>
      }
    >
      <div className="flex h-[420px] gap-4">
        <nav className="w-40 shrink-0 space-y-0.5 border-r border-white/5 pr-3">
          {roots.map((r) => (
            <button key={r.path} className="btn-ghost w-full justify-start truncate px-2 py-1.5 text-xs" onClick={() => open(r.path)} title={r.path}>
              <Icon name={r.name === "Home" ? "home" : "folder"} size={14} /> {r.name}
            </button>
          ))}
        </nav>
        <div className="flex min-w-0 flex-1 flex-col">
          <div className="mb-2 flex items-center gap-2">
            <button className="btn-ghost h-8 w-8 p-0" disabled={!listing?.parent} onClick={() => listing?.parent && open(listing.parent)} aria-label="Up one folder">
              <Icon name="arrowUp" size={16} />
            </button>
            <div className="min-w-0 flex-1 truncate rounded-lg bg-ink-900 px-3 py-1.5 font-mono text-xs text-mist-300" title={listing?.path} data-testid="fs-path">
              {listing?.path ?? "…"}
            </div>
          </div>
          <input className="input mb-2 py-1.5 text-xs" type="search" placeholder="Search this folder…" value={query}
            onChange={(e) => setQuery(e.target.value)} data-testid="fs-search" aria-label="Search this folder" />
          {error && <div className="mb-2 rounded-lg bg-red-500/10 px-3 py-2 text-xs text-red-300">{error}</div>}
          <div className="min-h-0 flex-1 overflow-y-auto rounded-xl border border-white/5" data-testid="fs-list">
            {dirs.map((d) => (
              <button key={d.path} onDoubleClick={() => open(d.path)} onClick={() => open(d.path)}
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-white/5">
                <Icon name="folder" size={16} className="text-blue-glow" /> <span className="truncate">{d.name}</span>
                <Icon name="chevronRight" size={14} className="ml-auto text-mist-400" />
              </button>
            ))}
            {files.length > 0 && (
              <label className="flex items-center gap-2 border-y border-white/5 bg-ink-900/60 px-3 py-1.5 text-xs text-mist-400">
                <input type="checkbox" checked={allSelected} onChange={() => setSelected((cur) => {
                  const n = new Set(cur);
                  files.forEach((f) => (allSelected ? n.delete(f.path) : n.add(f.path)));
                  return n;
                })} className="accent-cyan-400" data-testid="fs-select-all" />
                {q ? `Select all matches (${files.length})` : `Select all (${files.length})`}
              </label>
            )}
            {files.map((f) => (
              <label key={f.path} className="flex cursor-pointer items-center gap-2 px-3 py-2 text-sm hover:bg-white/5">
                <input type="checkbox" checked={selected.has(f.path)} onChange={() => toggle(f.path)} className="accent-cyan-400" />
                <Icon name={kind === "audio" ? "volume" : "film"} size={16} className="text-cyan-glow" />
                <span className="truncate">{f.name}</span>
                <span className="ml-auto shrink-0 text-xs text-mist-400">{formatBytes(f.size ?? 0)}</span>
              </label>
            ))}
            {listing && q && dirs.length === 0 && files.length === 0 && (listing.dirs.length > 0 || listing.files.length > 0) && (
              <p className="px-3 py-8 text-center text-sm text-mist-400">Nothing here matches “{query}”.</p>
            )}
            {listing && listing.dirs.length === 0 && listing.files.length === 0 && (
              <p className="px-3 py-8 text-center text-sm text-mist-400">No folders or supported {kind === "audio" ? "audio files (MP3, WAV, M4A, AAC)" : "videos"} here.</p>
            )}
          </div>
        </div>
      </div>
    </Modal>
  );
}
