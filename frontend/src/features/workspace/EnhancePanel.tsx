import { useRef, useState } from "react";
import { api, urls } from "../../api/client";
import type { AudioItem, Clip, Media, Project, SilenceRange, TextItem, TimelineSettings } from "../../api/types";
import { Icon } from "../../components/Icon";
import { Advanced, NumberField, Section, Slider } from "../../components/Slider";
import { useToast } from "../../components/Toasts";
import { formatTime } from "../../state/format";
import { FileBrowser } from "../media/FileBrowser";
import type { Apply } from "./panels";

type Group = "look" | "frame" | "sound" | "music" | "text";

const GROUPS: { id: Group; label: string }[] = [
  { id: "look", label: "Colour" }, { id: "frame", label: "Aspect" }, { id: "sound", label: "Sound" },
  { id: "music", label: "Music" }, { id: "text", label: "Text" },
];

export function EnhancePanel({ project, clip, media, apply, setProject, onMediaChanged, playheadTimeline }: {
  project: Project;
  clip: Clip | null;
  media: Record<string, Media>;
  apply: Apply;
  setProject: (p: Project) => void;
  onMediaChanged: () => void;
  playheadTimeline: number;
}) {
  const [group, setGroup] = useState<Group>("look");
  return (
    <div className="space-y-4" data-testid="enhance-panel">
      <div className="flex flex-wrap gap-1">
        {GROUPS.map((g) => (
          <button key={g.id} onClick={() => setGroup(g.id)} data-testid={`enh-${g.id}`}
            className={`rounded-lg px-2.5 py-1 text-xs ${group === g.id ? "bg-cyan-glow/15 text-cyan-glow ring-1 ring-cyan-glow/40" : "text-mist-300 hover:bg-white/5"}`}>
            {g.label}
          </button>
        ))}
      </div>
      {group === "look" && <LookSection project={project} clip={clip} apply={apply} setProject={setProject} />}
      {group === "frame" && <FrameSection settings={project.timeline.settings} apply={apply} />}
      {group === "sound" && <SoundSection project={project} clip={clip} media={media} apply={apply} setProject={setProject} />}
      {group === "music" && <MusicSection project={project} media={media} apply={apply} onMediaChanged={onMediaChanged} playhead={playheadTimeline} />}
      {group === "text" && <TextSection project={project} apply={apply} setProject={setProject} playhead={playheadTimeline} />}
    </div>
  );
}

function useBusy() {
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  const run = async (label: string, fn: () => Promise<void>) => {
    setBusy(label);
    try {
      await fn();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(null);
    }
  };
  return { busy, run, toast };
}

