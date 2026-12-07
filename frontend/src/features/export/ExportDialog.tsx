import { useEffect, useRef, useState } from "react";
import { api, urls } from "../../api/client";
import type { ExportEstimate, ExportQuality, ExportRecord, ExportResolution, ExportStart, Project } from "../../api/types";
import { Icon } from "../../components/Icon";
import { Modal } from "../../components/Modal";
import { formatBytes, formatTime, resolutionLabel } from "../../state/format";
import { FileBrowser } from "../media/FileBrowser";

const QUALITIES: { id: ExportQuality; label: string; detail: string }[] = [
  { id: "low", label: "Low", detail: "Up to 720p · smallest file, quickest export" },
  { id: "medium", label: "Medium", detail: "Up to 1080p · good balance" },
  { id: "high", label: "High", detail: "Up to 1080p · best quality (recommended)" },
];

const RESOLUTIONS: { id: ExportResolution; label: string }[] = [
  { id: "auto", label: "Match quality setting" }, { id: "720p", label: "720p" }, { id: "1080p", label: "1080p" },
  { id: "1440p", label: "1440p" }, { id: "2160p", label: "4K (2160p)" }, { id: "source", label: "Original size" },
];

type Phase = "setup" | "running" | "done" | "failed" | "cancelled";

function duration(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) return "–";
  const s = Math.round(sec);
  return s >= 3600 ? `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m` : s >= 60 ? `${Math.floor(s / 60)}m ${s % 60}s` : `${s}s`;
}

