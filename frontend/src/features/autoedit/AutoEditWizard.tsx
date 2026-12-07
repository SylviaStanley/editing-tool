import { useEffect, useState } from "react";
import { api, urls } from "../../api/client";
import type { AudioMode, Media, Project, SceneScan, TransitionType } from "../../api/types";
import { Icon } from "../../components/Icon";
import { useToast } from "../../components/Toasts";
import { formatTime } from "../../state/format";
import { TRANSITIONS } from "../../state/timeline";
import { FileBrowser } from "../media/FileBrowser";

const STEPS = ["Folder", "Scenes", "Transition", "Enhance", "Create"] as const;

export function AutoEditWizard({ project, media, onMediaChanged, onBuilt }: {
  project: Project;
  media: Media[];
  onMediaChanged: () => void;
  onBuilt: (p: Project) => void;
}) {
  const toast = useToast();
  const [step, setStep] = useState(0);
  const [browser, setBrowser] = useState(false);
  const [scan, setScan] = useState<SceneScan | null>(null);
  const [busy, setBusy] = useState(false);
  const [type, setType] = useState<TransitionType>("crossfade");
  const [duration, setDuration] = useState(0.8);
  const [audioMode, setAudioMode] = useState<AudioMode>("crossfade");
  const [denoise, setDenoise] = useState<"" | "light" | "medium" | "strong">("");
  const [normalize, setNormalize] = useState(false);
  const [volumeMatch, setVolumeMatch] = useState(false);
  const [colorMatch, setColorMatch] = useState(false);
  const [aspect, setAspect] = useState<"" | "16:9" | "9:16" | "1:1">("");
  const videos = media.filter((m) => m.kind !== "audio");
  const byId = Object.fromEntries(media.map((m) => [m.id, m]));

  const refresh = async () => {
    try {
      setScan(await api.sceneScan(project.id));
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  useEffect(() => { if (step === 1) refresh(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [step, media.length]);

  const importFolder = async (folder: string) => {
    setBrowser(false);
    setBusy(true);
    try {
      const r = await api.importFolder(project.id, folder);
      onMediaChanged();
      if (r.errors.length) toast(r.errors.map((e) => e.error).join(" "), "error");
      toast(`Imported ${r.imported.length} clips`, "success");
      setStep(1);
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };

  const setScene = async (mediaId: string, raw: string) => {
    const n = raw.trim() === "" ? null : Number(raw);
    if (n !== null && (!Number.isInteger(n) || n < 1)) return toast("Scene numbers are whole numbers starting at 1.", "error");
    try {
      setScan(await api.setScene(project.id, mediaId, n));
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const build = async () => {
    setBusy(true);
    try {
      const p = await api.autoBuild(project.id, type === "none" ? null : { type, duration, audioMode }, {
        denoise: denoise || null, normalizeLoudness: normalize, volumeMatch, colorMatch, aspect: aspect || null,
      });
      onBuilt(p);
      toast(`Arranged ${p.timeline.tracks.video.length} scenes. Preview it, fix anything by hand, then export or publish.`, "success");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel flex min-h-0 flex-1 flex-col" data-testid="autoedit">
      <div className="flex items-center gap-4 border-b border-white/5 px-6 py-4">
        <div>
          <h2 className="text-base font-semibold">Auto Edit</h2>
          <p className="text-xs text-mist-400">Arranges clips named “Scene 1”, “Scene 2”… in order. Rule-based, no AI. Nothing is exported or published automatically.</p>
        </div>
        <ol className="ml-auto flex items-center gap-1 text-xs">
          {STEPS.map((s, i) => (
            <li key={s} className="flex items-center gap-1">
              <button disabled={i > step} onClick={() => setStep(i)}
                className={`rounded-full px-2.5 py-1 ${i === step ? "bg-cyan-glow/15 text-cyan-glow" : i < step ? "text-mist-100" : "text-mist-400"}`}>
                {i + 1}. {s}
              </button>
              {i < STEPS.length - 1 && <span className="text-ink-500">›</span>}
            </li>
          ))}
        </ol>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5 animate-fade-up" key={step}>
        {step === 0 && (
          <div className="mx-auto max-w-xl space-y-4 py-6 text-center">
            <span className="mx-auto flex w-fit rounded-2xl bg-cyan-glow/10 p-4 text-cyan-glow"><Icon name="folder" size={28} /></span>
            <h3 className="text-lg font-medium">Choose the folder with your scene clips</h3>
            <p className="text-sm text-mist-400">File names must include “Scene” and a number, like <code className="text-mist-300">Scene_1.mp4</code> or <code className="text-mist-300">Laboratory_Scene_6.mp4</code>. You can fix numbers in the next step without renaming files.</p>
            <div className="flex justify-center gap-3">
              <button className="btn-primary" onClick={() => setBrowser(true)} disabled={busy} data-testid="auto-choose-folder">
                <Icon name="folder" size={16} /> {busy ? "Importing…" : "Choose folder"}
              </button>
              <button className="btn-outline" disabled={!videos.length} onClick={() => setStep(1)} data-testid="auto-use-existing">
                Use the {videos.length} clip{videos.length === 1 ? "" : "s"} already here
              </button>
            </div>
          </div>
        )}

        {step === 1 && scan && (
          <div className="space-y-4">
            {scan.ok ? (
              <div className="flex items-center gap-2 rounded-xl bg-emerald-500/10 px-4 py-2.5 text-sm text-emerald-300" data-testid="scan-ok">
                <Icon name="check" /> {scan.items.length} scenes found, numbered 1 to {scan.items.length} with nothing missing.
              </div>
            ) : (
              <ul className="space-y-1.5 rounded-xl bg-amber-500/10 px-4 py-3 text-sm text-amber-100" data-testid="scan-errors">
                {scan.errors.map((e) => <li key={e} className="flex gap-2"><Icon name="alert" size={16} className="mt-0.5 shrink-0 text-amber-300" />{e}</li>)}
              </ul>
            )}
            <table className="w-full text-sm">
              <thead className="text-left text-[11px] uppercase tracking-wider text-mist-400">
                <tr><th className="py-1.5 font-medium">Clip</th><th className="font-medium">File</th><th className="font-medium">Length</th><th className="font-medium">Detected</th><th className="w-32 font-medium">Scene number</th></tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {scan.items.map((it) => {
                  const m = byId[it.mediaId];
                  return (
                    <tr key={it.mediaId} data-testid={`scene-row-${it.name}`}>
                      <td className="py-1.5 pr-3">
                        <div className="relative h-10 w-16 overflow-hidden rounded-md bg-ink-900">
                          {m?.has_thumb && <img src={urls.thumb(it.mediaId)} alt="" className="h-full w-full object-cover" />}
                          {it.scene != null && <span className="absolute bottom-0 left-0 rounded-tr bg-ink-950/85 px-1 text-[9px] font-semibold text-cyan-glow">S{it.scene}</span>}
                        </div>
                      </td>
                      <td className="truncate pr-3">{it.name}</td>
                      <td className="pr-3 font-mono text-xs text-mist-400">{m ? formatTime(m.duration, true) : ""}</td>
                      <td className="pr-3 text-xs">{it.detected != null ? `Scene ${it.detected}` : <span className="text-amber-300">{it.problem === "multiple" ? "Several numbers" : it.problem === "zero" ? "Scene 0" : "None"}</span>}</td>
                      <td>
                        <input type="number" min={1} defaultValue={it.override ?? it.detected ?? ""} key={`${it.mediaId}:${it.override}`}
                          className={`input w-24 py-1 font-mono text-xs ${it.override != null ? "border-cyan-glow/40" : ""}`}
                          aria-label={`Scene number for ${it.name}`}
                          onBlur={(e) => { const v = e.target.value; const cur = it.override ?? it.detected; if (String(cur ?? "") !== v) setScene(it.mediaId, v === String(it.detected ?? "") ? "" : v); }}
                          onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()} />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <p className="text-[11px] text-mist-400">Changing a number here only affects this project. Your files keep their names.</p>
          </div>
        )}

        {step === 2 && (
          <div className="space-y-5">
            <div className="grid grid-cols-3 gap-2">
              {TRANSITIONS.map((t) => {
                const disabled = t.id === "zoom" && !project.zoom_supported;
                return (
                  <button key={t.id} disabled={disabled} onClick={() => setType(t.id)} data-testid={`auto-tt-${t.id}`}
                    className={`rounded-xl border px-3 py-2.5 text-left text-sm disabled:opacity-35 ${type === t.id ? "border-cyan-glow/60 bg-cyan-glow/10" : "border-white/5 hover:border-white/20"}`}>
                    <div className="font-medium">{t.label}</div><div className="text-[11px] text-mist-400">{t.hint}</div>
                  </button>
                );
              })}
            </div>
            {type !== "none" && (
              <div className="grid grid-cols-2 gap-6">
                <label className="block space-y-2">
                  <span className="label">Duration · {duration.toFixed(2)}s</span>
                  <input type="range" className="seek w-full" min={0.2} max={2} step={0.05} value={duration} onChange={(e) => setDuration(Number(e.target.value))} />
                  <span className="block text-[11px] text-mist-400">Shortened automatically for very short clips.</span>
                </label>
                <label className="block space-y-2">
                  <span className="label">Audio during transitions</span>
                  <select className="input" value={audioMode} onChange={(e) => setAudioMode(e.target.value as AudioMode)}>
                    <option value="crossfade">Crossfade audio</option>
                    <option value="preserve">Keep all narration (hold frames)</option>
                    <option value="cut">Clean audio cut</option>
                  </select>
                </label>
              </div>
            )}
          </div>
        )}

        {step === 3 && (
          <div className="grid max-w-2xl grid-cols-2 gap-4 text-sm">
            <label className="panel flex flex-col gap-2 p-4">
              <span className="font-medium">Noise reduction</span>
              <select className="input" value={denoise} onChange={(e) => setDenoise(e.target.value as typeof denoise)} data-testid="auto-denoise">
                <option value="">Off</option><option value="light">Light</option><option value="medium">Medium</option><option value="strong">Strong</option>
              </select>
              <span className="text-[11px] text-mist-400">Reduces hiss and hum. Stronger levels can thin out voices.</span>
            </label>
            <label className="panel flex flex-col gap-2 p-4">
              <span className="font-medium">Aspect ratio</span>
              <select className="input" value={aspect} onChange={(e) => setAspect(e.target.value as typeof aspect)}>
                <option value="">Keep original</option><option value="16:9">16:9 landscape (YouTube)</option><option value="9:16">9:16 portrait (Reels/Shorts)</option><option value="1:1">1:1 square</option>
              </select>
              <span className="text-[11px] text-mist-400">Fills empty space with a blurred background. Change the method under Enhance.</span>
            </label>
            {([
              [normalize, setNormalize, "Normalise loudness", "Even overall volume, suited to social platforms.", "auto-normalize"],
              [volumeMatch, setVolumeMatch, "Match volume across clips", "Makes quiet and loud scenes sound similar.", "auto-volume"],
              [colorMatch, setColorMatch, "Match colours to Scene 1", "Evens out brightness and colour between scenes.", "auto-color"],
            ] as const).map(([v, set, label, hint, tid]) => (
              <label key={label} className="panel flex cursor-pointer items-start gap-3 p-4">
                <input type="checkbox" checked={v} onChange={(e) => set(e.target.checked)} className="mt-1 accent-cyan-400" data-testid={tid} />
                <span><span className="font-medium">{label}</span><span className="block text-[11px] text-mist-400">{hint}</span></span>
              </label>
            ))}
          </div>
        )}

        {step === 4 && scan && (
          <div className="mx-auto max-w-xl space-y-4 py-4">
            <h3 className="text-lg font-medium">Ready to arrange {scan.order.length} scenes</h3>
            <ul className="space-y-1 text-sm text-mist-300">
              <li>• Order: Scene 1 → Scene {scan.order.length}</li>
              <li>• Transition: {type === "none" ? "none" : `${TRANSITIONS.find((t) => t.id === type)?.label}, ${duration.toFixed(1)}s`}</li>
              <li>• Enhancements: {[denoise && `noise reduction (${denoise})`, normalize && "normalised loudness", volumeMatch && "volume matching", colorMatch && "colour matching", aspect && `aspect ${aspect}`].filter(Boolean).join(", ") || "none"}</li>
            </ul>
            {project.timeline.tracks.video.length > 0 && (
              <p className="rounded-lg bg-amber-500/10 px-3 py-2 text-xs text-amber-200">This replaces the current storyboard. You can undo it.</p>
            )}
            <p className="text-xs text-mist-400">You'll be taken to Manual Edit to preview and adjust. Nothing is exported or published until you choose to.</p>
          </div>
        )}
      </div>

      <div className="flex items-center justify-between border-t border-white/5 px-6 py-3">
        <button className="btn-ghost" disabled={step === 0} onClick={() => setStep(step - 1)}>Back</button>
        {step > 0 && step < 4 && (
          <button className="btn-primary" disabled={step === 1 && !scan?.ok} onClick={() => setStep(step + 1)} data-testid="auto-next">
            Continue
          </button>
        )}
        {step === 4 && (
          <button className="btn-primary" disabled={busy} onClick={build} data-testid="auto-build">
            {busy ? "Arranging…" : "Create editable project"}
          </button>
        )}
      </div>
      {browser && <FileBrowser folderOnly title="Choose your scenes folder" onClose={() => setBrowser(false)} onPickFolder={importFolder} />}
    </section>
  );
}
