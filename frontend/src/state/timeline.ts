import type { Clip, Timeline, TransitionType } from "../api/types";

export const TRANSITIONS: { id: TransitionType; label: string; hint: string }[] = [
  { id: "none", label: "None", hint: "Straight cut" },
  { id: "crossfade", label: "Crossfade", hint: "Blend smoothly into the next clip" },
  { id: "dissolve", label: "Dissolve", hint: "Grainy, pixel-by-pixel blend" },
  { id: "fade_black", label: "Fade to black", hint: "Dip to black between clips" },
  { id: "fade_white", label: "Fade to white", hint: "Dip to white between clips" },
  { id: "slide_left", label: "Slide left", hint: "Next clip pushes in from the right" },
  { id: "slide_right", label: "Slide right", hint: "Next clip pushes in from the left" },
  { id: "wipe", label: "Wipe", hint: "A hard edge sweeps across" },
  { id: "zoom", label: "Zoom", hint: "Zooms into the next clip (needs FFmpeg 5+)" },
];

export const MAX_TRANSITION_SHARE = 0.45;

export function clipDuration(c: Clip): number {
  return c.kind === "freeze" || c.kind === "card" ? c.duration ?? 0 : Math.max(0, (c.out - c.in) / c.speed);
}

export function maxTransition(a: Clip, b: Clip): number {
  return Math.round(MAX_TRANSITION_SHARE * Math.min(clipDuration(a), clipDuration(b)) * 100) / 100;
}

/** Segments for instant (cut-only) playback: clips back to back, no overlaps. */
export interface Segment { clip: Clip; start: number; dur: number; index: number }

export function instantSegments(t: Timeline): Segment[] {
  let pos = 0;
  return t.tracks.video.map((clip, index) => {
    const seg = { clip, start: pos, dur: clipDuration(clip), index };
    pos += seg.dur;
    return seg;
  });
}

export function transitionLabel(type: TransitionType): string {
  return TRANSITIONS.find((t) => t.id === type)?.label ?? type;
}

export interface ClipRange { clipId: string; in: number; out: number; whole?: boolean }

/** Map a section of the Timeline view (seconds from the start) onto each clip's own source time. */
export function rangeToClips(clips: Clip[], a: number, b: number): ClipRange[] {
  const out: ClipRange[] = [];
  let pos = 0;
  for (const c of clips) {
    const d = clipDuration(c);
    const s = pos, e = pos + d;
    pos = e;
    const lo = Math.max(a, s), hi = Math.min(b, e);
    if (hi - lo < 0.02) continue;
    const whole = lo <= s + 0.02 && hi >= e - 0.02;
    if (c.kind !== "video") {
      if (whole) out.push({ clipId: c.id, in: 0, out: 0, whole: true });
      continue;
    }
    out.push({ clipId: c.id, in: c.in + (lo - s) * c.speed, out: c.in + (hi - s) * c.speed, ...(whole ? { whole: true } : {}) });
  }
  return out;
}