export function ExportDialog({ project, onClose }: { project: Project; onClose: () => void }) {
  const [quality, setQuality] = useState<ExportQuality>("high");
  const [resolution, setResolution] = useState<ExportResolution>("auto");
  const [estimate, setEstimate] = useState<ExportEstimate | null>(null);
  const [estimateError, setEstimateError] = useState<string | null>(null);
  const [name, setName] = useState<string | null>(null);
  const [folder, setFolder] = useState<string | null>(null);
  const [browse, setBrowse] = useState(false);
  const [phase, setPhase] = useState<Phase>("setup");
  const [started, setStarted] = useState<ExportStart | null>(null);
  const [progress, setProgress] = useState(0);
  const [startedAt, setStartedAt] = useState(0);
  const [now, setNow] = useState(Date.now());
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ExportRecord | null>(null);
  const [past, setPast] = useState<ExportRecord[]>([]);
  const poll = useRef<number | null>(null);

  useEffect(() => { api.listExports(project.id).then(setPast).catch(() => {}); }, [project.id]);

  useEffect(() => {
    let live = true;
    api.exportEstimate(project.id, quality, resolution).then((e) => {
      if (!live) return;
      setEstimate(e);
      setEstimateError(null);
      setName((n) => n ?? e.defaultName);
      setFolder((f) => f ?? e.defaultFolder);
    }).catch((e) => live && setEstimateError((e as Error).message));
    return () => { live = false; };
  }, [project.id, quality, resolution, project.current_rev]);

  useEffect(() => () => { if (poll.current) window.clearInterval(poll.current); }, []);

  const start = async () => {
    setError(null);
    try {
      const r = await api.startExport(project.id, { quality, resolution, folder: folder ?? undefined, filename: name ?? undefined });
      setStarted(r);
      setPhase("running");
      setProgress(0);
      setStartedAt(Date.now());
      poll.current = window.setInterval(async () => {
        setNow(Date.now());
        try {
          const j = await api.job(r.jobId);
          setProgress(j.progress);
          if (j.status === "done" || j.status === "failed" || j.status === "cancelled") {
            window.clearInterval(poll.current!);
            poll.current = null;
            if (j.status === "done") {
              const list = await api.listExports(project.id);
              setPast(list);
              setResult(list.find((x) => x.id === r.exportId) ?? null);
              setPhase("done");
            } else if (j.status === "failed") {
              setError(j.error ?? "The export failed.");
              setPhase("failed");
            } else setPhase("cancelled");
          }
        } catch { /* keep polling */ }
      }, 400);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const elapsed = (now - startedAt) / 1000;
  const eta = progress > 0.03 ? (elapsed * (1 - progress)) / progress : NaN;
  const footer =
    phase === "setup" ? (
      <>
        <button className="btn-ghost" onClick={onClose}>Cancel</button>
        <button className="btn-primary" onClick={start} disabled={!estimate || !name?.trim()} data-testid="start-export">
          <Icon name="export" size={16} /> Export
        </button>
      </>
    ) : phase === "running" ? (
      <button className="btn-danger" onClick={() => started && api.cancelJob(started.jobId)} data-testid="cancel-export">Cancel export</button>
    ) : phase === "done" ? (
      <>
        <button className="btn-ghost" onClick={() => { setPhase("setup"); setResult(null); }}>Export again</button>
        {result && <button className="btn-outline" onClick={() => api.revealExport(result.id).catch((e) => setError((e as Error).message))} data-testid="reveal-export">
          <Icon name="folder" size={16} /> Show in folder</button>}
        <button className="btn-primary" onClick={onClose}>Done</button>
      </>
    ) : (
      <>
        <button className="btn-ghost" onClick={onClose}>Close</button>
        <button className="btn-primary" onClick={() => setPhase("setup")}>Try again</button>
      </>
    );

  return (
    <Modal title="Export video" onClose={phase === "running" ? () => {} : onClose} footer={footer}>
      {phase === "setup" && (
        <div className="space-y-4" data-testid="export-setup">
          <label className="block space-y-1">
            <span className="label">File name</span>
            <div className="flex items-center gap-2">
              <input className="input" value={name ?? ""} onChange={(e) => setName(e.target.value)} maxLength={180} data-testid="export-name" />
              <span className="text-sm text-mist-400">.mp4</span>
            </div>
          </label>
          <div className="space-y-1">
            <span className="label">Save to</span>
            <div className="flex items-center gap-2">
              <div className="flex-1 truncate rounded-lg bg-ink-900 px-3 py-2 font-mono text-xs text-mist-300" title={folder ?? ""} data-testid="export-folder">{folder ?? "…"}</div>
              <button className="btn-outline px-3 py-1.5 text-xs" onClick={() => setBrowse(true)}>Change…</button>
            </div>
            <p className="text-[11px] text-mist-400">If a file with this name exists, a number is added. Nothing is ever overwritten.</p>
          </div>
          <div className="space-y-1.5">
            <span className="label">Quality</span>
            {QUALITIES.map((q) => (
              <label key={q.id} className={`flex cursor-pointer items-center gap-3 rounded-xl border px-3 py-2 ${quality === q.id ? "border-cyan-glow/60 bg-cyan-glow/5" : "border-white/5 hover:border-white/15"}`}>
                <input type="radio" name="quality" checked={quality === q.id} onChange={() => setQuality(q.id)} className="accent-cyan-400" data-testid={`quality-${q.id}`} />
                <span><span className="text-sm text-mist-100">{q.label}</span><span className="block text-[11px] text-mist-400">{q.detail}</span></span>
                {estimate?.options?.[q.id] && (
                  <span className="ml-auto text-right font-mono text-[10px] text-mist-400">
                    {estimate.options[q.id].width}×{estimate.options[q.id].height}<br />~{formatBytes(estimate.options[q.id].bytes)}
                  </span>
                )}
              </label>
            ))}
          </div>
          <label className="block space-y-1">
            <span className="label">Resolution</span>
            <select className="input" value={resolution} onChange={(e) => setResolution(e.target.value as ExportResolution)} data-testid="export-resolution">
              {RESOLUTIONS.map((r) => <option key={r.id} value={r.id}>{r.label}</option>)}
            </select>
            <span className="block text-[11px] text-mist-400">Never larger than your original clips, so nothing is blown up and blurred.</span>
          </label>
          <div className="rounded-xl bg-ink-900 px-3 py-2.5 text-xs" data-testid="export-estimate">
            {estimateError ? <span className="text-red-300">{estimateError}</span> : estimate ? (
              <>
                <div className="text-mist-100">
                  MP4 (H.264 + AAC) · {estimate.width}×{estimate.height} ({resolutionLabel(estimate.width, estimate.height)}) · {formatTime(estimate.duration)} · about {formatBytes(estimate.bytes)}
                </div>
                {estimate.capped && (
                  <div className="mt-1 text-amber-200" data-testid="export-capped">
                    Your clips are {resolutionLabel(estimate.width, estimate.height)}, so this exports at {estimate.width}×{estimate.height} instead of {estimate.requested}.
                    Exporting larger would only blow the picture up and blur it.
                  </div>
                )}
                {estimate.fastPath && <div className="mt-1 text-cyan-glow">No edits detected, so the original is copied directly: fast and without quality loss.</div>}
                <div className="mt-1 text-mist-400">No watermark.</div>
              </>
            ) : "Calculating…"}
          </div>
          {error && <p className="rounded-lg bg-red-500/10 px-3 py-2 text-xs text-red-300">{error}</p>}
          {past.length > 0 && (
            <details className="text-xs text-mist-400">
              <summary className="cursor-pointer">Previous exports ({past.length})</summary>
              <ul className="mt-1.5 space-y-1">
                {past.slice(0, 8).map((x) => (
                  <li key={x.id} className="flex items-center gap-2">
                    <span className={`flex-1 truncate ${x.exists ? "text-mist-300" : "line-through"}`} title={x.path}>{x.fileName}</span>
                    <span>{x.quality}</span>
                    {x.exists && <button className="text-cyan-glow hover:underline" onClick={() => api.revealExport(x.id)}>Show</button>}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}
      {phase === "running" && started && (
        <div className="space-y-3 py-2" data-testid="export-running">
          <div className="text-sm text-mist-100">Exporting <span className="font-medium">{started.fileName}</span>{started.fastPath ? " (fast copy)" : ""}</div>
          <div className="h-2 overflow-hidden rounded bg-ink-700">
            <div className="h-full bg-gradient-to-r from-blue-glow to-cyan-glow transition-all" style={{ width: `${Math.round(progress * 100)}%` }} />
          </div>
          <div className="flex justify-between font-mono text-xs text-mist-300">
            <span data-testid="export-percent">{Math.round(progress * 100)}%</span>
            <span>Elapsed {duration(elapsed)} · Remaining {Number.isNaN(eta) ? "estimating…" : `about ${duration(eta)}`}</span>
          </div>
          <p className="text-[11px] text-mist-400">You can keep this window open. Your original clips are not changed.</p>
        </div>
      )}
      {phase === "done" && (
        <div className="space-y-3" data-testid="export-done">
          <div className="flex items-center gap-2 text-sm text-emerald-300"><Icon name="check" size={18} /> Export finished</div>
          {result ? (
            <>
              <video src={urls.exportFile(result.id)} controls className="max-h-56 w-full rounded-lg bg-black" data-testid="export-video" />
              <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
                <dt className="text-mist-400">File</dt><dd className="truncate text-mist-100" data-testid="export-file">{result.fileName}</dd>
                <dt className="text-mist-400">Folder</dt><dd className="truncate font-mono text-mist-300" title={result.folder}>{result.folder}</dd>
                <dt className="text-mist-400">Video</dt><dd className="text-mist-300">{result.width}×{result.height} · {formatTime(result.duration, true)} · {formatBytes(result.size_bytes)}</dd>
              </dl>
            </>
          ) : <p className="text-xs text-mist-400">Saved as {started?.path}</p>}
          {error && <p className="text-xs text-red-300">{error}</p>}
        </div>
      )}
      {phase === "failed" && (
        <div className="space-y-2" data-testid="export-failed">
          <div className="flex items-center gap-2 text-sm text-red-300"><Icon name="alert" size={18} /> The export didn't finish</div>
          <p className="text-xs text-mist-300">{error}</p>
          <p className="text-[11px] text-mist-400">No partial file was left behind. Check that your clips are still in place and there's enough disk space.</p>
        </div>
      )}
      {phase === "cancelled" && <p className="text-sm text-mist-300" data-testid="export-cancelled">Export cancelled. No partial file was left behind.</p>}
      {browse && <FileBrowser folderOnly title="Choose export folder" onClose={() => setBrowse(false)} onPickFolder={(p) => { setFolder(p); setBrowse(false); }} />}
    </Modal>
  );
}
