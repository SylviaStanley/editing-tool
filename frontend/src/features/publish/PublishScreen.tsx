import { useCallback, useEffect, useMemo, useState } from "react";
import { api, urls } from "../../api/client";
import type { ExportRecord, Platform, Project, Publication, PublishCheck, PublishTarget } from "../../api/types";
import { Icon } from "../../components/Icon";
import { useToast } from "../../components/Toasts";
import { formatBytes, formatTime } from "../../state/format";
import { AccountsDialog, PlatformBadge, platformName, useAccounts } from "./AccountsDialog";

const PLATFORMS: { id: Platform; label: string; hint: string }[] = [
  { id: "youtube", label: "YouTube", hint: "Video or Short on your channel" },
  { id: "instagram", label: "Instagram", hint: "Reel on a Professional account" },
  { id: "facebook", label: "Facebook", hint: "Reel on a Page (3 to 90 seconds)" },
];
const STEPS = ["Video", "Platforms", "Details", "Settings", "AI content", "Review"] as const;

interface Details { title: string; description: string; tags: string; hashtags: string }
interface Overrides { youtube: Partial<Details>; instagram: { caption?: string }; facebook: Partial<Details> }
interface Settings {
  privacy: "private" | "unlisted" | "public"; madeForKids: boolean; paidPromotion: boolean; ageRestricted: boolean;
  notifySubscribers: boolean; shareToFeed: boolean;
}

function joinText(...parts: (string | undefined)[]) {
  return parts.map((p) => (p ?? "").trim()).filter(Boolean).join("\n\n");
}

