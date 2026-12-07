import { useEffect, useRef, useState, type DragEvent } from "react";
import { urls } from "../../api/client";
import type { AudioItem, Clip, Media, Timeline } from "../../api/types";
import { Icon } from "../../components/Icon";
import { ConfirmDialog } from "../../components/Modal";
import { Tooltip } from "../../components/Tooltip";
import { formatTime } from "../../state/format";
import { clipDuration, maxTransition, rangeToClips, transitionLabel } from "../../state/timeline";

export const MEDIA_DRAG = "application/x-clipship-media";
const CLIP_DRAG = "application/x-clipship-clip";

/**
 * What is being dragged inside the app. Safari hides custom drag types (and getData) until the drop,
 * so the app keeps its own record instead of relying on dataTransfer alone.
 */
export const dragState: { kind: "media" | "clip" | null; id: string | null } = { kind: null, id: null };
export function startDrag(e: DragEvent, kind: "media" | "clip", id: string) {
  dragState.kind = kind;
  dragState.id = id;
  e.dataTransfer.setData(kind === "media" ? MEDIA_DRAG : CLIP_DRAG, id);
  e.dataTransfer.setData("text/plain", `clipship:${kind}:${id}`); // some browsers only start a drag with text data
  e.dataTransfer.effectAllowed = kind === "media" ? "copy" : "move";
}
export function endDrag() {
  dragState.kind = null;
  dragState.id = null;
}

