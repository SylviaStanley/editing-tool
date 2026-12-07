import { useCallback, useEffect, useRef, useState } from "react";
import { urls } from "../../api/client";
import type { Clip, Media } from "../../api/types";
import { Icon } from "../../components/Icon";
import { IconButton, Tooltip } from "../../components/Tooltip";
import { aspectLabel, formatTime, resolutionLabel } from "../../state/format";
import { transitionLabel, type Segment } from "../../state/timeline";

export type PreviewSource =
  | { kind: "empty" }
  | { kind: "media"; media: Media }
  | { kind: "clip"; clip: Clip; media: Media }
  | { kind: "sequence"; segments: Segment[]; media: Record<string, Media> }
  | { kind: "rendered"; previewId: string; label: string };

export interface PlayerHandle { time: number }

/** Freeze frames and title cards hold for a fixed time instead of following the video clock. */
const held = (c?: Clip | null) => c?.kind === "freeze" || c?.kind === "card";

function cssFilter(c?: Clip): string | undefined {
  if (!c) return undefined;
  const { brightness, contrast, saturation } = c.color;
  if (brightness === 0 && contrast === 1 && saturation === 1) return undefined;
  return `brightness(${1 + brightness}) contrast(${contrast}) saturate(${saturation})`;
}

/**
 * One <video> element that can play: a library file, one timeline clip (its trimmed range),
 * the whole timeline as quick cuts ("instant preview"), or a rendered preview file.
 * Reports the playhead through onTime: source seconds for media/clip, timeline seconds otherwise.
 */
