import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../../api/client";
import type { Job, Media, Project } from "../../api/types";
import { Icon } from "../../components/Icon";
import { useToast } from "../../components/Toasts";
import { useJobs } from "../../state/useJobs";
import { instantSegments } from "../../state/timeline";
import { AutoEditWizard } from "../autoedit/AutoEditWizard";
import { MediaLibrary } from "../media/MediaLibrary";
import { PreviewPlayer, type PreviewSource } from "../preview/PreviewPlayer";
import { SystemCheckDialog } from "../system/SystemCheck";
import { ArrangePanel, FixPanel, type PanelProps } from "./panels";
import { EnhancePanel } from "./EnhancePanel";
import { ExportDialog } from "../export/ExportDialog";
import { PublishScreen } from "../publish/PublishScreen";
import { features } from "../../state/features";
import { QuickActions } from "./QuickActions";
import { Storyboard } from "./Storyboard";
import { TopBar } from "./TopBar";
import { TransitionDialog } from "./TransitionDialog";

export function Workspace({ projectId, onOpenProject }: { projectId: string; onOpenProject: (id: string | null) => void }) {
  const toast = useToast();
  const [project, setProject] = useState<Project | null>(null);
  const [media, setMedia] = useState<Media[]>([]);
  const [selectedMedia, setSelectedMedia] = useState<string | null>(null);
  const [selectedClip, setSelectedClip] = useState<string | null>(null);
  const [mode, setMode] = useState<"manual" | "auto">("manual");
  const [system, setSystem] = useState(false);
  const [notFound, setNotFound] = useState(false);
  const [view, setView] = useState<"selection" | "project">("selection");
  const [rendered, setRendered] = useState<{ previewId: string; label: string } | null>(null);
  const [rendering, setRendering] = useState<{ jobId: string; previewId: string; label: string } | null>(null);
  const [transitionFor, setTransitionFor] = useState<string | null>(null);
  const playhead = useRef<number | null>(null);
  const [seekReq, setSeekReq] = useState<{ t: number; n: number } | null>(null);
  const [exporting, setExporting] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [publishKey, setPublishKey] = useState(0);
  const [, force] = useState(0);

  const loadMedia = useCallback(async () => {
    try {
      setMedia(await api.listMedia(projectId));
    } catch (e) {
      toast((e as Error).message, "error");
    }
  }, [projectId, toast]);

  useEffect(() => {
    api.getProject(projectId).then(setProject).catch(() => setNotFound(true));
    loadMedia();
  }, [projectId, loadMedia]);

  const jobs = useJobs(projectId, (job: Job) => {
    if (job.status === "failed" && job.type !== "export") toast(job.error ?? "A background task failed.", "error");
    if (rendering && job.id === rendering.jobId) {
      if (job.status === "done") setRendered({ previewId: rendering.previewId, label: rendering.label });
      setRendering(null);
    }
    if (job.type === "derive") loadMedia();
  });
  const renderJob = rendering ? jobs.find((j) => j.id === rendering.jobId) : undefined;

  const act = async (fn: () => Promise<Project>, ok?: string) => {
    try {
      setProject(await fn());
      setRendered(null);
      if (ok) toast(ok, "success");
      return true;
    } catch (e) {
      toast((e as Error).message, "error");
      return false;
    }
  };
  const apply = useCallback(
    (op: string, args: Record<string, unknown> = {}, ok?: string) => act(() => api.op(projectId, op, args), ok),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [projectId],
  );

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT") return;
      const mod = e.metaKey || e.ctrlKey;
      if (mod && e.key.toLowerCase() === "s") { e.preventDefault(); act(() => api.saveProject(projectId), "Project saved"); }
      else if (mod && e.key.toLowerCase() === "z" && e.shiftKey) { e.preventDefault(); act(() => api.redo(projectId)); }
      else if (mod && e.key.toLowerCase() === "z") { e.preventDefault(); act(() => api.undo(projectId)); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const mediaById = useMemo(() => Object.fromEntries(media.map((m) => [m.id, m])), [media]);
  const timeline = project?.timeline;
  const clips = timeline?.tracks.video ?? [];
  const clipIndex = clips.findIndex((c) => c.id === selectedClip);
  const clip = clipIndex >= 0 ? clips[clipIndex] : null;
  useEffect(() => { if (selectedClip && clipIndex < 0) setSelectedClip(null); }, [selectedClip, clipIndex]);

  // Delete / Backspace removes the selected clip from the timeline (undoable; files are never touched).
  useEffect(() => {
    if (!selectedClip) return;
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if ((e.key !== "Delete" && e.key !== "Backspace") || document.querySelector('[role="dialog"]')
        || ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName) || t.isContentEditable) return;
      e.preventDefault();
      apply("remove_clip", { clipId: selectedClip }, "Clip removed from the timeline (Undo to bring it back)");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selectedClip, apply]);

  const sceneOf = useCallback((mid: string) => {
    const o = timeline?.sceneOverrides?.[mid];
    return o ?? mediaById[mid]?.scene_no ?? null;
  }, [timeline, mediaById]);

  const source: PreviewSource = useMemo(() => {
    if (rendered) return { kind: "rendered", ...rendered };
    if (view === "project" && clips.length) return { kind: "sequence", segments: instantSegments(timeline!), media: mediaById };
    if (clip && mediaById[clip.mediaId]) return { kind: "clip", clip, media: mediaById[clip.mediaId] };
    const sm = selectedMedia ? mediaById[selectedMedia] : undefined;
    if (sm) return { kind: "media", media: sm };
    if (clips.length) return { kind: "sequence", segments: instantSegments(timeline!), media: mediaById };
    return { kind: "empty" };
  }, [rendered, view, clips, clip, mediaById, selectedMedia, timeline]);

  // S splits the selected clip at the preview playhead (like Filmora's split shortcut).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.key.toLowerCase() !== "s" || e.metaKey || e.ctrlKey || e.altKey || document.querySelector('[role="dialog"]')
        || ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName) || t.isContentEditable) return;
      const c = clips.find((x) => x.id === selectedClip);
      const ph = source.kind === "clip" && source.clip.id === c?.id ? playhead.current : null;
      if (!c || c.kind !== "video") return;
      e.preventDefault();
      if (ph == null || ph <= c.in + 0.05 || ph >= c.out - 0.05) {
        toast("Move the preview playhead inside the selected clip, then press S to split.", "info");
        return;
      }
      apply("split_clip", { clipId: c.id, at: ph }, "Clip split");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [clips, selectedClip, source, apply, toast]);

  const renderPreview = async (kind: "project" | "transition" = "project", clipId?: string) => {
    try {
      const r = await api.renderPreview(projectId, kind, clipId);
      const label = kind === "transition" ? "Transition preview" : "Rendered preview";
      if (r.ready) setRendered({ previewId: r.previewId, label });
      else setRendering({ jobId: r.jobId!, previewId: r.previewId, label });
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  if (notFound) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-4 text-mist-300">
        <p>That project doesn't exist anymore.</p>
        <button className="btn-primary" onClick={() => onOpenProject(null)}>Back to projects</button>
      </div>
    );
  }
  if (!project || !timeline) return <div className="flex h-full items-center justify-center text-sm text-mist-400">Opening project…</div>;

  const timelinePlayhead = source.kind === "sequence" ? playhead.current ?? 0 : 0;
  // Where the playhead sits on the Timeline view (seconds from the start of the video).
  const timelineMarker = (() => {
    if (source.kind === "sequence") return playhead.current ?? 0;
    if (source.kind === "clip" && playhead.current != null) {
      const seg = instantSegments(timeline).find((g) => g.clip.id === source.clip.id);
      if (!seg) return null;
      const c = source.clip;
      return seg.start + Math.min(seg.dur, Math.max(0, (playhead.current - c.in) / (c.speed || 1)));
    }
    return null;
  })();
  const st = timeline.settings;
  const aspectGuide = st.aspect === "16:9" ? 16 / 9 : st.aspect === "9:16" ? 9 / 16 : st.aspect === "1:1" ? 1
    : st.aspect === "custom" && st.width && st.height ? st.width / st.height : null;

  /** Adds videos to the timeline, skipping ones already there (repeat a clip on purpose with Duplicate). */
  function addMedia(ids: string[], index?: number) {
    const onTimeline = new Set(clips.filter((c) => c.kind === "video").map((c) => c.mediaId));
    const fresh = ids.filter((id) => !onTimeline.has(id));
    const skipped = ids.length - fresh.length;
    if (!fresh.length) {
      toast(ids.length === 1 ? "That video is already on the timeline. To repeat it on purpose, select the clip and use Duplicate in Arrange."
        : "Those videos are already on the timeline.", "info");
      return;
    }
    const msg = fresh.length > 1 ? `Added ${fresh.length} clips` : "Added to timeline";
    apply("add_clips", { mediaIds: fresh, ...(index !== undefined ? { index } : {}) }, skipped ? `${msg} (${skipped} already on the timeline were skipped)` : msg);
  }

  const panelProps: PanelProps = {
    project, clip, clipIndex, media: mediaById,
    playhead: source.kind === "clip" ? playhead.current : null,
    apply, onEditTransition: setTransitionFor,
    onAddAll: () => {
      const ids = media.filter((m) => m.kind !== "audio" && m.status !== "error" && m.status !== "missing").map((m) => m.id);
      if (ids.length) addMedia(ids);
    },
  };

  const tClip = transitionFor ? clips.find((c) => c.id === transitionFor) : null;
  const tNext = tClip ? clips[clips.indexOf(tClip) + 1] : null;

  return (
    <div className="flex h-full flex-col">
      <TopBar
        project={project}
        mode={mode}
        onMode={setMode}
        onHome={() => onOpenProject(null)}
        onRename={(name) => act(() => api.renameProject(projectId, name))}
        onSave={() => act(() => api.saveProject(projectId), "Project saved")}
        onRestore={() => act(() => api.restoreProject(projectId), "Restored the last saved version")}
        onDuplicate={async () => {
          try {
            const p = await api.duplicateProject(projectId);
            toast("Project duplicated. You're now in the copy.", "success");
            onOpenProject(p.id);
          } catch (e) {
            toast((e as Error).message, "error");
          }
        }}
        onUndo={() => act(() => api.undo(projectId))}
        onRedo={() => act(() => api.redo(projectId))}
        onSystem={() => setSystem(true)}
        onExport={() => setExporting(true)}
        onPublish={() => setPublishing(true)}
        canExport={clips.length > 0}
      />
      <main className="grid min-h-0 flex-1 grid-cols-[minmax(240px,300px)_1fr_minmax(270px,320px)] grid-rows-[1fr_auto] gap-4 px-5 pb-5">
        <MediaLibrary
          projectId={projectId}
          media={media}
          jobs={jobs}
          selectedId={selectedMedia}
          onSelect={(id) => { setSelectedMedia(id); setSelectedClip(null); setView(id ? "selection" : "project"); setRendered(null); }}
          onChanged={() => { loadMedia(); api.getProject(projectId).then(setProject).catch(() => {}); }}
          onAddToTimeline={(ids) => addMedia(ids)}
          sceneOf={sceneOf}
        />
        {mode === "auto" ? (
          <div className="col-span-2 flex min-h-0 flex-col">
            <AutoEditWizard project={project} media={media}
              onMediaChanged={() => { loadMedia(); api.getProject(projectId).then(setProject).catch(() => {}); }}
              onBuilt={(p) => { setProject(p); setRendered(null); setMode("manual"); setView("project"); setSelectedClip(null); }} />
          </div>
        ) : (<>
        <div className="flex min-h-0 flex-col gap-2">
          <div className="flex items-center gap-2">
            <div className="flex rounded-lg bg-ink-950/70 p-0.5 text-xs ring-1 ring-white/5">
              <button onClick={() => { setView("selection"); setRendered(null); }} data-testid="view-selection"
                className={`rounded-md px-2.5 py-1 ${view === "selection" && !rendered ? "bg-ink-700 text-mist-100" : "text-mist-400 hover:text-mist-100"}`}>
                {clip ? "Selected clip" : "Selected file"}
              </button>
              <button onClick={() => { setView("project"); setRendered(null); }} disabled={!clips.length} data-testid="view-project"
                className={`rounded-md px-2.5 py-1 disabled:opacity-40 ${view === "project" && !rendered ? "bg-ink-700 text-mist-100" : "text-mist-400 hover:text-mist-100"}`}>
                Whole video
              </button>
            </div>
            <div className="ml-auto flex items-center gap-2">
              {rendering ? (
                <span className="flex items-center gap-2 text-xs text-mist-300" data-testid="rendering">
                  <span className="h-1.5 w-24 overflow-hidden rounded bg-ink-700">
                    <span className="block h-full bg-cyan-glow transition-all" style={{ width: `${Math.round((renderJob?.progress ?? 0) * 100)}%` }} />
                  </span>
                  {rendering.label}… {Math.round((renderJob?.progress ?? 0) * 100)}%
                  <button className="text-mist-400 hover:text-red-300" onClick={() => api.cancelJob(rendering.jobId)} aria-label="Cancel render"><Icon name="x" size={14} /></button>
                </span>
              ) : (
                <button className="btn-outline px-2.5 py-1 text-xs" disabled={!clips.length} onClick={() => renderPreview("project")}
                  title="Render the whole video exactly as it will export (transitions, crop, text, audio), at lower resolution" data-testid="render-preview">
                  <Icon name="sparkWand" size={14} /> Render accurate preview
                </button>
              )}
            </div>
          </div>
          <PreviewPlayer source={source} seekRequest={seekReq} aspectGuide={aspectGuide} onTime={(t) => { playhead.current = t; force((n) => (n + 1) % 1000000); }} />
        </div>
        <QuickActions panels={{
          arrange: <ArrangePanel {...panelProps} />,
          fix: <FixPanel {...panelProps} />,
          enhance: <EnhancePanel project={project} clip={clip} media={mediaById} apply={apply} setProject={setProject}
            onMediaChanged={() => { loadMedia(); api.getProject(projectId).then(setProject).catch(() => {}); }}
            playheadTimeline={timelinePlayhead} />,
          publish: (
            <div className="space-y-3" data-testid="publish-panel">
              <button className="btn-outline w-full" disabled={!clips.length} onClick={() => setExporting(true)}><Icon name="export" size={16} /> Export MP4…</button>
              {features.publishing && <button className="btn-primary w-full" onClick={() => setPublishing(true)}><Icon name="send" size={16} /> Publish…</button>}
              <p className="text-[11px] leading-relaxed text-mist-400">{features.publishing
                ? "Export saves the finished video on this computer. Publish uploads an export to YouTube, Instagram or Facebook after you review and approve it."
                : "Export saves the finished video as an MP4 on this computer, ready to upload wherever you like."}</p>
            </div>
          ),
        }} />
        </>)}
        <div className="col-span-3">
          <Storyboard
            timeline={timeline}
            media={mediaById}
            duration={project.duration}
            selectedClip={selectedClip}
            onSelect={(id) => { setSelectedClip(id); setView("selection"); setRendered(null); }}
            onReorder={(ids) => apply("reorder", { clipIds: ids })}
            onDropMedia={(ids, index) => addMedia(ids, index)}
            onTransitionDuration={(id, d) => {
              const c = clips.find((x) => x.id === id);
              if (c?.transitionOut) apply("set_transition", { clipId: id, transition: { ...c.transitionOut, duration: d } }, `Transition set to ${d.toFixed(2)}s`);
            }}
            playhead={timelineMarker}
            onOp={apply}
            onSeek={(t) => { playhead.current = t; setRendered(null); setView("project"); setSeekReq({ t, n: Date.now() + Math.random() }); }}
            onTrim={(id, a, b) => apply("trim_clip", { clipId: id, in: a, out: b }, "Clip trimmed")}
            onClear={() => apply("clear_timeline", {}, "Timeline cleared (Undo to bring it back)")}
            onRemove={(id) => apply("remove_clip", { clipId: id }, "Clip removed from the timeline (Undo to bring it back)")}
            onEditTransition={setTransitionFor}
            sceneOf={sceneOf}
          />
        </div>
      </main>
      {tClip && tNext && (
        <TransitionDialog
          clip={tClip} next={tNext} zoomSupported={project.zoom_supported}
          onClose={() => setTransitionFor(null)}
          onApply={async (t, preview) => {
            if (await apply("set_transition", { clipId: tClip.id, transition: t },
              t && !preview ? "Transition set. The quick preview shows cuts only; use Render accurate preview to see it." : undefined)) {
              setTransitionFor(null);
              if (preview) renderPreview("transition", tClip.id);
            }
          }}
          onApplyAll={async (t) => { if (await apply("set_all_transitions", { transition: t }, t ? "Applied to all clips" : "Removed all transitions")) setTransitionFor(null); }}
        />
      )}
      {system && <SystemCheckDialog onClose={() => setSystem(false)} />}
      {features.publishing && publishing && <PublishScreen exportsVersion={publishKey} project={project} onProject={setProject} onClose={() => setPublishing(false)} onExport={() => setExporting(true)} />}
      {exporting && <ExportDialog project={project} onClose={() => { setExporting(false); setPublishKey((k) => k + 1); }} />}
    </div>
  );
}
