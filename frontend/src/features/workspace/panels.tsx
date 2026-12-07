import type { Clip, Media, Project } from "../../api/types";
import { Icon } from "../../components/Icon";
import { Advanced, NumberField, Section, Slider } from "../../components/Slider";
import { Tooltip } from "../../components/Tooltip";
import { formatTime } from "../../state/format";
import { clipDuration, transitionLabel } from "../../state/timeline";

export type Apply = (op: string, args?: Record<string, unknown>, ok?: string) => Promise<boolean>;

export interface PanelProps {
  project: Project;
  clip: Clip | null;
  clipIndex: number;
  media: Record<string, Media>;
  playhead: number | null;      // source seconds of the selected clip, when previewing it
  apply: Apply;
  onEditTransition: (clipId: string) => void;
  onAddAll: () => void;
}

const SPEEDS = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3, 4];

function NoClip({ text }: { text: string }) {
  return <p className="rounded-lg bg-ink-900 px-3 py-3 text-xs leading-relaxed text-mist-400">{text}</p>;
}

export function ArrangePanel({ project, clip, clipIndex, media, playhead, apply, onEditTransition, onAddAll }: PanelProps) {
  const clips = project.timeline.tracks.video;
  if (!clip) {
    return (
      <div className="space-y-4">
        <NoClip text="Select a clip in the storyboard to trim, split, change speed or add a freeze frame." />
        <button className="btn-outline w-full" onClick={onAddAll} data-testid="add-all-media">
          <Icon name="plus" size={16} /> Add all media to timeline
        </button>
        {clips.length > 1 && (
          <button className="btn-outline w-full" onClick={() => onEditTransition(clips[0].id)}>
            <Icon name="link" size={16} /> Transitions…
          </button>
        )}
        <p className="text-[11px] leading-relaxed text-mist-400">Drag clips in the storyboard to reorder them. Click the small square between clips for transitions.</p>
      </div>
    );
  }
  const next = clips[clipIndex + 1];
  if (clip.kind === "card") {
    return (
      <div className="space-y-4" data-testid="arrange-panel">
        <div>
          <div className="truncate text-sm font-medium">Title card</div>
          <div className="text-xs text-mist-400">Clip {clipIndex + 1} of {clips.length} · {formatTime(clipDuration(clip), true)}</div>
        </div>
        <Section title="Title card">
          <NumberField label="Show for" value={clip.duration ?? 3} min={0.5} max={60} suffix="s"
            onCommit={(v) => apply("update_card", { clipId: clip.id, props: { duration: v } })} />
          <p className="text-[11px] text-mist-400">Change the words, colours and font in Enhance → Text.</p>
        </Section>
        {next && (
          <button className="btn-outline w-full" onClick={() => onEditTransition(clip.id)}><Icon name="link" size={16} /> Transition to next clip…</button>
        )}
        <button className="btn-danger w-full" onClick={() => apply("remove_clip", { clipId: clip.id })}><Icon name="trash" size={16} /> Remove title card</button>
      </div>
    );
  }
  const m = media[clip.mediaId];
  const isFreeze = clip.kind === "freeze";
  const ph = playhead != null && playhead >= clip.in && playhead <= clip.out ? playhead : null;
  return (
    <div className="space-y-4" data-testid="arrange-panel">
      <div>
        <div className="truncate text-sm font-medium" title={m?.name}>{isFreeze ? "Freeze frame · " : ""}{m?.name}</div>
        <div className="text-xs text-mist-400">Clip {clipIndex + 1} of {clips.length} · {formatTime(clipDuration(clip), true)}</div>
      </div>

      {isFreeze ? (
        <Section title="Freeze frame">
          <NumberField label="Hold for" value={clip.duration ?? 2} min={0.1} max={60} suffix="s"
            onCommit={(v) => apply("set_freeze_duration", { clipId: clip.id, duration: v })} />
        </Section>
      ) : (
        <Section title="Trim and split" hint="Type a start and end, or drag a clip's edges in the Timeline view. The original file is not changed.">
          <div className="grid grid-cols-2 gap-2">
            <NumberField label="Start" value={clip.in} min={0} max={m?.duration} testId="trim-in"
              onCommit={(v) => apply("trim_clip", { clipId: clip.id, in: v, out: clip.out })} suffix="s" />
            <NumberField label="End" value={clip.out} min={0} max={m?.duration} testId="trim-out"
              onCommit={(v) => apply("trim_clip", { clipId: clip.id, in: clip.in, out: v })} suffix="s" />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <button className="btn-ghost border border-white/5 px-2 py-1.5 text-xs" disabled={ph == null}
              onClick={() => apply("trim_clip", { clipId: clip.id, in: ph, out: clip.out })}>Start at playhead</button>
            <button className="btn-ghost border border-white/5 px-2 py-1.5 text-xs" disabled={ph == null}
              onClick={() => apply("trim_clip", { clipId: clip.id, in: clip.in, out: ph })}>End at playhead</button>
          </div>
          <Tooltip label={ph == null ? "Play or seek the clip in the preview to place the playhead" : `Split at ${formatTime(ph, true)}`}>
            <button className="btn-outline w-full" disabled={ph == null} data-testid="split"
              onClick={() => apply("split_clip", { clipId: clip.id, at: ph }, "Clip split")}>
              Split at playhead (S)
            </button>
          </Tooltip>
        </Section>
      )}

      {!isFreeze && (
        <Section title="Speed">
          <div className="flex flex-wrap gap-1">
            {SPEEDS.map((s) => (
              <button key={s} onClick={() => apply("set_speed", { clipId: clip.id, speed: s })} data-testid={`speed-${s}`}
                className={`rounded-lg px-2 py-1 text-xs ${clip.speed === s ? "bg-cyan-glow/15 text-cyan-glow ring-1 ring-cyan-glow/40" : "text-mist-300 hover:bg-white/5"}`}>
                {s}×
              </button>
            ))}
          </div>
        </Section>
      )}

      {!isFreeze && (
        <Section title="Freeze frame" hint="Hold one frame still for a moment.">
          <button className="btn-outline w-full" data-testid="freeze"
            onClick={() => apply("add_freeze", { clipId: clip.id, at: ph ?? clip.out, duration: 2 }, "Freeze frame added")}>
            Freeze {ph != null ? `at ${formatTime(ph, true)}` : "last frame"} (2s)
          </button>
        </Section>
      )}

      <Section title="Transition to next clip">
        {next ? (
          <button className="btn-outline w-full justify-between" onClick={() => onEditTransition(clip.id)} data-testid="edit-transition">
            <span>{clip.transitionOut ? `${transitionLabel(clip.transitionOut.type)} · ${clip.transitionOut.duration.toFixed(1)}s` : "None"}</span>
            <Icon name="chevronRight" size={14} />
          </button>
        ) : <p className="text-xs text-mist-400">This is the last clip.</p>}
      </Section>

      <div className="grid grid-cols-2 gap-2 border-t border-white/5 pt-3">
        <button className="btn-ghost border border-white/5 text-xs" onClick={() => apply("duplicate_clip", { clipId: clip.id })} data-testid="duplicate-clip">
          <Icon name="copy" size={14} /> Duplicate
        </button>
        <button className="btn-ghost border border-white/5 text-xs hover:text-red-300" onClick={() => apply("remove_clip", { clipId: clip.id })} data-testid="remove-clip">
          <Icon name="trash" size={14} /> Remove
        </button>
      </div>
    </div>
  );
}