export function PreviewPlayer({ source, onTime, overlay, aspectGuide, seekRequest }: {
  source: PreviewSource;
  seekRequest?: { t: number; n: number } | null;
  onTime?: (t: number) => void;
  overlay?: React.ReactNode;
  aspectGuide?: number | null;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const wrap = useRef<HTMLDivElement>(null);
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [muted, setMuted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [segIdx, setSegIdx] = useState(0);
  const freezeClock = useRef<{ started: number; base: number } | null>(null);
  const pendingSeek = useRef<number | null>(null);

  const seq = source.kind === "sequence" ? source : null;
  const seg = seq?.segments[segIdx];
  const activeClip = source.kind === "clip" ? source.clip : seg?.clip;
  // Title cards have no file: keep the nearest clip's video loaded (paused, hidden behind the card).
  const srcMediaId = (idx: number): string | undefined => {
    if (!seq) return undefined;
    const segs = seq.segments;
    for (let d = 0; d < segs.length; d++) {
      for (const i of [idx - d, idx + d]) {
        const c = segs[i]?.clip;
        if (c && c.kind !== "card" && c.mediaId) return c.mediaId;
      }
    }
    return undefined;
  };
  const segMediaId = seg ? srcMediaId(segIdx) : undefined;
  const mediaForSrc =
    source.kind === "media" ? source.media
    : source.kind === "clip" ? source.media
    : segMediaId ? seq!.media[segMediaId] : undefined;
  const src =
    source.kind === "rendered" ? urls.preview(source.previewId)
    : mediaForSrc && mediaForSrc.preview_ready ? urls.play(mediaForSrc.id) : undefined;

  const sourceKey =
    source.kind === "media" ? `m${source.media.id}`
    : source.kind === "clip" ? `c${source.clip.id}:${source.clip.in}:${source.clip.out}:${source.clip.speed}`
    : source.kind === "sequence" ? `s${source.segments.map((s) => s.clip.id + s.dur).join(",")}`
    : source.kind === "rendered" ? `r${source.previewId}` : "e";

  // Reset when the source changes.
  useEffect(() => {
    setPlaying(false);
    setError(null);
    setSegIdx(0);
    freezeClock.current = null;
    if (source.kind === "clip") {
      setTime(source.clip.in);
      setDuration(source.clip.out);
    } else if (source.kind === "sequence") {
      setTime(0);
      setDuration(source.segments.reduce((a, s) => a + s.dur, 0));
    } else if (source.kind === "media") {
      setTime(0);
      setDuration(source.media.duration);
    } else {
      setTime(0);
      setDuration(0);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sourceKey]);

  const report = useCallback((t: number) => {
    setTime(t);
    onTime?.(t);
  }, [onTime]);

  // Position the element when a new clip/segment is loaded.
  const onLoaded = () => {
    const v = video.current;
    if (!v) return;
    if (source.kind === "rendered" && Number.isFinite(v.duration)) setDuration(v.duration);
    if (source.kind === "media" && Number.isFinite(v.duration)) setDuration(v.duration);
    if (activeClip) {
      v.playbackRate = held(activeClip) ? 1 : activeClip.speed;
      const local = pendingSeek.current;
      pendingSeek.current = null;
      v.currentTime = activeClip.in + (local ?? 0) * (held(activeClip) ? 0 : activeClip.speed);
      if (playing && !held(activeClip)) v.play().catch(() => {});
      if (held(activeClip)) v.pause();
    }
  };

  // Jump to a time requested from outside (clicking the Timeline ruler).
  const seekDone = useRef<number | null>(null);
  useEffect(() => {
    if (!seekRequest || seekDone.current === seekRequest.n || !seq) return;
    seekDone.current = seekRequest.n;
    const v = video.current;
    if (v && v.readyState >= 1) { seekTo(seekRequest.t); return; }
    const t = seekRequest.t;
    let idx = seq.segments.findIndex((g) => t < g.start + g.dur);
    if (idx < 0) idx = seq.segments.length - 1;
    const g = seq.segments[idx];
    if (!g) return;
    pendingSeek.current = Math.min(Math.max(0, t - g.start), g.dur);
    setSegIdx(idx);
    report(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seekRequest, sourceKey]);

  // Silent sections of the current clip (source seconds) are muted in the quick preview too.
  const srcTime = source.kind === "clip" ? time : seg && activeClip ? activeClip.in + (time - seg.start) * activeClip.speed : 0;
  const inMutedSection = !!activeClip?.audio.muteRanges?.some(([a, b]) => srcTime >= a && srcTime < b);

  // Playback clock for clip/sequence modes (handles trimmed ends and freeze frames).
  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    const tick = () => {
      const v = video.current;
      if (v) {
        if (source.kind === "clip") {
          if (v.currentTime >= source.clip.out - 0.03) {
            v.pause();
            v.currentTime = source.clip.out;
          }
          report(v.currentTime);
        } else if (seq && seg) {
          const c = seg.clip;
          let local: number;
          if (held(c)) {
            if (!freezeClock.current) freezeClock.current = { started: performance.now(), base: 0 };
            local = freezeClock.current.base + (performance.now() - freezeClock.current.started) / 1000;
          } else {
            local = (v.currentTime - c.in) / c.speed;
          }
          if (local >= seg.dur - 0.03 || (!held(c) && v.currentTime >= c.out - 0.03)) {
            freezeClock.current = null;
            if (segIdx < seq.segments.length - 1) {
              const nextIdx = segIdx + 1;
              const sameMedia = srcMediaId(nextIdx) === segMediaId;
              setSegIdx(nextIdx);
              if (sameMedia) {
                const n = seq.segments[nextIdx].clip;
                v.playbackRate = held(n) ? 1 : n.speed;
                v.currentTime = n.kind === "card" ? v.currentTime : n.in;
                if (held(n)) v.pause();
              }
            } else {
              v.pause();
              setPlaying(false);
            }
          } else {
            report(seg.start + local);
          }
        } else {
          report(v.currentTime);
        }
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, source, seq, seg, segIdx, report]);

  const toggle = () => {
    const v = video.current;
    if (!v) return;
    if (playing) {
      v.pause();
      setPlaying(false);
      if (freezeClock.current) {
        freezeClock.current = { started: 0, base: freezeClock.current.base + (performance.now() - freezeClock.current.started) / 1000 };
      }
      return;
    }
    // Restart from the beginning if at the end.
    if (source.kind === "clip" && v.currentTime >= source.clip.out - 0.05) v.currentTime = source.clip.in;
    if (seq && time >= duration - 0.05) {
      seekTo(0);
    }
    if (freezeClock.current) freezeClock.current = { started: performance.now(), base: freezeClock.current.base };
    setPlaying(true);
    if (!held(activeClip)) v.play().catch(() => setError("This video can't be played in the browser."));
  };

  const seekTo = (t: number) => {
    const v = video.current;
    if (!v) return;
    if (seq) {
      const idx = Math.max(0, seq.segments.findIndex((s) => t < s.start + s.dur) === -1 ? seq.segments.length - 1 : seq.segments.findIndex((s) => t < s.start + s.dur));
      const s = seq.segments[idx];
      const local = Math.min(Math.max(0, t - s.start), s.dur);
      freezeClock.current = held(s.clip) ? { started: performance.now(), base: local } : null;
      if (idx !== segIdx && srcMediaId(idx) !== segMediaId) {
        pendingSeek.current = local;
        setSegIdx(idx);
      } else {
        setSegIdx(idx);
        v.playbackRate = held(s.clip) ? 1 : s.clip.speed;
        if (s.clip.kind !== "card") v.currentTime = s.clip.in + (held(s.clip) ? 0 : local * s.clip.speed);
        if (held(s.clip)) v.pause();
      }
      report(t);
    } else {
      v.currentTime = t;
      report(t);
    }
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable) return;
      if (e.code === "Space" && video.current) {
        e.preventDefault();
        toggle();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const fullscreen = () => {
    if (document.fullscreenElement) document.exitFullscreen();
    else wrap.current?.requestFullscreen?.();
  };

  const minTime = source.kind === "clip" ? source.clip.in : 0;
  const canPlay = !!src && !(mediaForSrc && (mediaForSrc.status === "missing" || mediaForSrc.status === "error"));
  const rotate = activeClip?.rotate ?? 0;
  const info = source.kind === "media" ? source.media : source.kind === "clip" ? source.media : null;

  return (
    <section className="panel flex min-h-0 flex-1 flex-col overflow-hidden" data-testid="preview">
      <div ref={wrap} className="relative flex min-h-0 flex-1 items-center justify-center overflow-hidden bg-ink-950/80">
        {source.kind === "empty" ? (
          <div className="flex flex-col items-center gap-3 text-center text-mist-400">
            <span className="rounded-2xl bg-cyan-glow/5 p-5 text-cyan-glow/70"><Icon name="play" size={34} /></span>
            <p className="text-sm">Import a video and select it to preview</p>
          </div>
        ) : !canPlay ? (
          <div className="flex flex-col items-center gap-3 px-6 text-center text-sm text-mist-400">
            {mediaForSrc && (mediaForSrc.status === "missing" || mediaForSrc.status === "error") ? (
              <><Icon name="alert" size={28} className="text-red-300" /><span className="text-red-200">{mediaForSrc.error}</span></>
            ) : (
              <><span className="h-8 w-8 animate-spin rounded-full border-2 border-cyan-glow/30 border-t-cyan-glow" />
                Preparing a smooth preview copy… The original file is not changed.</>
            )}
          </div>
        ) : (
          <video
            key={src}
            ref={video}
            src={src}
            className="max-h-full max-w-full transition-transform duration-200"
            style={{
              transform: rotate ? `rotate(${rotate}deg)${rotate % 180 ? " scale(0.5625)" : ""}` : undefined,
              filter: source.kind === "rendered" ? undefined : cssFilter(activeClip),
            }}
            preload="auto"
            playsInline
            muted={muted || ((activeClip?.audio.muted ?? false) || inMutedSection) && source.kind !== "rendered" && source.kind !== "media"}
            onClick={toggle}
            onLoadedMetadata={onLoaded}
            onEnded={() => { if (!seq) setPlaying(false); }}
            onTimeUpdate={(e) => { if (!playing && !seq && source.kind !== "clip") report(e.currentTarget.currentTime); }}
            onError={() => setError("This video can't be played in the browser.")}
            data-testid="preview-video"
          />
        )}
        {activeClip?.kind === "card" && canPlay && (
          <div className="absolute inset-0 flex items-center justify-center p-[6%] text-center" data-testid="card-overlay"
            style={{ background: activeClip.bgColor ?? "#000", containerType: "size" }} onClick={toggle}>
            <span className="whitespace-pre-wrap leading-tight" style={{
              color: activeClip.style?.color ?? "#fff",
              fontWeight: activeClip.style?.bold ? 700 : 500,
              fontFamily: { Serif: "Georgia, serif", Mono: "ui-monospace, monospace", Rounded: "ui-rounded, system-ui" }[activeClip.style?.font ?? ""] ?? "system-ui, sans-serif",
              fontSize: `clamp(14px, ${((activeClip.style?.size ?? 72) / 1080) * 100}cqh, 96px)`,
            }}>{activeClip.text}</span>
          </div>
        )}
        {seq && canPlay && (() => {
          // Quick preview: show where transitions happen (approximate; the accurate preview renders them for real).
          for (const sg of seq.segments) {
            const tr = sg.clip.transitionOut;
            if (!tr || sg.index === seq.segments.length - 1) continue;
            const b = sg.start + sg.dur;
            if (Math.abs(time - b) >= tr.duration / 2) continue;
            const p = (time - (b - tr.duration / 2)) / tr.duration;
            const strength = 1 - Math.abs(2 * p - 1);
            const dip = tr.type === "fade_black" ? "#000" : tr.type === "fade_white" ? "#fff" : null;
            return (
              <div className="pointer-events-none absolute inset-0 flex items-end justify-center pb-4" data-testid="transition-overlay"
                style={{ background: dip ?? `rgba(8,12,20,${0.55 * strength})`, opacity: dip ? strength : 1 }}>
                <span className="rounded-md bg-ink-950/80 px-2 py-0.5 text-[11px] text-cyan-glow" style={{ opacity: dip ? 1 : 1 }}>
                  {transitionLabel(tr.type)} · {tr.duration.toFixed(1)}s
                </span>
              </div>
            );
          }
          return null;
        })()}
        {aspectGuide && canPlay && source.kind !== "rendered" && (
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
            <div className="h-full max-w-full border-x-2 border-dashed border-cyan-glow/40" style={{ aspectRatio: String(aspectGuide) }} />
          </div>
        )}
        {overlay}
        {error && <div className="absolute bottom-3 left-1/2 -translate-x-1/2 rounded-lg bg-red-500/15 px-3 py-1.5 text-xs text-red-200">{error}</div>}
        <div className="pointer-events-none absolute left-3 top-3 flex gap-1.5 text-[10px]">
          {source.kind === "rendered" && <span className="rounded-md bg-cyan-glow/15 px-1.5 py-0.5 text-cyan-glow">{source.label}</span>}
          {source.kind === "sequence" && <span className="rounded-md bg-ink-950/70 px-1.5 py-0.5 text-mist-300" title="Transitions are only marked here. Use “Render accurate preview” to see them exactly as exported.">Quick preview · transitions marked, not rendered</span>}
          {source.kind === "clip" && <span className="rounded-md bg-ink-950/70 px-1.5 py-0.5 text-mist-300">Clip {activeClip?.kind === "freeze" ? "· freeze frame" : ""}</span>}
          {info && [resolutionLabel(info.width, info.height), aspectLabel(info.width, info.height),
            info.fps ? `${Math.round(info.fps * 100) / 100} fps` : null, info.has_audio ? "Audio" : "No audio"]
            .filter(Boolean).map((t) => <span key={t} className="rounded-md bg-ink-950/70 px-1.5 py-0.5 text-mist-300">{t}</span>)}
        </div>
      </div>

      <div className="flex items-center gap-3 border-t border-white/5 px-4 py-2.5">
        <IconButton label={playing ? "Pause (Space)" : "Play (Space)"} onClick={toggle} disabled={!canPlay} testId="play-toggle">
          <Icon name={playing ? "pause" : "play"} />
        </IconButton>
        <span className="w-28 shrink-0 font-mono text-xs text-mist-300" data-testid="timecode">
          {formatTime(time - minTime, true)} / {formatTime(duration - minTime, true)}
        </span>
        <input
          type="range" className="seek h-1 flex-1 cursor-pointer" aria-label="Seek"
          min={minTime} max={duration || 0} step={0.01} value={Math.min(Math.max(time, minTime), duration || 0)}
          disabled={!canPlay}
          onChange={(e) => seekTo(Number(e.target.value))}
        />
        <IconButton label={muted ? "Unmute preview" : "Mute preview"} onClick={() => setMuted(!muted)} disabled={!canPlay}>
          <Icon name={muted ? "mute" : "volume"} />
        </IconButton>
        <Tooltip label="Full screen"><button className="btn-ghost h-9 w-9 p-0" onClick={fullscreen} disabled={!canPlay} aria-label="Full screen"><Icon name="expand" /></button></Tooltip>
      </div>
    </section>
  );
}