export function Storyboard({ timeline, media, duration, selectedClip, onSelect, onReorder, onDropMedia, onEditTransition, onTransitionDuration, onTrim, playhead, onSeek, onOp, onRemove, onClear, sceneOf, banner }: {
  timeline: Timeline;
  media: Record<string, Media>;
  duration: number;
  selectedClip: string | null;
  onSelect: (id: string | null) => void;
  onReorder: (ids: string[]) => void;
  onDropMedia: (mediaIds: string[], index: number) => void;
  onEditTransition: (clipId: string) => void;
  onRemove: (clipId: string) => void;
  onTransitionDuration: (clipId: string, duration: number) => void;
  onTrim: (clipId: string, inPoint: number, outPoint: number) => void;
  playhead: number | null;
  onSeek: (t: number) => void;
  onOp: (op: string, args: Record<string, unknown>, ok?: string) => void;
  onClear: () => void;
  sceneOf: (mediaId: string) => number | null;
  banner?: React.ReactNode;
}) {
  const [view, setView] = useState<"storyboard" | "timeline">("storyboard");
  const [dropAt, setDropAt] = useState<number | null>(null);
  const [confirmClear, setConfirmClear] = useState(false);
  const clips = timeline.tracks.video;

  const onDragStartClip = (e: DragEvent, id: string) => startDrag(e, "clip", id);

  const accept = (e: DragEvent) =>
    dragState.kind !== null || e.dataTransfer.types.includes(CLIP_DRAG) || e.dataTransfer.types.includes(MEDIA_DRAG);

  const handleDrop = (e: DragEvent, index: number) => {
    e.preventDefault();
    e.stopPropagation(); // handled here; don't let the panel add it a second time
    setDropAt(null);
    const clipId = e.dataTransfer.getData(CLIP_DRAG) || (dragState.kind === "clip" ? dragState.id : "");
    const mediaIds = e.dataTransfer.getData(MEDIA_DRAG) || (dragState.kind === "media" ? dragState.id : "");
    endDrag();
    if (clipId) {
      const ids = clips.map((c) => c.id).filter((x) => x !== clipId);
      const from = clips.findIndex((c) => c.id === clipId);
      ids.splice(index > from ? index - 1 : index, 0, clipId);
      if (ids.join() !== clips.map((c) => c.id).join()) onReorder(ids);
    } else if (mediaIds) {
      onDropMedia(mediaIds.split(","), index);
    }
  };

  const gap = (index: number) => (
    <div
      key={`gap${index}`}
      className={`h-full shrink-0 rounded-full transition-all ${dropAt === index ? "w-1.5 bg-cyan-glow" : "w-1.5 bg-transparent"}`}
      onDragOver={(e) => { if (accept(e)) { e.preventDefault(); setDropAt(index); } }}
      onDragLeave={() => setDropAt(null)}
      onDrop={(e) => handleDrop(e, index)}
    />
  );

  return (
    <section className="panel flex flex-col px-4 py-3" data-testid="storyboard"
      onDragOver={(e) => { if (accept(e)) e.preventDefault(); }}
      onDrop={(e) => { if (accept(e)) handleDrop(e, dropAt ?? clips.length); }}>
      <div className="mb-2 flex items-center gap-3">
        <div className="flex rounded-lg bg-ink-950/70 p-0.5 text-xs ring-1 ring-white/5">
          {(["storyboard", "timeline"] as const).map((v) => (
            <button key={v} onClick={() => setView(v)} className={`rounded-md px-2.5 py-1 capitalize ${view === v ? "bg-ink-700 text-mist-100" : "text-mist-400 hover:text-mist-100"}`}
              data-testid={`view-${v}`}>{v}</button>
          ))}
        </div>
        <span className="text-xs text-mist-400" data-testid="timeline-summary">
          {clips.length} clip{clips.length === 1 ? "" : "s"} · {formatTime(duration, true)}
        </span>
        {banner}
        {clips.length > 0 && (
          <button className="ml-auto text-[11px] text-mist-400 hover:text-red-300" onClick={() => setConfirmClear(true)} data-testid="clear-timeline">
            Clear timeline
          </button>
        )}
      </div>
      {confirmClear && (
        <ConfirmDialog title="Clear the timeline?" confirmLabel="Clear timeline" danger
          message={<>All {clips.length} clips, music and text leave the timeline. Your files stay in Media, and you can Undo this.</>}
          onCancel={() => setConfirmClear(false)} onConfirm={() => { setConfirmClear(false); onClear(); }} />
      )}

      {clips.length === 0 ? (
        <div className="flex h-28 items-center justify-center gap-3 rounded-xl border border-dashed border-white/10 text-sm text-mist-400">
          <Icon name="arrange" />
          Drag videos here from Media, or use “Add to timeline”.
        </div>
      ) : view === "storyboard" ? (
        <div className="flex h-28 items-stretch overflow-x-auto pb-1" data-testid="storyboard-strip">
          {clips.map((c, i) => {
            const m = media[c.mediaId];
            const scene = sceneOf(c.mediaId);
            return [
              gap(i),
              <div key={c.id} className="flex shrink-0 items-stretch">
                <div className="relative">
                <button
                  draggable
                  onDragStart={(e) => onDragStartClip(e, c.id)}
                  onDragEnd={endDrag}
                  onDragOver={(e) => { if (accept(e)) { e.preventDefault(); const r = e.currentTarget.getBoundingClientRect(); setDropAt(e.clientX < r.left + r.width / 2 ? i : i + 1); } }}
                  onDrop={(e) => handleDrop(e, dropAt ?? i)}
                  onClick={() => onSelect(selectedClip === c.id ? null : c.id)}
                  data-testid={`clip-${i}`}
                  className={`group relative w-36 overflow-hidden rounded-xl border text-left transition ${
                    selectedClip === c.id ? "border-cyan-glow/80 ring-2 ring-cyan-glow/25" : "border-white/5 hover:border-white/20"
                  }`}
                >
                  {c.kind === "card" ? (
                    <div className="flex h-20 items-center justify-center overflow-hidden px-2 text-center text-[10px] leading-tight" style={{ background: c.bgColor ?? "#000", color: c.style?.color ?? "#fff" }}>
                      <span className="line-clamp-3">{c.text}</span>
                    </div>
                  ) : m?.has_thumb ? <img src={urls.thumb(m.id)} alt="" className="h-20 w-full object-cover" draggable={false}
                    style={{ transform: c.rotate ? `rotate(${c.rotate}deg)` : undefined }} />
                    : <div className="h-20 bg-ink-900" />}
                  {c.kind === "freeze" && <span className="absolute left-1 top-1 rounded bg-blue-glow/80 px-1 text-[9px] font-medium text-white">FREEZE</span>}
                  {c.kind === "card" && <span className="absolute left-1 top-1 rounded bg-ink-950/80 px-1 text-[9px] font-medium text-cyan-glow">TITLE</span>}
                  {scene != null && c.kind === "video" && <span className="absolute left-1 top-1 rounded bg-ink-950/80 px-1 text-[9px] font-semibold text-cyan-glow">Scene {scene}</span>}
                  {c.speed !== 1 && <span className="absolute right-7 top-1 rounded bg-ink-950/80 px-1 text-[9px] text-mist-100">{c.speed}×</span>}
                  {c.audio.muted && m?.has_audio && <span className="absolute bottom-7 right-1 rounded bg-ink-950/80 p-0.5 text-mist-300"><Icon name="mute" size={10} /></span>}
                  <div className="flex items-center justify-between px-2 py-1 text-[10px]">
                    <span className="truncate text-mist-300">{c.kind === "card" ? "Title card" : m?.name ?? "Missing"}</span>
                    <span className="font-mono text-mist-400">{formatTime(clipDuration(c), true)}</span>
                  </div>
                </button>
                <button onClick={() => onRemove(c.id)} aria-label={`Remove clip ${i + 1} from the timeline`} title="Remove from the timeline (Delete key). The original file is not touched."
                  className="absolute right-1 top-1 z-10 flex h-5 w-5 items-center justify-center rounded-full bg-ink-950/85 text-mist-300 ring-1 ring-white/10 hover:bg-red-500/80 hover:text-white"
                  data-testid={`remove-clip-${i}`}>
                  <Icon name="x" size={11} />
                </button>
                </div>
                {i < clips.length - 1 && <TransitionChip clip={c} onClick={() => onEditTransition(c.id)} index={i} />}
              </div>,
            ];
          })}
          {gap(clips.length)}
        </div>
      ) : (
        <TimelineView clips={clips} media={media} selectedClip={selectedClip} onSelect={onSelect} onEditTransition={onEditTransition} onTransitionDuration={onTransitionDuration} onTrim={onTrim} playhead={playhead} onSeek={onSeek}
          audioItems={timeline.tracks.audio} onOp={onOp} onRemove={onRemove} />
      )}
    </section>
  );
}