// ---------------------------------------------------------------------------------------
function LookSection({ project, clip, apply, setProject }: { project: Project; clip: Clip | null; apply: Apply; setProject: (p: Project) => void }) {
  const { busy, run, toast } = useBusy();
  const videoClips = project.timeline.tracks.video.filter((c) => c.kind !== "card");
  const target = clip && clip.kind !== "card" ? clip : null;
  const c = target?.color;
  const set = (k: string, v: number) => target && apply("set_clip_props", { clipId: target.id, props: { color: { [k]: v } } });
  return (
    <div className="space-y-4">
      <Section title={target ? "Selected clip" : "Colour"}>
        {!c ? <p className="text-xs text-mist-400">Select a clip to adjust its brightness and colour.</p> : (
          <>
            <Slider label="Brightness" value={c.brightness} min={-0.5} max={0.5} step={0.01} format={(v) => (v > 0 ? "+" : "") + Math.round(v * 100)} onCommit={(v) => set("brightness", v)} testId="brightness" />
            <Slider label="Contrast" value={c.contrast} min={0.5} max={2} step={0.01} format={(v) => `${Math.round(v * 100)}%`} onCommit={(v) => set("contrast", v)} />
            <Slider label="Saturation" value={c.saturation} min={0} max={2} step={0.01} format={(v) => `${Math.round(v * 100)}%`} onCommit={(v) => set("saturation", v)} />
            <Advanced label="Basic colour correction">
              <Slider label="Warmth" value={c.temperature} min={-1} max={1} step={0.02} format={(v) => (v > 0 ? "warmer " : v < 0 ? "cooler " : "") + Math.abs(Math.round(v * 100))} onCommit={(v) => set("temperature", v)}
                hint="Shift colours towards orange (warm) or blue (cool)" />
              <Slider label="Gamma (midtones)" value={c.gamma} min={0.5} max={2} step={0.01} format={(v) => v.toFixed(2)} onCommit={(v) => set("gamma", v)} />
            </Advanced>
            <div className="grid grid-cols-2 gap-2">
              <button className="btn-ghost border border-white/5 text-xs" onClick={() => apply("set_clip_props", { clipId: target!.id, props: { color: { brightness: 0, contrast: 1, saturation: 1, gamma: 1, temperature: 0 } } })}>Reset</button>
              <button className="btn-ghost border border-white/5 text-xs" onClick={() => apply("set_clip_props", { clipIds: videoClips.map((x) => x.id), props: { color: c } }, "Applied to all clips")}>Apply to all</button>
            </div>
            <p className="text-[11px] text-mist-400">The quick preview approximates colour. Render the accurate preview to check.</p>
          </>
        )}
      </Section>
      <Section title="Match colours" hint="Uses measured brightness, contrast and colour statistics (no AI).">
        <button className="btn-outline w-full text-xs" disabled={videoClips.length < 2 || !!busy} data-testid="color-match"
          onClick={() => run("color", async () => { setProject(await api.colorMatch(project.id, target?.id)); toast("Colours matched. Undo if you don't like it.", "success"); })}>
          {busy === "color" ? "Measuring…" : `Match all clips to ${target ? "the selected clip" : "the first clip"}`}
        </button>
      </Section>
    </div>
  );
}

// ---------------------------------------------------------------------------------------
const ASPECTS: { id: TimelineSettings["aspect"]; label: string }[] = [
  { id: "source", label: "Original" }, { id: "16:9", label: "16:9" }, { id: "9:16", label: "9:16" }, { id: "1:1", label: "1:1" }, { id: "custom", label: "Custom" },
];