const CROP_PRESETS: { label: string; ratio: number | null }[] = [
  { label: "None", ratio: null }, { label: "9:16", ratio: 9 / 16 }, { label: "1:1", ratio: 1 }, { label: "16:9", ratio: 16 / 9 }, { label: "4:5", ratio: 4 / 5 },
];

export function FixPanel({ clip, media, apply }: PanelProps) {
  if (!clip) return <NoClip text="Select a clip to rotate, crop or adjust its sound. Project-wide fixes (aspect ratio, noise reduction) are under Enhance." />;
  const m = media[clip.mediaId];
  const crop = clip.crop ?? { x: 0, y: 0, w: 1, h: 1 };
  const setCrop = (c: typeof crop) => apply("set_clip_props", { clipId: clip.id, props: { crop: c } });
  const srcW = clip.rotate % 180 ? m?.height ?? 16 : m?.width ?? 16;
  const srcH = clip.rotate % 180 ? m?.width ?? 9 : m?.height ?? 9;
  const presetCrop = (ratio: number | null) => {
    if (ratio == null) return setCrop({ x: 0, y: 0, w: 1, h: 1 });
    const src = srcW / srcH;
    if (ratio < src) { const w = ratio / src; setCrop({ x: (1 - w) / 2, y: 0, w, h: 1 }); }
    else { const h = src / ratio; setCrop({ x: 0, y: (1 - h) / 2, w: 1, h }); }
  };
  return (
    <div className="space-y-4" data-testid="fix-panel">
      <Section title="Rotate">
        <div className="flex gap-2">
          <button className="btn-outline flex-1 text-xs" onClick={() => apply("rotate_clip", { clipId: clip.id, by: 270 })} data-testid="rotate-left">↺ Left</button>
          <button className="btn-outline flex-1 text-xs" onClick={() => apply("rotate_clip", { clipId: clip.id, by: 90 })} data-testid="rotate-right">↻ Right</button>
        </div>
        {clip.rotate !== 0 && <p className="text-[11px] text-mist-400">Rotated {clip.rotate}°</p>}
      </Section>
      <Section title="Crop" hint="Cut away the edges of this clip.">
        <div className="flex flex-wrap gap-1">
          {CROP_PRESETS.map((p) => (
            <button key={p.label} className="rounded-lg px-2 py-1 text-xs text-mist-300 hover:bg-white/5" onClick={() => presetCrop(p.ratio)}>{p.label}</button>
          ))}
        </div>
        <Advanced label="Fine-tune crop">
          <Slider label="Left" value={crop.x} min={0} max={0.9} step={0.01} format={(v) => `${Math.round(v * 100)}%`} onCommit={(x) => setCrop({ ...crop, x, w: Math.min(crop.w, 1 - x) })} />
          <Slider label="Top" value={crop.y} min={0} max={0.9} step={0.01} format={(v) => `${Math.round(v * 100)}%`} onCommit={(y) => setCrop({ ...crop, y, h: Math.min(crop.h, 1 - y) })} />
          <Slider label="Width" value={crop.w} min={0.1} max={1 - crop.x} step={0.01} format={(v) => `${Math.round(v * 100)}%`} onCommit={(w) => setCrop({ ...crop, w })} />
          <Slider label="Height" value={crop.h} min={0.1} max={1 - crop.y} step={0.01} format={(v) => `${Math.round(v * 100)}%`} onCommit={(h) => setCrop({ ...crop, h })} />
        </Advanced>
        {clip.crop && <p className="text-[11px] text-mist-400">Cropped to {Math.round(crop.w * 100)}% × {Math.round(crop.h * 100)}%. Render the preview to see the exact result.</p>}
      </Section>
      {clip.kind !== "freeze" && (
        <Section title="Clip sound">
          {m?.has_audio ? (
            <>
              <button className="btn-outline w-full text-xs" data-testid="mute-clip"
                onClick={() => apply("set_clip_props", { clipId: clip.id, props: { audio: { muted: !clip.audio.muted } } })}>
                <Icon name={clip.audio.muted ? "volume" : "mute"} size={14} /> {clip.audio.muted ? "Unmute this clip" : "Mute this clip"}
              </button>
              <Slider label="Volume" value={clip.audio.volume} min={0} max={2} step={0.05} format={(v) => `${Math.round(v * 100)}%`}
                onCommit={(v) => apply("set_clip_props", { clipId: clip.id, props: { audio: { volume: v } } })} />
            </>
          ) : <p className="text-xs text-mist-400">This video has no sound.</p>}
        </Section>
      )}
    </div>
  );
}