export function PublishScreen({ project, onClose, onExport, onProject, exportsVersion = 0 }: {
  project: Project; onClose: () => void; onExport: () => void; onProject?: (p: Project) => void; exportsVersion?: number;
}) {
  const toast = useToast();
  const { accounts, refresh } = useAccounts();
  const [step, setStep] = useState(0);
  const [exports, setExports] = useState<ExportRecord[] | null>(null);
  const [exportId, setExportId] = useState<string | null>(null);
  const [chosen, setChosen] = useState<Partial<Record<Platform, string>>>({});
  const [details, setDetails] = useState<Details>({ title: project.name, description: "", tags: "", hashtags: "" });
  const [ov, setOv] = useState<Overrides>({ youtube: {}, instagram: {}, facebook: {} });
  const [settings, setSettings] = useState<Settings>({ privacy: "private", madeForKids: false, paidPromotion: false, ageRestricted: false, notifySubscribers: true, shareToFeed: true });
  const [ai, setAi] = useState<boolean | null>(null); // never preselected
  const [check, setCheck] = useState<PublishCheck | null>(null);
  const [checking, setChecking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [pubs, setPubs] = useState<Publication[] | null>(null);
  const [showResults, setShowResults] = useState(false);
  const [accountsOpen, setAccountsOpen] = useState(false);
  const [progress, setProgress] = useState<Record<string, number>>({});

  const loadExports = useCallback(() => api.listExports(project.id).then((l) => {
    const ok = l.filter((x) => x.exists);
    setExports(ok);
    setExportId((cur) => (cur && ok.some((x) => x.id === cur) && exportsVersion === 0 ? cur : ok[0]?.id ?? null));
  }).catch(() => setExports([])), [project.id]);
  useEffect(() => { loadExports(); api.publications(project.id).then(setPubs).catch(() => {}); }, [loadExports, project.id, exportsVersion]);

  const exp = exports?.find((x) => x.id === exportId) ?? null;
  const platforms = (Object.keys(chosen) as Platform[]).filter((p) => chosen[p] !== undefined);

  const targets: PublishTarget[] = useMemo(() => platforms.map((p) => {
    const tags = (ov.youtube.tags ?? details.tags).split(",").map((t) => t.trim()).filter(Boolean);
    if (p === "youtube") {
      return { platform: p, accountId: chosen[p]!, metadata: {
        title: (ov.youtube.title ?? details.title).trim(), description: joinText(ov.youtube.description ?? details.description, details.hashtags),
        tags, privacy: settings.privacy, madeForKids: settings.madeForKids, paidPromotion: settings.paidPromotion,
        ageRestricted: settings.ageRestricted, notifySubscribers: settings.notifySubscribers } };
    }
    if (p === "instagram") {
      return { platform: p, accountId: chosen[p]!, metadata: { caption: ov.instagram.caption ?? joinText(details.description, details.hashtags), shareToFeed: settings.shareToFeed } };
    }
    return { platform: p, accountId: chosen[p]!, metadata: { title: (ov.facebook.title ?? details.title).trim(), description: joinText(ov.facebook.description ?? details.description, details.hashtags) } };
  }), [platforms, chosen, details, ov, settings]);

  // Live status while uploading
  const active = pubs?.some((p) => ["queued", "uploading", "processing"].includes(p.status));
  useEffect(() => {
    if (!active) return;
    const t = window.setInterval(async () => {
      const list = await api.publications(project.id).catch(() => null);
      if (!list) return;
      setPubs(list);
      const pr: Record<string, number> = {};
      await Promise.all(list.filter((p) => p.jobId && ["queued", "uploading", "processing"].includes(p.status)).map(async (p) => {
        const j = await api.job(p.jobId!).catch(() => null);
        if (j) pr[p.id] = j.progress;
      }));
      setProgress(pr);
    }, 1200);
    return () => window.clearInterval(t);
  }, [active, project.id]);

  useEffect(() => {
    if (step !== 5 || !exportId) return;
    setChecking(true);
    api.publishCheck(project.id, exportId, targets).then(setCheck).catch((e) => toast((e as Error).message, "error")).finally(() => setChecking(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step]);

  const hasErrors = !!check && Object.values(check.checks).some((items) => items?.some((i) => i.level === "error"));
  const canNext = [
    !!exp,
    platforms.length > 0 && platforms.every((p) => chosen[p]),
    !platforms.includes("youtube") || !!(ov.youtube.title ?? details.title).trim(),
    true,
    ai !== null,
    false,
  ][step];

  const approve = async () => {
    if (ai === null || !exportId) return;
    setBusy(true);
    try {
      const r = await api.publish(project.id, { exportId, targets, aiGenerated: ai, approved: true });
      setPubs(r.publications);
      setShowResults(true);
      const skipped = (r.results as { skipped?: string; platform: string }[]).filter((x) => x.skipped === "already_published");
      if (skipped.length) toast(`Already published to ${skipped.map((s) => platformName(s.platform)).join(", ")}, so it was not uploaded again.`, "info");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-30 flex flex-col bg-ink-950/95 backdrop-blur" data-testid="publish-screen">
      <header className="flex items-center gap-3 border-b border-white/5 px-6 py-4">
        <Icon name="send" className="text-cyan-glow" />
        <h1 className="text-lg font-semibold">Publish “{project.name}”</h1>
        <button className="btn-ghost ml-auto text-xs" onClick={() => setAccountsOpen(true)} data-testid="manage-accounts"><Icon name="link" size={14} /> Accounts</button>
        <button className="btn-ghost h-9 w-9 p-0" onClick={onClose} aria-label="Close publish"><Icon name="x" /></button>
      </header>
      <div className="grid min-h-0 flex-1 grid-cols-[220px_1fr] gap-6 px-6 py-5">
        <nav className="space-y-1">
          {STEPS.map((s, i) => (
            <button key={s} disabled={showResults || i > step} onClick={() => setStep(i)}
              className={`flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm ${!showResults && step === i ? "bg-cyan-glow/10 text-cyan-glow" : i < step ? "text-mist-200 hover:bg-white/5" : "text-mist-500"}`}>
              <span className={`flex h-5 w-5 items-center justify-center rounded-full text-[10px] ${i < step || showResults ? "bg-cyan-glow/20 text-cyan-glow" : "bg-ink-700"}`}>{i < step || showResults ? "✓" : i + 1}</span>{s}
            </button>
          ))}
          <div className={`flex items-center gap-2 rounded-lg px-3 py-2 text-sm ${showResults ? "bg-cyan-glow/10 text-cyan-glow" : "text-mist-500"}`}>
            <span className="flex h-5 w-5 items-center justify-center rounded-full bg-ink-700 text-[10px]">7</span>Results
          </div>
        </nav>
        <main className="flex min-h-0 flex-col">
          <div className="min-h-0 flex-1 overflow-y-auto pr-2">
            <div className="mx-auto max-w-2xl space-y-5 pb-6">
              {showResults ? <Results pubs={pubs ?? []} progress={progress} onRetry={async (id) => {
                try { await api.retryPublication(id); setPubs(await api.publications(project.id)); } catch (e) { toast((e as Error).message, "error"); }
              }} onCancel={(id) => api.cancelPublication(id)} /> : (<>
              {step === 0 && (
                <section className="space-y-3" data-testid="step-video">
                  <h2 className="text-base font-semibold">Which video do you want to publish?</h2>
                  {exports === null ? <p className="text-sm text-mist-400">Loading…</p> : exports.length === 0 ? (
                    <div className="panel space-y-3 p-5 text-sm">
                      <p className="text-mist-300">Export the video first. Publishing uploads an exported MP4 file.</p>
                      <button className="btn-primary" onClick={onExport} data-testid="publish-export-first"><Icon name="export" size={16} /> Export video</button>
                    </div>
                  ) : (
                    <div className="space-y-2">
                      {exports.map((x) => (
                        <label key={x.id} className={`flex cursor-pointer items-center gap-3 rounded-xl border p-3 ${exportId === x.id ? "border-cyan-glow/60 bg-cyan-glow/5" : "border-white/5"}`}>
                          <input type="radio" checked={exportId === x.id} onChange={() => setExportId(x.id)} className="accent-cyan-400" />
                          <video src={urls.exportFile(x.id)} className="h-14 w-24 rounded bg-black object-contain" preload="metadata" muted />
                          <span className="min-w-0 flex-1"><span className="block truncate text-sm">{x.fileName}</span>
                            <span className="text-xs text-mist-400">{x.width}×{x.height} · {formatTime(x.duration, true)} · {formatBytes(x.size_bytes)} · {new Date(x.created_at).toLocaleString()}</span></span>
                        </label>
                      ))}
                      <button className="btn-ghost text-xs" onClick={onExport}>Export a new version…</button>
                    </div>
                  )}
                  {pubs && pubs.length > 0 && <button className="text-xs text-cyan-glow hover:underline" onClick={() => setShowResults(true)}>See earlier publishing results ({pubs.length})</button>}
                </section>
              )}
              {step === 1 && (
                <section className="space-y-3" data-testid="step-platforms">
                  <h2 className="text-base font-semibold">Where should it go?</h2>
                  {PLATFORMS.map((p) => {
                    const list = accounts.filter((a) => a.platform === p.id);
                    const on = chosen[p.id] !== undefined;
                    return (
                      <div key={p.id} className={`rounded-xl border p-3 ${on ? "border-cyan-glow/60 bg-cyan-glow/5" : "border-white/5"}`}>
                        <label className="flex cursor-pointer items-center gap-3">
                          <input type="checkbox" checked={on} data-testid={`platform-${p.id}`} className="accent-cyan-400"
                            onChange={(e) => setChosen((c) => { const n = { ...c }; if (e.target.checked) n[p.id] = list.find((a) => a.status === "connected")?.id ?? ""; else delete n[p.id]; return n; })} />
                          <span className="flex-1"><span className="text-sm">{p.label}</span><span className="block text-[11px] text-mist-400">{p.hint}</span></span>
                        </label>
                        {on && (list.length === 0 ? (
                          <p className="mt-2 text-xs text-amber-300">No {p.label} account connected. <button className="underline" onClick={() => setAccountsOpen(true)}>Connect one</button></p>
                        ) : (
                          <select className="input mt-2 text-xs" value={chosen[p.id]} onChange={(e) => setChosen({ ...chosen, [p.id]: e.target.value })} data-testid={`account-select-${p.id}`}>
                            <option value="">Choose an account…</option>
                            {list.map((a) => <option key={a.id} value={a.id} disabled={a.status !== "connected"}>{a.name}{a.status !== "connected" ? " (reconnect needed)" : ""}</option>)}
                          </select>
                        ))}
                      </div>
                    );
                  })}
                </section>
              )}
              {step === 2 && (
                <section className="space-y-4" data-testid="step-details">
                  <h2 className="text-base font-semibold">Title, description and tags</h2>
                  <p className="text-xs text-mist-400">Used for every platform. Change any platform's version below if it needs something different.</p>
                  <Field label="Title" value={details.title} onChange={(v) => setDetails({ ...details, title: v })} max={100} testId="pub-title" />
                  <Field label="Description" value={details.description} onChange={(v) => setDetails({ ...details, description: v })} multiline max={5000} testId="pub-description" />
                  <Field label="Hashtags" value={details.hashtags} onChange={(v) => setDetails({ ...details, hashtags: v })} placeholder="#dinosaurs #shorts" hint="Added to the end of the description and caption." testId="pub-hashtags" />
                  {platforms.includes("youtube") && <Field label="Tags (YouTube, comma separated)" value={details.tags} onChange={(v) => setDetails({ ...details, tags: v })} placeholder="dinosaurs, animation" />}
                  {platforms.includes("youtube") && <Override label="YouTube" on={ov.youtube.title !== undefined || ov.youtube.description !== undefined}
                    onToggle={(on) => setOv({ ...ov, youtube: on ? { title: details.title, description: details.description } : {} })}>
                    <Field label="YouTube title" value={ov.youtube.title ?? ""} onChange={(v) => setOv({ ...ov, youtube: { ...ov.youtube, title: v } })} max={100} />
                    <Field label="YouTube description" value={ov.youtube.description ?? ""} onChange={(v) => setOv({ ...ov, youtube: { ...ov.youtube, description: v } })} multiline />
                  </Override>}
                  {platforms.includes("instagram") && <Override label="Instagram" on={ov.instagram.caption !== undefined}
                    onToggle={(on) => setOv({ ...ov, instagram: on ? { caption: joinText(details.description, details.hashtags) } : {} })}>
                    <Field label="Instagram caption" value={ov.instagram.caption ?? ""} onChange={(v) => setOv({ ...ov, instagram: { caption: v } })} multiline max={2200} />
                  </Override>}
                  {platforms.includes("facebook") && <Override label="Facebook" on={ov.facebook.title !== undefined || ov.facebook.description !== undefined}
                    onToggle={(on) => setOv({ ...ov, facebook: on ? { title: details.title, description: details.description } : {} })}>
                    <Field label="Facebook title" value={ov.facebook.title ?? ""} onChange={(v) => setOv({ ...ov, facebook: { ...ov.facebook, title: v } })} />
                    <Field label="Facebook description" value={ov.facebook.description ?? ""} onChange={(v) => setOv({ ...ov, facebook: { ...ov.facebook, description: v } })} multiline />
                  </Override>}
                </section>
              )}
              {step === 3 && (
                <section className="space-y-4" data-testid="step-settings">
                  <h2 className="text-base font-semibold">Settings</h2>
                  {platforms.includes("youtube") && (
                    <div className="panel space-y-3 p-4">
                      <PlatformBadge platform="youtube" />
                      <div className="flex gap-1">
                        {(["private", "unlisted", "public"] as const).map((v) => (
                          <button key={v} data-testid={`privacy-${v}`} onClick={() => setSettings({ ...settings, privacy: v })}
                            className={`flex-1 rounded-lg px-3 py-1.5 text-xs capitalize ${settings.privacy === v ? "bg-cyan-glow/15 text-cyan-glow ring-1 ring-cyan-glow/40" : "text-mist-300 hover:bg-white/5"}`}>{v}</button>
                        ))}
                      </div>
                      <YesNo label="Made for kids" value={settings.madeForKids} onChange={(v) => setSettings({ ...settings, madeForKids: v })} />
                      <YesNo label="Includes paid promotion" value={settings.paidPromotion} onChange={(v) => setSettings({ ...settings, paidPromotion: v })} />
                      <YesNo label="Age restriction (18+)" value={settings.ageRestricted} onChange={(v) => setSettings({ ...settings, ageRestricted: v })}
                        hint={settings.ageRestricted ? "YouTube's API can't set this. After upload you'll get a link to turn it on in YouTube Studio." : undefined} />
                      <YesNo label="Notify subscribers" value={settings.notifySubscribers} onChange={(v) => setSettings({ ...settings, notifySubscribers: v })} />
                    </div>
                  )}
                  {platforms.includes("instagram") && (
                    <div className="panel space-y-3 p-4">
                      <PlatformBadge platform="instagram" />
                      <YesNo label="Also show in the main profile grid" value={settings.shareToFeed} onChange={(v) => setSettings({ ...settings, shareToFeed: v })} />
                    </div>
                  )}
                  {platforms.includes("facebook") && (
                    <div className="panel space-y-2 p-4">
                      <PlatformBadge platform="facebook" />
                      <p className="text-xs text-mist-300">Audience: <b>Public</b>. Reels on a Page are always public.</p>
                    </div>
                  )}
                </section>
              )}
              {step === 4 && (
                <section className="space-y-4" data-testid="step-ai">
                  <h2 className="text-base font-semibold">Does this video contain AI-generated or AI-altered content?</h2>
                  <p className="text-xs text-mist-400">Required. Your answer is sent to every platform's AI-content label.</p>
                  <div className="grid grid-cols-2 gap-3" role="radiogroup" aria-label="AI-generated content">
                    {[{ v: true, l: "Yes" }, { v: false, l: "No" }].map((o) => (
                      <label key={o.l} className={`flex cursor-pointer items-center justify-center gap-2 rounded-xl border p-4 text-sm ${ai === o.v ? "border-cyan-glow/60 bg-cyan-glow/10 text-cyan-glow" : "border-white/10 hover:border-white/20"}`}>
                        <input type="radio" name="ai" checked={ai === o.v} onChange={() => setAi(o.v)} className="accent-cyan-400" data-testid={`ai-${o.l.toLowerCase()}`} />{o.l}
                      </label>
                    ))}
                  </div>
                </section>
              )}
              {step === 5 && (
                <section className="space-y-4" data-testid="step-review">
                  <h2 className="text-base font-semibold">Review</h2>
                  {exp && <p className="text-sm text-mist-300">Video: <b>{exp.fileName}</b> · {exp.width}×{exp.height} · {formatTime(exp.duration, true)}</p>}
                  <p className="text-sm text-mist-300">AI-generated or AI-altered content: <b>{ai ? "Yes" : "No"}</b></p>
                  {checking && <p className="text-xs text-mist-400">Checking platform requirements…</p>}
                  {targets.map((t) => (
                    <div key={t.platform} className="panel space-y-2 p-4" data-testid={`review-${t.platform}`}>
                      <div className="flex items-center gap-2"><PlatformBadge platform={t.platform} /><span className="text-sm">{accounts.find((a) => a.id === t.accountId && a.platform === t.platform)?.name}</span></div>
                      <dl className="grid grid-cols-[110px_1fr] gap-x-3 gap-y-1 text-xs">
                        {Object.entries(t.metadata).filter(([, v]) => v !== "" && !(Array.isArray(v) && !v.length)).map(([k, v]) => (
                          <div key={k} className="contents"><dt className="text-mist-400">{LABELS[k] ?? k}</dt><dd className="whitespace-pre-wrap break-words text-mist-200">{fmt(v)}</dd></div>
                        ))}
                      </dl>
                      {check?.checks[t.platform]?.map((i, n) => (
                        <p key={n} className={`rounded-lg px-2.5 py-1.5 text-xs ${i.level === "error" ? "bg-red-500/10 text-red-300" : i.level === "warning" ? "bg-amber-500/10 text-amber-200" : "bg-cyan-glow/5 text-mist-300"}`}>{i.message}</p>
                      ))}
                    </div>
                  ))}
                  {check && !check.video.vertical && (platforms.includes("instagram") || platforms.includes("facebook")) && (
                    <div className="flex items-center gap-3 rounded-xl border border-amber-400/20 bg-amber-500/5 p-3 text-xs text-amber-100">
                      <span className="flex-1">Reels look best in 9:16. Make a vertical version using your chosen fit method ({project.timeline.settings.aspect === "source" ? "blurred background" : project.timeline.settings.aspectMethod.replace("_", " ")}), then pick it in step 1.</span>
                      <button className="btn-outline px-3 py-1 text-xs" data-testid="make-vertical" onClick={async () => {
                        try {
                          const s = project.timeline.settings;
                          const p = await api.op(project.id, "set_settings", { settings: { aspect: "9:16", aspectMethod: s.aspect === "source" ? "fit_blur" : s.aspectMethod } });
                          onProject?.(p);
                          setStep(0);
                          onExport();
                        } catch (e) { toast((e as Error).message, "error"); }
                      }}>Make 9:16 version</button>
                    </div>
                  )}
                  <p className="text-xs text-mist-400">Nothing is uploaded until you press Approve & Publish.</p>
                </section>
              )}
              </>)}
            </div>
          </div>
          {!showResults && (
            <footer className="mx-auto flex w-full max-w-2xl items-center gap-2 border-t border-white/5 pt-4">
              {step > 0 && <button className="btn-ghost" onClick={() => setStep(step - 1)}>Back</button>}
              <div className="flex-1" />
              {step < 5 ? (
                <button className="btn-primary" disabled={!canNext} onClick={() => setStep(step + 1)} data-testid="publish-next">Continue</button>
              ) : (
                <button className="btn-primary" disabled={busy || checking || hasErrors || ai === null} onClick={approve} data-testid="approve-publish">
                  <Icon name="send" size={16} /> {busy ? "Starting…" : "Approve & Publish"}
                </button>
              )}
            </footer>
          )}
          {showResults && (
            <footer className="mx-auto flex w-full max-w-2xl justify-end gap-2 border-t border-white/5 pt-4">
              <button className="btn-ghost" onClick={() => { setShowResults(false); setStep(0); }}>Publish again</button>
              <button className="btn-primary" onClick={onClose}>Done</button>
            </footer>
          )}
        </main>
      </div>
      {accountsOpen && <AccountsDialog onClose={() => { setAccountsOpen(false); refresh(); }} onChanged={refresh} />}
    </div>
  );
}

const LABELS: Record<string, string> = {
  title: "Title", description: "Description", tags: "Tags", privacy: "Visibility", madeForKids: "Made for kids",
  paidPromotion: "Paid promotion", ageRestricted: "Age restriction", notifySubscribers: "Notify subscribers",
  caption: "Caption", shareToFeed: "Show in grid",
};
function fmt(v: unknown): string {
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (Array.isArray(v)) return v.join(", ");
  return String(v);
}

function Field({ label, value, onChange, multiline, max, placeholder, hint, testId }: {
  label: string; value: string; onChange: (v: string) => void; multiline?: boolean; max?: number; placeholder?: string; hint?: string; testId?: string;
}) {
  return (
    <label className="block space-y-1">
      <span className="flex justify-between"><span className="label">{label}</span>{max && <span className="text-[10px] text-mist-500">{value.length}/{max}</span>}</span>
      {multiline ? <textarea className="input min-h-24 text-sm" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} data-testid={testId} />
        : <input className="input text-sm" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} data-testid={testId} />}
      {hint && <span className="block text-[11px] text-mist-400">{hint}</span>}
    </label>
  );
}

function Override({ label, on, onToggle, children }: { label: string; on: boolean; onToggle: (on: boolean) => void; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-white/5 p-3">
      <label className="flex cursor-pointer items-center gap-2 text-xs text-mist-300">
        <input type="checkbox" checked={on} onChange={(e) => onToggle(e.target.checked)} className="accent-cyan-400" /> Use different text for {label}
      </label>
      {on && <div className="mt-3 space-y-3">{children}</div>}
    </div>
  );
}

function YesNo({ label, value, onChange, hint }: { label: string; value: boolean; onChange: (v: boolean) => void; hint?: string }) {
  return (
    <div>
      <div className="flex items-center justify-between text-sm">
        <span>{label}</span>
        <div className="flex rounded-lg bg-ink-900 p-0.5 text-xs">
          {[false, true].map((v) => (
            <button key={String(v)} onClick={() => onChange(v)} className={`rounded-md px-3 py-1 ${value === v ? "bg-ink-700 text-mist-100" : "text-mist-400"}`}>{v ? "Yes" : "No"}</button>
          ))}
        </div>
      </div>
      {hint && <p className="mt-1 text-[11px] text-amber-200">{hint}</p>}
    </div>
  );
}

const STATUS: Record<Publication["status"], string> = {
  queued: "Waiting", uploading: "Uploading", processing: "Processing on the platform", published: "Published", failed: "Failed", cancelled: "Cancelled",
};

function Results({ pubs, progress, onRetry, onCancel }: { pubs: Publication[]; progress: Record<string, number>; onRetry: (id: string) => void; onCancel: (id: string) => void }) {
  return (
    <section className="space-y-3" data-testid="publish-results">
      <h2 className="text-base font-semibold">Publishing results</h2>
      {pubs.length === 0 && <p className="text-sm text-mist-400">Nothing published yet.</p>}
      {pubs.map((p) => {
        const running = ["queued", "uploading", "processing"].includes(p.status);
        return (
          <div key={p.id} className="panel space-y-2 p-4" data-testid={`result-${p.platform}`}>
            <div className="flex items-center gap-2">
              <PlatformBadge platform={p.platform} />
              <span className="flex-1 truncate text-sm">{p.accountName ?? p.accountId} · <span className="text-mist-400">{p.fileName}</span></span>
              <span className={`text-xs ${p.status === "published" ? "text-emerald-300" : p.status === "failed" ? "text-red-300" : "text-mist-300"}`} data-testid="result-status">{STATUS[p.status]}</span>
            </div>
            {running && (
              <div className="flex items-center gap-2">
                <div className="h-1.5 flex-1 overflow-hidden rounded bg-ink-700"><div className="h-full bg-cyan-glow transition-all" style={{ width: `${Math.round((progress[p.id] ?? 0) * 100)}%` }} /></div>
                <span className="font-mono text-[11px] text-mist-400">{Math.round((progress[p.id] ?? 0) * 100)}%</span>
                <button className="text-xs text-mist-400 hover:text-red-300" onClick={() => onCancel(p.id)}>Cancel</button>
              </div>
            )}
            {p.remoteUrl && <a className="text-xs text-cyan-glow hover:underline" href={p.remoteUrl} target="_blank" rel="noreferrer">Open on {platformName(p.platform)} ↗</a>}
            {p.notes.map((n, i) => <p key={i} className="rounded-lg bg-amber-500/10 px-2.5 py-1.5 text-xs text-amber-200">{n}</p>)}
            {p.error && <p className="text-xs text-red-300">{p.error}</p>}
            {(p.status === "failed" || p.status === "cancelled") && (
              <button className="btn-outline px-3 py-1 text-xs" onClick={() => onRetry(p.id)} data-testid={`retry-${p.platform}`}>Retry {platformName(p.platform)}</button>
            )}
          </div>
        );
      })}
      <p className="text-[11px] text-mist-400">Retrying continues an interrupted upload and never posts the same video twice to the same account.</p>
    </section>
  );
}