function FrameSection({ settings, apply }: { settings: TimelineSettings; apply: Apply }) {
  const set = (s: Partial<TimelineSettings>) => apply("set_settings", { settings: s });
  return (
    <div className="space-y-4">
      <Section title="Aspect ratio">
        <div className="flex flex-wrap gap-1">
          {ASPECTS.map((a) => (
            <button key={a.id} onClick={() => set(a.id === "custom" ? { aspect: "custom", width: settings.width ?? 1080, height: settings.height ?? 1350 } : { aspect: a.id })}
              data-testid={`aspect-${a.id}`}
              className={`rounded-lg px-2.5 py-1 text-xs ${settings.aspect === a.id ? "bg-cyan-glow/15 text-cyan-glow ring-1 ring-cyan-glow/40" : "text-mist-300 hover:bg-white/5"}`}>
              {a.label}
            </button>
          ))}
        </div>
        <p className="text-[11px] text-mist-400">16:9 for YouTube · 9:16 for Reels and Shorts · 1:1 for feeds</p>
        {settings.aspect === "custom" && (
          <div className="grid grid-cols-2 gap-2">
            <NumberField label="Width" value={settings.width ?? 1080} step={2} min={16} onCommit={(v) => set({ width: v })} suffix="px" />
            <NumberField label="Height" value={settings.height ?? 1350} step={2} min={16} onCommit={(v) => set({ height: v })} suffix="px" />
          </div>
        )}
      </Section>
      {settings.aspect !== "source" && (
        <Section title="How to fit">
          {([
            ["crop", "Crop to fit", "Fills the frame; the edges are cut off."],
            ["fit_blur", "Fit with blurred background", "Keeps the whole picture; blurred copy behind it."],
            ["fit_color", "Fit with colour background", "Keeps the whole picture; solid colour behind it."],
            ["resize", "Resize to fit", "Scales without stretching; black bars where needed."],
          ] as const).map(([id, label, hint]) => (
            <label key={id} className="flex cursor-pointer items-start gap-2 text-sm">
              <input type="radio" name="fit" checked={settings.aspectMethod === id} onChange={() => set({ aspectMethod: id })} className="mt-1 accent-cyan-400" data-testid={`fit-${id}`} />
              <span><span className="text-mist-100">{label}</span><span className="block text-[11px] text-mist-400">{hint}</span></span>
            </label>
          ))}
          {settings.aspectMethod === "crop" && (
            <>
              <Slider label="Crop position (left ↔ right)" value={settings.cropX} min={0} max={1} step={0.01} format={(v) => `${Math.round(v * 100)}%`} onCommit={(v) => set({ cropX: v })} />
              <Slider label="Crop position (top ↕ bottom)" value={settings.cropY} min={0} max={1} step={0.01} format={(v) => `${Math.round(v * 100)}%`} onCommit={(v) => set({ cropY: v })} />
            </>
          )}
          {settings.aspectMethod === "fit_color" && (
            <label className="flex items-center gap-2 text-xs text-mist-300">
              Background colour
              <input type="color" value={settings.bgColor} onChange={(e) => set({ bgColor: e.target.value.toUpperCase() })} className="h-7 w-10 rounded bg-transparent" />
            </label>
          )}
          <p className="text-[11px] text-mist-400">The dashed guide in the preview shows the new frame. Use “Render accurate preview” to see the result.</p>
        </Section>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------------------
function SoundSection({ project, clip, media, apply, setProject }: { project: Project; clip: Clip | null; media: Record<string, Media>; apply: Apply; setProject: (p: Project) => void }) {
  const { busy, run, toast } = useBusy();
  const clips = project.timeline.tracks.video.filter((c) => c.kind === "video");
  const withAudio = clips.filter((c) => media[c.mediaId]?.has_audio);
  const levels = new Set(clips.map((c) => c.audio.denoise ?? "off"));
  const level = levels.size === 1 ? [...levels][0] : "mixed";
  const allMuted = withAudio.length > 0 && withAudio.every((c) => c.audio.muted);
  const [silence, setSilence] = useState<SilenceRange[] | null>(null);
  const [compare, setCompare] = useState<{ before: string; after: string } | null>(null);
  const audioEl = useRef<HTMLAudioElement>(null);
  const target = clip && clip.kind === "video" && media[clip.mediaId]?.has_audio ? clip : withAudio[0];

  return (
    <div className="space-y-4">
      <Section title="Original audio">
        <button className="btn-outline w-full text-xs" disabled={!withAudio.length} data-testid="mute-all"
          onClick={() => apply("set_all_clip_audio", { props: { muted: !allMuted } })}>
          <Icon name={allMuted ? "volume" : "mute"} size={14} /> {allMuted ? "Unmute original audio" : "Mute original audio"}
        </button>
        {clip && clip.kind === "video" && media[clip.mediaId]?.has_audio && (
          <>
            <div className="grid grid-cols-2 gap-2">
              <NumberField label="Fade in" value={clip.audio.fadeIn} min={0} max={10} suffix="s" onCommit={(v) => apply("set_clip_props", { clipId: clip.id, props: { audio: { fadeIn: v } } })} />
              <NumberField label="Fade out" value={clip.audio.fadeOut} min={0} max={10} suffix="s" onCommit={(v) => apply("set_clip_props", { clipId: clip.id, props: { audio: { fadeOut: v } } })} />
            </div>
            <button className="btn-ghost w-full border border-white/5 text-xs" disabled={clip.audio.muted} data-testid="detach-audio"
              onClick={() => apply("detach_audio", { clipId: clip.id }, "Audio detached to the Music & narration track")}>
              Detach this clip's audio
            </button>
          </>
        )}
      </Section>

      <Section title="Noise reduction" hint="FFmpeg filters reduce hiss and hum. Strong settings can affect voices.">
        <div className="flex gap-1">
          {(["off", "light", "medium", "strong"] as const).map((l) => (
            <button key={l} data-testid={`denoise-${l}`} disabled={!withAudio.length}
              onClick={() => apply("set_all_clip_audio", { props: { denoise: l === "off" ? null : l } })}
              className={`flex-1 rounded-lg px-2 py-1 text-xs capitalize ${level === l ? "bg-cyan-glow/15 text-cyan-glow ring-1 ring-cyan-glow/40" : "text-mist-300 hover:bg-white/5"}`}>
              {l}
            </button>
          ))}
        </div>
        {level === "mixed" && <p className="text-[11px] text-mist-400">Clips have different settings.</p>}
        <p className="text-[11px] leading-relaxed text-mist-400">Reduces background hiss, hum and noise. Where noise overlaps speech, voices can sound thinner, so compare before keeping Medium or Strong.</p>
        {target && (
          <div className="space-y-1.5">
            <button className="btn-ghost w-full border border-white/5 text-xs" disabled={!!busy} data-testid="compare-noise"
              onClick={() => run("cmp", async () => {
                const lvl = level === "off" || level === "mixed" ? "light" : level;
                const [b, a] = await Promise.all([api.audioCompare(project.id, target.id, null), api.audioCompare(project.id, target.id, lvl)]);
                setCompare({ before: b.audioId, after: a.audioId });
              })}>
              {busy === "cmp" ? "Preparing…" : "Compare before / after"}
            </button>
            {compare && (
              <div className="flex gap-1">
                {(["before", "after"] as const).map((k) => (
                  <button key={k} className="btn-outline flex-1 px-2 py-1 text-xs capitalize" onClick={() => {
                    if (!audioEl.current) return;
                    const t = audioEl.current.currentTime;
                    audioEl.current.src = urls.audioPreview(compare[k]);
                    audioEl.current.currentTime = t;
                    audioEl.current.play().catch(() => {});
                  }}>▶ {k}</button>
                ))}
                <button className="btn-ghost px-2 py-1 text-xs" onClick={() => audioEl.current?.pause()} aria-label="Stop"><Icon name="pause" size={14} /></button>
              </div>
            )}
            <audio ref={audioEl} className="hidden" />
          </div>
        )}
      </Section>

      <Section title="Volume">
        <button className="btn-outline w-full text-xs" disabled={withAudio.length < 2 || !!busy} data-testid="volume-match"
          onClick={() => run("vol", async () => { setProject(await api.volumeMatch(project.id)); toast("Clip volumes matched.", "success"); })}>
          {busy === "vol" ? "Measuring…" : "Match volume across clips"}
        </button>
        <label className="flex cursor-pointer items-start gap-2 text-sm">
          <input type="checkbox" checked={project.timeline.settings.normalizeLoudness} data-testid="normalize"
            onChange={(e) => apply("set_settings", { settings: { normalizeLoudness: e.target.checked } })} className="mt-1 accent-cyan-400" />
          <span><span className="text-mist-100">Normalise final loudness</span><span className="block text-[11px] text-mist-400">Targets {project.timeline.settings.loudnessTarget} LUFS, typical for social platforms.</span></span>
        </label>
      </Section>

      <Section title="Silence">
        <button className="btn-ghost w-full border border-white/5 text-xs" disabled={!withAudio.length || !!busy} data-testid="detect-silence"
          onClick={() => run("sil", async () => setSilence(await api.silence(project.id)))}>
          {busy === "sil" ? "Listening…" : "Detect silent sections"}
        </button>
        {silence && (silence.length === 0 ? <p className="text-xs text-mist-400">No silent sections longer than 0.6s.</p> : (
          <ul className="space-y-1 text-xs" data-testid="silence-list">
            {silence.map((s, i) => <li key={i} className="rounded bg-ink-900 px-2 py-1 font-mono text-mist-300">Clip {s.clipIndex + 1}: {formatTime(s.start, true)} – {formatTime(s.end, true)}</li>)}
            <li className="pt-1 text-[11px] text-mist-400">Shown for review only. Nothing is removed automatically, so dramatic pauses stay.</li>
          </ul>
        ))}
      </Section>
    </div>
  );
}

// ---------------------------------------------------------------------------------------
function MusicSection({ project, media, apply, onMediaChanged, playhead }: { project: Project; media: Record<string, Media>; apply: Apply; onMediaChanged: () => void; playhead: number }) {
  const { toast } = useBusy();
  const [browser, setBrowser] = useState(false);
  const audios = Object.values(media).filter((m) => m.kind === "audio");
  const items = project.timeline.tracks.audio;
  const importAudio = async (paths: string[]) => {
    setBrowser(false);
    try {
      const r = await api.importPaths(project.id, paths);
      if (r.errors.length) toast(r.errors.map((e) => e.error).join(" "), "error");
      if (r.imported.length) toast(`Imported ${r.imported.length} audio file${r.imported.length === 1 ? "" : "s"}`, "success");
      onMediaChanged();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  return (
    <div className="space-y-4">
      <Section title="Audio files">
        <button className="btn-outline w-full text-xs" onClick={() => setBrowser(true)} data-testid="import-audio">
          <Icon name="plus" size={14} /> Import music or narration
        </button>
        <p className="text-[11px] text-mist-400">MP3, WAV, M4A or AAC. Used from where they are.</p>
        {audios.map((m) => (
          <div key={m.id} className="rounded-lg border border-white/5 p-2">
            <div className="flex items-center gap-2 text-xs"><Icon name="volume" size={14} className="text-cyan-glow" /><span className="flex-1 truncate">{m.name}</span><span className="font-mono text-mist-400">{formatTime(m.duration)}</span></div>
            <div className="mt-1.5 grid grid-cols-3 gap-1">
              <button className="btn-ghost border border-white/5 px-1 py-1 text-[11px]" onClick={() => apply("add_audio", { mediaId: m.id, role: "music" }, "Background music added")} data-testid={`as-music-${m.name}`}>Music</button>
              <button className="btn-ghost border border-white/5 px-1 py-1 text-[11px]" onClick={() => apply("add_audio", { mediaId: m.id, role: "narration", start: playhead }, "Narration added")} title="Starts at the playhead">Narration</button>
              <button className="btn-ghost border border-white/5 px-1 py-1 text-[11px]" onClick={() => apply("add_audio", { mediaId: m.id, role: "replace" }, "Original audio replaced (clips muted)")} title="Mutes the clips' own sound">Replace</button>
            </div>
          </div>
        ))}
      </Section>
      {items.length > 0 && (
        <Section title="On the timeline">
          {items.map((it) => <AudioItemEditor key={it.id} item={it} media={media[it.mediaId]} apply={apply} total={project.duration} playhead={playhead} />)}
        </Section>
      )}
      {browser && <FileBrowser kind="audio" title="Import audio" onClose={() => setBrowser(false)} onPickFiles={importAudio} />}
    </div>
  );
}

function AudioItemEditor({ item, media, apply, total, playhead }: { item: AudioItem; media?: Media; apply: Apply; total: number; playhead: number }) {
  const upd = (props: Partial<AudioItem>) => apply("update_audio", { audioId: item.id, props });
  const label = { music: "Music", narration: "Narration", replace: "Replacement audio" }[item.role];
  return (
    <div className="space-y-2 rounded-lg border border-white/5 p-2.5" data-testid={`audio-item-${item.role}`}>
      <div className="flex items-center gap-2 text-xs">
        <span className="rounded bg-cyan-glow/10 px-1.5 py-0.5 text-[10px] text-cyan-glow">{label}</span>
        <span className="flex-1 truncate">{media?.name}</span>
        <button className="text-mist-400 hover:text-red-300" aria-label="Remove" onClick={() => apply("remove_audio", { audioId: item.id })}><Icon name="trash" size={13} /></button>
      </div>
      <div className="grid grid-cols-2 gap-2">
        <NumberField label="Starts at" value={item.start} min={0} max={total} suffix="s" onCommit={(v) => upd({ start: v })} />
        <button className="btn-ghost mt-5 border border-white/5 px-1 py-1 text-[11px]" onClick={() => upd({ start: Math.round(playhead * 10) / 10 })} title="Line it up with the preview playhead">Move to playhead</button>
        <NumberField label="Trim start" value={item.in} min={0} max={media?.duration} suffix="s" onCommit={(v) => upd({ in: v })} />
        <NumberField label="Trim end" value={item.out} min={0} max={media?.duration} suffix="s" onCommit={(v) => upd({ out: v })} />
        <NumberField label="Fade in" value={item.fadeIn} min={0} max={30} suffix="s" onCommit={(v) => upd({ fadeIn: v })} />
        <NumberField label="Fade out" value={item.fadeOut} min={0} max={30} suffix="s" onCommit={(v) => upd({ fadeOut: v })} />
      </div>
      <Slider label="Volume" value={item.volume} min={0} max={2} step={0.05} format={(v) => `${Math.round(v * 100)}%`} onCommit={(v) => upd({ volume: v })} />
      {item.role === "music" && (
        <label className="flex items-center gap-2 text-xs text-mist-300">
          <input type="checkbox" checked={item.duck} onChange={(e) => upd({ duck: e.target.checked })} className="accent-cyan-400" />
          Lower the music while people speak
        </label>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------------------
function TextSection({ project, apply, setProject, playhead }: { project: Project; apply: Apply; setProject: (p: Project) => void; playhead: number }) {
  const { toast } = useBusy();
  const fileInput = useRef<HTMLInputElement>(null);
  const cards = project.timeline.tracks.video.filter((c) => c.kind === "card");
  const texts = project.timeline.tracks.text;
  const at = Math.round(playhead * 10) / 10;
  return (
    <div className="space-y-4">
      <Section title="Title cards">
        <div className="grid grid-cols-2 gap-2">
          <button className="btn-ghost border border-white/5 text-xs" data-testid="add-opening"
            onClick={() => apply("add_title_card", { position: "start", text: project.name, duration: 3 }, "Opening title added")}>+ Opening title</button>
          <button className="btn-ghost border border-white/5 text-xs" data-testid="add-closing"
            onClick={() => apply("add_title_card", { position: "end", text: "Thanks for watching", duration: 3 }, "Closing title added")}>+ Closing title</button>
        </div>
        {cards.map((c) => <CardEditor key={c.id} clip={c} apply={apply} />)}
      </Section>
      <Section title="Text on the video">
        <div className="grid grid-cols-2 gap-2">
          <button className="btn-ghost border border-white/5 text-xs" data-testid="add-text"
            onClick={() => apply("add_text", { kind: "title", text: "Your title", start: at, duration: 3 }, "Title added")}>+ Title</button>
          <button className="btn-ghost border border-white/5 text-xs"
            onClick={() => apply("add_text", { kind: "text", text: "Your text", start: at, duration: 3 }, "Text added")}>+ Text</button>
        </div>
        {texts.filter((x) => x.kind !== "subtitle").map((x) => <TextEditor key={x.id} item={x} apply={apply} />)}
      </Section>
      <Section title="Subtitles">
        <div className="grid grid-cols-2 gap-2">
          <button className="btn-ghost border border-white/5 text-xs" data-testid="add-subtitle"
            onClick={() => apply("add_text", { kind: "subtitle", text: "Subtitle", start: at, duration: 2.5 })}>+ Subtitle</button>
          <button className="btn-ghost border border-white/5 text-xs" onClick={() => fileInput.current?.click()} data-testid="import-srt">Import .srt</button>
        </div>
        <input ref={fileInput} type="file" accept=".srt" className="hidden" data-testid="srt-file" onChange={async (e) => {
          const f = e.target.files?.[0];
          e.target.value = "";
          if (!f) return;
          try {
            const p = await api.importSrt(project.id, await f.text());
            setProject(p);
            toast(`Imported ${p.timeline.tracks.text.filter((x) => x.kind === "subtitle").length} subtitles`, "success");
          } catch (err) {
            toast((err as Error).message, "error");
          }
        }} />
        {texts.some((x) => x.kind === "subtitle") && <a className="text-[11px] text-cyan-glow underline-offset-2 hover:underline" href={urls.srt(project.id)}>Download as .srt</a>}
        <ul className="space-y-1.5" data-testid="subtitle-list">
          {texts.filter((x) => x.kind === "subtitle").map((x) => <SubtitleRow key={x.id} item={x} apply={apply} />)}
        </ul>
        <p className="text-[11px] text-mist-400">Typed or imported by you. Subtitles are not generated automatically.</p>
      </Section>
    </div>
  );
}

const POSITIONS: { label: string; y: number }[] = [{ label: "Top", y: 0.12 }, { label: "Middle", y: 0.5 }, { label: "Bottom", y: 0.85 }];

function StyleControls({ style, onChange }: { style: NonNullable<Clip["style"]>; onChange: (s: Partial<NonNullable<Clip["style"]>>) => void }) {
  return (
    <Advanced label="Style">
      <div className="grid grid-cols-2 gap-2">
        <label className="space-y-1 text-xs text-mist-300">Font
          <select className="input py-1 text-xs" value={style.font} onChange={(e) => onChange({ font: e.target.value })}>
            {["Sans", "Serif", "Mono", "Rounded"].map((f) => <option key={f}>{f}</option>)}
          </select>
        </label>
        <NumberField label="Size" value={style.size} min={8} max={300} step={2} onCommit={(v) => onChange({ size: v })} />
      </div>
      <div className="flex items-center gap-3 text-xs text-mist-300">
        <label className="flex items-center gap-1.5">Text <input type="color" value={style.color} onChange={(e) => onChange({ color: e.target.value.toUpperCase() })} className="h-6 w-8 bg-transparent" /></label>
        <label className="flex items-center gap-1.5">Box <input type="color" value={style.bgColor} onChange={(e) => onChange({ bgColor: e.target.value.toUpperCase() })} className="h-6 w-8 bg-transparent" /></label>
        <label className="flex items-center gap-1.5"><input type="checkbox" checked={style.bold} onChange={(e) => onChange({ bold: e.target.checked })} className="accent-cyan-400" />Bold</label>
      </div>
      <Slider label="Box opacity" value={style.bgOpacity} min={0} max={1} step={0.05} format={(v) => `${Math.round(v * 100)}%`} onCommit={(v) => onChange({ bgOpacity: v })} />
      <div className="flex gap-1">
        {POSITIONS.map((p) => <button key={p.label} className={`flex-1 rounded-lg px-2 py-1 text-xs ${Math.abs(style.y - p.y) < 0.05 ? "bg-cyan-glow/15 text-cyan-glow" : "text-mist-300 hover:bg-white/5"}`} onClick={() => onChange({ y: p.y, x: 0.5 })}>{p.label}</button>)}
      </div>
    </Advanced>
  );
}

function CardEditor({ clip, apply }: { clip: Clip; apply: Apply }) {
  const upd = (props: Record<string, unknown>) => apply("update_card", { clipId: clip.id, props });
  return (
    <div className="space-y-2 rounded-lg border border-white/5 p-2.5">
      <textarea className="input min-h-14 text-xs" defaultValue={clip.text} key={clip.text} maxLength={300}
        onBlur={(e) => e.target.value.trim() && e.target.value !== clip.text && upd({ text: e.target.value })} aria-label="Title card text" />
      <div className="flex items-end gap-2">
        <NumberField label="Seconds" value={clip.duration ?? 3} min={0.5} max={60} onCommit={(v) => upd({ duration: v })} />
        <label className="flex items-center gap-1.5 pb-2 text-xs text-mist-300">Background <input type="color" value={clip.bgColor} onChange={(e) => upd({ bgColor: e.target.value.toUpperCase() })} className="h-6 w-8 bg-transparent" /></label>
        <button className="mb-1.5 ml-auto text-mist-400 hover:text-red-300" aria-label="Remove title card" onClick={() => apply("remove_clip", { clipId: clip.id })}><Icon name="trash" size={14} /></button>
      </div>
      {clip.style && <StyleControls style={clip.style} onChange={(s) => upd({ style: s })} />}
    </div>
  );
}

function TextEditor({ item, apply }: { item: TextItem; apply: Apply }) {
  const upd = (props: Record<string, unknown>) => apply("update_text", { textId: item.id, props });
  return (
    <div className="space-y-2 rounded-lg border border-white/5 p-2.5" data-testid="text-item">
      <textarea className="input min-h-12 text-xs" defaultValue={item.text} key={item.text} maxLength={500}
        onBlur={(e) => e.target.value.trim() && e.target.value !== item.text && upd({ text: e.target.value })} aria-label="Text" />
      <div className="grid grid-cols-[1fr_1fr_auto] items-end gap-2">
        <NumberField label="Starts" value={item.start} min={0} suffix="s" onCommit={(v) => upd({ start: v })} />
        <NumberField label="Lasts" value={item.duration} min={0.1} suffix="s" onCommit={(v) => upd({ duration: v })} />
        <button className="mb-2 text-mist-400 hover:text-red-300" aria-label="Remove text" onClick={() => apply("remove_text", { textId: item.id })}><Icon name="trash" size={14} /></button>
      </div>
      <StyleControls style={item.style} onChange={(s) => upd({ style: s })} />
    </div>
  );
}

function SubtitleRow({ item, apply }: { item: TextItem; apply: Apply }) {
  const upd = (props: Record<string, unknown>) => apply("update_text", { textId: item.id, props });
  return (
    <li className="space-y-1 rounded-lg border border-white/5 p-2">
      <div className="flex items-center gap-1 font-mono text-[10px] text-mist-400">
        <input className="input w-16 px-1.5 py-0.5 text-[10px]" type="number" step={0.1} defaultValue={item.start} key={`s${item.start}`} onBlur={(e) => Number(e.target.value) !== item.start && upd({ start: Number(e.target.value) })} aria-label="Subtitle start" />
        →
        <input className="input w-16 px-1.5 py-0.5 text-[10px]" type="number" step={0.1} defaultValue={Math.round((item.start + item.duration) * 1000) / 1000} key={`e${item.start + item.duration}`}
          onBlur={(e) => { const end = Number(e.target.value); if (end > item.start && Math.abs(end - item.start - item.duration) > 0.001) upd({ duration: end - item.start }); }} aria-label="Subtitle end" />
        <button className="ml-auto text-mist-400 hover:text-red-300" aria-label="Remove subtitle" onClick={() => apply("remove_text", { textId: item.id })}><Icon name="x" size={12} /></button>
      </div>
      <textarea className="input min-h-8 px-2 py-1 text-xs" defaultValue={item.text} key={item.text}
        onBlur={(e) => e.target.value.trim() && e.target.value !== item.text && upd({ text: e.target.value })} aria-label="Subtitle text" />
    </li>
  );
}