function TransitionChip({ clip, onClick, index }: { clip: Clip; onClick: () => void; index: number }) {
  const t = clip.transitionOut;
  return (
    <Tooltip label={t ? `${transitionLabel(t.type)} · ${t.duration.toFixed(1)}s (click to change)` : "Add a transition"} side="top">
      <button onClick={onClick} data-testid={`transition-${index}`}
        className={`mx-1 my-auto flex h-8 w-8 items-center justify-center rounded-lg border text-[10px] transition ${
          t ? "border-cyan-glow/40 bg-cyan-glow/10 text-cyan-glow" : "border-white/10 text-mist-400 hover:border-cyan-glow/40 hover:text-cyan-glow"
        }`}>
        {t ? <Icon name="link" size={14} /> : <Icon name="plus" size={12} />}
      </button>
    </Tooltip>
  );
}

const NICE_STEPS = [0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600];

function TimelineView({ clips, media, selectedClip, playhead, onSeek, onSelect, onEditTransition, onTransitionDuration, onTrim, audioItems, onOp, onRemove }: {
  clips: Clip[]; media: Record<string, Media>; selectedClip: string | null;
  playhead: number | null; onSeek: (t: number) => void;
  audioItems: AudioItem[]; onOp: (op: string, args: Record<string, unknown>, ok?: string) => void; onRemove: (clipId: string) => void;
  onSelect: (id: string | null) => void; onEditTransition: (id: string) => void;
  onTransitionDuration: (clipId: string, duration: number) => void;
  onTrim: (clipId: string, inPoint: number, outPoint: number) => void;
}) {
  const scroller = useRef<HTMLDivElement>(null);
  const [boxW, setBoxW] = useState(800);
  const [zoom, setZoom] = useState(1);
  const [live, setLive] = useState<{ id: string; d: number } | null>(null);
  const [trim, setTrim] = useState<{ id: string; in: number; out: number } | null>(null);
  const [markIn, setMarkIn] = useState<number | null>(null);
  // Latest playhead position, updated straight away when the ruler is clicked (before the preview catches up).
  const pos = useRef<number | null>(playhead);
  useEffect(() => { pos.current = playhead; }, [playhead]);
  const [range, setRange] = useState<{ a: number; b: number } | null>(null);
  const [selAudio, setSelAudio] = useState<string | null>(null);
  const [audioLive, setAudioLive] = useState<{ id: string; start: number; in: number; out: number } | null>(null);
  const view = (c: Clip) => (trim?.id === c.id ? { ...c, in: trim.in, out: trim.out } : c);
  const baseTotal = clips.reduce((a, c) => a + clipDuration(c), 0) || 1;
  const total = clips.reduce((a, c) => a + clipDuration(view(c)), 0) || 1;

  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setBoxW(el.clientWidth));
    ro.observe(el);
    setBoxW(el.clientWidth);
    return () => ro.disconnect();
  }, []);

  // Zoom 1 = the whole video fits the window; zoom in to see and grab short clips.
  const pxPerSec = Math.max(4, ((boxW - 24) / baseTotal) * zoom);
  const widthPx = Math.max(boxW - 24, total * pxPerSec);
  const step = NICE_STEPS.find((st) => st * pxPerSec >= 70) ?? 600;
  const ticks = Array.from({ length: Math.floor(total / step) + 1 }, (_, i) => i * step);

  // I marks the start of a section at the playhead, O marks its end (like Filmora). Esc clears.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.metaKey || e.ctrlKey || e.altKey || document.querySelector('[role="dialog"]')
        || ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName) || t.isContentEditable) return;
      const k = e.key.toLowerCase();
      const ph = pos.current;
      if (k === "i" && ph != null) { setMarkIn(ph); setRange(null); }
      else if (k === "o" && ph != null) {
        const a = markIn ?? 0;
        if (Math.abs(ph - a) >= 0.05) setRange({ a: Math.min(a, ph), b: Math.max(a, ph) });
        setMarkIn(null);
      } else if (k === "escape") { setRange(null); setMarkIn(null); setSelAudio(null); }
      else if ((k === "delete" || k === "backspace") && selAudio) {
        e.stopImmediatePropagation();
        onOp("remove_audio", { audioId: selAudio, restoreOriginal: false }, "Audio removed");
        setSelAudio(null);
      }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [markIn, selAudio, onOp]);

  const rangeOp = (op: "mute_range" | "delete_range", ok: string) => {
    if (!range) return;
    const parts = rangeToClips(clips, range.a, range.b);
    if (!parts.length) return;
    onOp(op, { ranges: parts }, ok);
    setRange(null);
  };

  /** Drag an audio item to move it, or its edges to trim it. */
  const startAudioDrag = (e: React.PointerEvent, it: AudioItem, mode: "move" | "in" | "out") => {
    e.preventDefault();
    e.stopPropagation();
    setSelAudio(it.id);
    const x0 = e.clientX;
    const maxOut = media[it.mediaId]?.duration ?? it.out;
    let next = { id: it.id, start: it.start, in: it.in, out: it.out };
    const move = (ev: PointerEvent) => {
      const d = (ev.clientX - x0) / pxPerSec;
      if (mode === "move") next = { ...next, start: Math.max(0, Math.round((it.start + d) * 100) / 100) };
      else if (mode === "in") {
        const dd = Math.min(it.out - it.in - 0.1, Math.max(-it.in, -it.start, d));
        next = { ...next, in: Math.round((it.in + dd) * 100) / 100, start: Math.round((it.start + dd) * 100) / 100 };
      } else next = { ...next, out: Math.round(Math.max(it.in + 0.1, Math.min(maxOut, it.out + d)) * 100) / 100 };
      setAudioLive(next);
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      setAudioLive(null);
      if (next.start !== it.start || next.in !== it.in || next.out !== it.out)
        onOp("update_audio", { audioId: it.id, props: { start: next.start, in: next.in, out: next.out } });
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  // Keep the playhead in view while it moves.
  useEffect(() => {
    const el = scroller.current;
    if (!el || playhead == null || zoom <= 1) return;
    const x = playhead * pxPerSec;
    if (x < el.scrollLeft || x > el.scrollLeft + el.clientWidth - 40) el.scrollLeft = Math.max(0, x - 60);
  }, [playhead, pxPerSec, zoom]);

  /** Click or drag on the ruler to move the playhead. */
  const startScrub = (e: React.PointerEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const at = (x: number) => Math.min(total, Math.max(0, (x - rect.left) / pxPerSec));
    if (e.shiftKey) {
      // Shift-drag marks a section
      const a = at(e.clientX);
      setRange(null);
      const move = (ev: PointerEvent) => { const b = at(ev.clientX); if (Math.abs(b - a) >= 0.05) setRange({ a: Math.min(a, b), b: Math.max(a, b) }); };
      const up = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); };
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", up);
      return;
    }
    const go = (x: number) => { const t = at(x); pos.current = t; onSeek(t); };
    go(e.clientX);
    const move = (ev: PointerEvent) => go(ev.clientX);
    const up = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  /** Drag a clip's left or right edge to trim it (the original file is not changed). */
  const startTrim = (e: React.PointerEvent, c: Clip, side: "in" | "out") => {
    e.preventDefault();
    e.stopPropagation();
    const secPerPx = 1 / pxPerSec;
    const x0 = e.clientX;
    const maxOut = media[c.mediaId]?.duration ?? c.out;
    let next = { id: c.id, in: c.in, out: c.out };
    const move = (ev: PointerEvent) => {
      const delta = (ev.clientX - x0) * secPerPx * c.speed;
      next = side === "in"
        ? { ...next, in: Math.round(Math.min(c.out - 0.1, Math.max(0, c.in + delta)) * 100) / 100 }
        : { ...next, out: Math.round(Math.max(c.in + 0.1, Math.min(maxOut, c.out + delta)) * 100) / 100 };
      setTrim(next);
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      setTrim(null);
      if (next.in !== c.in || next.out !== c.out) onTrim(c.id, next.in, next.out);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  /** Drag either edge of a transition block to change its length (like Filmora). */
  const startResize = (e: React.PointerEvent, c: Clip, next: Clip, side: 1 | -1) => {
    e.preventDefault();
    e.stopPropagation();
    const start = c.transitionOut!.duration;
    const max = maxTransition(c, next);
    const x0 = e.clientX;
    let d = start;
    const move = (ev: PointerEvent) => {
      const delta = ((ev.clientX - x0) / pxPerSec) * 2 * side;
      d = Math.round(Math.min(max, Math.max(0.1, start + delta)) * 20) / 20;
      setLive({ id: c.id, d });
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      setLive(null);
      if (Math.abs(d - start) > 0.001) onTransitionDuration(c.id, d);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const selClip = clips.find((c) => c.id === selectedClip) ?? null;
  const zoomBy = (f: number) => setZoom((z) => Math.min(40, Math.max(1, Math.round(z * f * 100) / 100)));

  return (
    <div data-testid="timeline-view">
      <div className="mb-1 flex items-center gap-2 text-[11px] text-mist-400">
        {range ? (
          <div className="flex flex-wrap items-center gap-2" data-testid="tl-range-bar">
            <span className="font-medium text-amber-200">Section {formatTime(range.a, true)} – {formatTime(range.b, true)} ({formatTime(range.b - range.a, true)})</span>
            <button className="btn-outline px-2 py-0.5 text-[11px]" onClick={() => rangeOp("mute_range", "Section muted")} data-testid="tl-mute-range"><Icon name="mute" size={12} /> Mute section</button>
            <button className="btn-outline px-2 py-0.5 text-[11px] hover:text-red-300" onClick={() => rangeOp("delete_range", "Section cut out")} data-testid="tl-delete-range"><Icon name="scissors" size={12} /> Cut out section</button>
            <button className="hover:text-mist-100" onClick={() => setRange(null)}>Clear</button>
          </div>
        ) : selClip ? (
          <div className="flex flex-wrap items-center gap-2" data-testid="tl-clip-bar">
            <span className="max-w-40 truncate text-mist-200">{selClip.kind === "card" ? "Title card" : media[selClip.mediaId]?.name}</span>
            {selClip.kind === "video" && (
              <button className="btn-outline px-2 py-0.5 text-[11px]" title="Split at the playhead (S)" data-testid="tl-split"
                onClick={() => window.dispatchEvent(new KeyboardEvent("keydown", { key: "s" }))}><Icon name="scissors" size={12} /> Split (S)</button>
            )}
            {selClip.kind === "video" && media[selClip.mediaId]?.has_audio && !selClip.audio.muted && (
              <button className="btn-outline px-2 py-0.5 text-[11px]" data-testid="tl-detach"
                onClick={() => onOp("detach_audio", { clipId: selClip.id }, "Audio detached: it's now on the audio track below")}><Icon name="detach" size={12} /> Detach audio</button>
            )}
            {selClip.kind === "video" && (
              <button className="btn-outline px-2 py-0.5 text-[11px]" data-testid="tl-mute-clip"
                onClick={() => onOp("set_clip_props", { clipId: selClip.id, props: { audio: { muted: !selClip.audio.muted } } }, selClip.audio.muted ? "Clip sound on" : "Clip muted")}>
                <Icon name={selClip.audio.muted ? "volume" : "mute"} size={12} /> {selClip.audio.muted ? "Unmute" : "Mute"}
              </button>
            )}
            <button className="px-1 text-[11px] hover:text-red-300" onClick={() => onRemove(selClip.id)} data-testid="tl-delete-clip"><Icon name="trash" size={12} /> Delete</button>
          </div>
        ) : (
          <span>{markIn != null ? `Start marked at ${formatTime(markIn, true)}. Move the playhead and press O to mark the end.`
            : "Click the ruler to move the playhead · press I and O (or Shift-drag the ruler) to mark a section · drag clip edges to trim"}</span>
        )}
        <div className="ml-auto flex items-center gap-1.5">
          <button className="rounded px-1.5 text-sm hover:text-mist-100" onClick={() => zoomBy(1 / 1.5)} aria-label="Zoom out" data-testid="tl-zoom-out">−</button>
          <input type="range" min={0} max={Math.log(40)} step={0.01} value={Math.log(zoom)} aria-label="Zoom"
            onChange={(e) => setZoom(Math.round(Math.exp(Number(e.target.value)) * 100) / 100)} className="w-24 accent-cyan-400" data-testid="tl-zoom" />
          <button className="rounded px-1.5 text-sm hover:text-mist-100" onClick={() => zoomBy(1.5)} aria-label="Zoom in" data-testid="tl-zoom-in">+</button>
          <button className="rounded px-1.5 hover:text-mist-100" onClick={() => setZoom(1)} data-testid="tl-fit">Fit</button>
        </div>
      </div>
      <div ref={scroller} className="overflow-x-auto pb-1">
        <div className="relative px-3" style={{ width: widthPx + 24 }}>
          <div className="relative h-5 cursor-pointer select-none border-b border-white/5 text-[9px] text-mist-400" onPointerDown={startScrub} data-testid="tl-ruler">
            {ticks.map((t) => (
              <span key={t} className="absolute top-0 h-full border-l border-white/10 pl-1 font-mono" style={{ left: t * pxPerSec }}>
                {step < 1 ? formatTime(t, true) : formatTime(t)}
              </span>
            ))}
          </div>
          <div className="mt-2 flex h-16 gap-px">
            {clips.map((c, i) => {
              const m = media[c.mediaId];
              const thumb = c.kind !== "card" && m?.has_thumb ? urls.thumb(m.id) : null;
              return (
              <div key={c.id} className="group/clip relative h-full shrink-0" style={{ width: clipDuration(view(c)) * pxPerSec }}>
                {c.kind === "video" && (<>
                  <span onPointerDown={(e) => startTrim(e, c, "in")} title="Drag to trim the start" data-testid={`trim-left-${i}`}
                    className="absolute inset-y-0 left-0 z-20 flex w-2.5 cursor-ew-resize items-center justify-center rounded-l-md bg-ink-950/60 hover:bg-cyan-glow group-hover/clip:bg-cyan-glow/70">
                    <span className="h-5 w-px bg-white/70" />
                  </span>
                  <span onPointerDown={(e) => startTrim(e, c, "out")} title="Drag to trim the end" data-testid={`trim-right-${i}`}
                    className="absolute inset-y-0 right-0 z-20 flex w-2.5 cursor-ew-resize items-center justify-center rounded-r-md bg-ink-950/60 hover:bg-cyan-glow group-hover/clip:bg-cyan-glow/70">
                    <span className="h-5 w-px bg-white/70" />
                  </span>
                </>)}
                {trim?.id === c.id && (
                  <span className="absolute -top-6 left-1/2 z-30 -translate-x-1/2 whitespace-nowrap rounded bg-ink-950 px-1.5 py-0.5 font-mono text-[10px] text-cyan-glow ring-1 ring-cyan-glow/40">
                    {formatTime(trim.in, true)} – {formatTime(trim.out, true)} · {formatTime(clipDuration(view(c)), true)}
                  </span>
                )}
                <button onClick={() => onSelect(selectedClip === c.id ? null : c.id)} data-testid={`tl-clip-${i}`}
                  title={c.kind === "card" ? c.text : `${m?.name ?? ""} · ${formatTime(clipDuration(c), true)}`}
                  style={thumb ? { backgroundImage: `url("${thumb}")`, backgroundSize: "auto 100%", backgroundRepeat: "repeat-x" } : undefined}
                  className={`relative h-full w-full overflow-hidden rounded-md border text-left text-[10px] ${
                    selectedClip === c.id ? "border-cyan-glow ring-2 ring-cyan-glow/40" : "border-white/10 hover:border-white/30"} ${thumb ? "" : c.kind === "card" ? "bg-purple-500/20" : "bg-blue-glow/15"}`}>
                  <span className="absolute inset-x-0 top-0 truncate bg-gradient-to-b from-ink-950/90 to-transparent px-3 pb-2 pt-0.5 text-mist-100">
                    {c.kind === "card" ? `Title · ${c.text}` : `${c.kind === "freeze" ? "Freeze · " : ""}${m?.name ?? ""}`}
                  </span>
                  <span className="absolute bottom-0.5 right-3 rounded bg-ink-950/80 px-1 font-mono text-[9px] text-mist-200">{formatTime(clipDuration(view(c)), true)}</span>
                  {c.kind === "video" && c.audio.muted && m?.has_audio && (
                    <span className="absolute bottom-0.5 left-3 rounded bg-ink-950/80 p-0.5 text-mist-300" title="This clip's sound is off"><Icon name="mute" size={10} /></span>
                  )}
                </button>
                {c.kind === "video" && !c.audio.muted && (c.audio.muteRanges ?? []).map(([a, b], k) => (
                  <span key={k} role="button" data-testid={`tl-muted-${i}-${k}`}
                    onClick={(e) => { e.stopPropagation(); onOp("unmute_range", { ranges: [{ clipId: c.id, in: a, out: b }] }, "Sound back on for that section"); }}
                    title={`Muted ${formatTime(a, true)}–${formatTime(b, true)} of the original. Click to unmute.`}
                    className="absolute bottom-0 z-10 flex h-4 cursor-pointer items-center justify-center rounded-sm bg-[repeating-linear-gradient(45deg,rgba(248,113,113,.55)_0_4px,rgba(15,17,23,.7)_4px_8px)] text-red-100 ring-1 ring-red-400/70 hover:ring-2"
                    style={{ left: Math.max(0, (a - c.in) / c.speed) * pxPerSec, width: Math.max(6, ((b - a) / c.speed) * pxPerSec) }}>
                    <Icon name="mute" size={10} />
                  </span>
                ))}
                {c.transitionOut && clips[i + 1] && (() => {
                  const d = live?.id === c.id ? live.d : c.transitionOut.duration;
                  return (
                    <div className="absolute top-3 z-10 flex h-[calc(100%-24px)] translate-x-1/2 items-stretch" style={{ right: 0, width: Math.max(28, d * pxPerSec) }}
                      data-testid={`tl-transition-${i}`}>
                      <span className="w-1.5 cursor-ew-resize rounded-l bg-cyan-glow/70 hover:bg-cyan-glow" onPointerDown={(e) => startResize(e, c, clips[i + 1], -1)}
                        title="Drag to change the transition length" data-testid={`tl-transition-left-${i}`} />
                      <button onClick={() => onEditTransition(c.id)} className="flex flex-1 items-center justify-center overflow-hidden border-y border-cyan-glow/60 bg-ink-950/70 text-[9px] font-medium text-cyan-glow backdrop-blur"
                        title={`${transitionLabel(c.transitionOut.type)} · ${d.toFixed(2)}s. Click to change, drag the edges to resize.`}>
                        {d.toFixed(1)}s
                      </button>
                      <span className="w-1.5 cursor-ew-resize rounded-r bg-cyan-glow/70 hover:bg-cyan-glow" onPointerDown={(e) => startResize(e, c, clips[i + 1], 1)}
                        title="Drag to change the transition length" data-testid={`tl-transition-right-${i}`} />
                    </div>
                  );
                })()}
              </div>
            );})}
          </div>
          <div className="relative mt-1 h-9 rounded-md bg-ink-900/60" data-testid="tl-audio-lane" onClick={() => setSelAudio(null)}>
            {audioItems.length === 0 && (
              <span className="absolute inset-0 px-2 text-[10px] leading-9 text-mist-400">Audio track · each clip's sound plays with it. Select a clip and click Detach audio to edit its sound here; add music in Enhance.</span>
            )}
            {audioItems.map((it, j) => {
              const lv = audioLive?.id === it.id ? audioLive : it;
              const label = it.detachedFrom ? "Detached audio" : it.role === "music" ? "Music" : it.role === "replace" ? "Replacement audio" : "Narration";
              const col = it.detachedFrom ? "bg-teal-500/25 ring-teal-300/50" : it.role === "music" ? "bg-purple-500/25 ring-purple-300/50" : "bg-amber-500/20 ring-amber-300/50";
              return (
                <div key={it.id} data-testid={`tl-audio-${j}`}
                  onPointerDown={(e) => startAudioDrag(e, it, "move")} onClick={(e) => e.stopPropagation()}
                  title={`${label} · ${media[it.mediaId]?.name ?? ""}. Drag to move, drag the edges to trim, Delete to remove.`}
                  className={`group/au absolute inset-y-1 cursor-grab overflow-hidden rounded ring-1 ${col} ${selAudio === it.id ? "ring-2 ring-cyan-glow" : ""}`}
                  style={{ left: lv.start * pxPerSec, width: Math.max(8, (lv.out - lv.in) * pxPerSec) }}>
                  <span className="pointer-events-none absolute inset-0 truncate px-3 text-[10px] leading-7 text-mist-100">{label} · {media[it.mediaId]?.name}</span>
                  {(it.muteRanges ?? []).map(([a, b], k) => (
                    <span key={k} className="pointer-events-none absolute inset-y-0 bg-[repeating-linear-gradient(45deg,rgba(248,113,113,.5)_0_4px,transparent_4px_8px)]"
                      style={{ left: (a - lv.in) * pxPerSec, width: (b - a) * pxPerSec }} />
                  ))}
                  <span onPointerDown={(e) => startAudioDrag(e, it, "in")} className="absolute inset-y-0 left-0 w-2 cursor-ew-resize bg-white/10 hover:bg-cyan-glow" data-testid={`tl-audio-left-${j}`} />
                  <span onPointerDown={(e) => startAudioDrag(e, it, "out")} className="absolute inset-y-0 right-0 w-2 cursor-ew-resize bg-white/10 hover:bg-cyan-glow" data-testid={`tl-audio-right-${j}`} />
                  <button onPointerDown={(e) => e.stopPropagation()} aria-label="Remove this audio"
                    onClick={(e) => { e.stopPropagation(); onOp("remove_audio", { audioId: it.id, restoreOriginal: false }, "Audio removed"); }}
                    className="absolute right-2.5 top-0.5 hidden rounded bg-ink-950/80 p-0.5 text-mist-300 hover:text-red-300 group-hover/au:block" data-testid={`tl-audio-remove-${j}`}>
                    <Icon name="x" size={10} />
                  </button>
                </div>
              );
            })}
          </div>
          {range && (
            <div className="pointer-events-none absolute bottom-0 top-0 z-30 border-x-2 border-amber-300 bg-amber-300/15" data-testid="tl-range"
              style={{ left: 12 + range.a * pxPerSec, width: (range.b - range.a) * pxPerSec }} />
          )}
          {markIn != null && !range && (
            <div className="pointer-events-none absolute bottom-0 top-0 z-30 w-0.5 bg-amber-300" style={{ left: 12 + markIn * pxPerSec }} />
          )}
          {playhead != null && (
            <div className="pointer-events-none absolute bottom-0 top-0 z-40 w-px bg-red-400" style={{ left: 12 + Math.min(total, playhead) * pxPerSec }} data-testid="tl-playhead">
              <span className="absolute -left-[5px] top-0 h-2.5 w-2.5 rounded-sm bg-red-400" />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
