"""Render planner: timeline JSON -> one FFmpeg command.

The same planner builds rendered previews, transition previews and final exports, so what
you preview is what you export. Pure Python, no FFmpeg calls: easy to unit-test.

Pipeline per clip:  trim (input -ss/-t) -> speed -> rotate -> crop -> colour -> fit to frame
                    -> fps/format -> (freeze hold / preserve-audio padding) -> exact length
Joining:            xfade/acrossfade for transitions, concat otherwise
Audio:              clip audio (volume, noise reduction, fades) + music/narration track
                    (ducking via sidechaincompress) -> optional loudness normalisation
Text:               drawtext from temp text files (user text never enters the filter string)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from clipship.core.timeline import TRANSITIONS, clip_duration, total_duration
from clipship.media.fonts import font_file

AUDIO_FMT = "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo"

DENOISE = {
    "light": "highpass=f=80,afftdn=nr=10:nf=-50",
    "medium": "highpass=f=90,lowpass=f=12000,afftdn=nr=18:nf=-45",
    "strong": "highpass=f=100,lowpass=f=9000,afftdn=nr=30:nf=-38",
}

RES_SHORT_SIDE = {"360p": 360, "540p": 540, "720p": 720, "1080p": 1080, "1440p": 1440, "2160p": 2160}


class PlanError(ValueError):
    pass


@dataclass
class OutputSpec:
    resolution: str = "1080p"         # 720p | 1080p | 1440p | 2160p | source
    video_args: list[str] = field(default_factory=lambda: ["-c:v", "libx264", "-preset", "medium", "-crf", "20"])
    audio_args: list[str] = field(default_factory=lambda: ["-c:a", "aac", "-b:a", "192k"])
    preview: bool = False


@dataclass
class RenderPlan:
    args: list[str]                   # everything after `ffmpeg`
    duration: float
    width: int
    height: int
    fps: float
    text_files: dict[str, str] = field(default_factory=dict)  # path -> content to write before running


def _even(v: float) -> int:
    n = int(round(v))
    return max(2, n - n % 2)


def _esc(value: str) -> str:
    """Escape a value for use inside a filter option (single-quoted)."""
    v = value.replace("\\", "/") if ":" in value[:3] else value  # Windows drive paths -> forward slashes
    return "'" + v.replace("\\", "\\\\").replace("'", "'\\''").replace(":", "\\:") + "'"


def _effective_size(clip: dict, m: dict) -> tuple[float, float]:
    w, h = float(m["width"]), float(m["height"])  # probe already accounts for source rotation
    if clip.get("rotate") in (90, 270):
        w, h = h, w
    crop = clip.get("crop")
    if crop:
        w, h = w * crop["w"], h * crop["h"]
    return w, h


def output_size(timeline: dict, media: dict[str, dict], resolution: str) -> tuple[int, int]:
    clips = timeline["tracks"]["video"]
    if not clips:
        raise PlanError("Add at least one clip to the timeline first.")
    s = timeline["settings"]
    sizes = [_effective_size(c, media[c["mediaId"]]) for c in clips if c.get("kind") != "card"] or [(1920.0, 1080.0)]
    largest_short = max(min(w, h) for w, h in sizes)
    if s["aspect"] == "custom":
        w, h = float(s["width"]), float(s["height"])
        ratio = w / h
    elif s["aspect"] == "source":
        w0, h0 = sizes[0]
        ratio = w0 / h0
    else:
        a, b = (float(x) for x in s["aspect"].split(":"))
        ratio = a / b
    # Never upscale: the short side is capped by the largest source.
    if resolution == "source":
        short = largest_short
    else:
        short = min(RES_SHORT_SIDE.get(resolution, 1080), largest_short)
    if s["aspect"] == "custom":
        scale = min(1.0, short / min(w, h)) if resolution != "source" else 1.0
        return _even(w * scale), _even(h * scale)
    if ratio >= 1:
        return _even(short * ratio), _even(short)
    return _even(short), _even(short / ratio)


def _fit_filters(method: str, W: int, H: int, bg: str, cx: float, cy: float, label_in: str, label_out: str, n: int) -> list[str]:
    color = "0x" + bg.lstrip("#")
    if method == "crop":
        return [f"[{label_in}]scale={W}:{H}:force_original_aspect_ratio=increase,"
                f"crop={W}:{H}:(iw-{W})*{cx:.4f}:(ih-{H})*{cy:.4f}[{label_out}]"]
    if method in ("fit_color", "resize"):
        col = color if method == "fit_color" else "black"
        return [f"[{label_in}]scale={W}:{H}:force_original_aspect_ratio=decrease,"
                f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color={col}[{label_out}]"]
    # fit_blur: blurred, zoomed copy behind the whole picture. Blur at quarter size for speed.
    bw, bh = _even(W / 4), _even(H / 4)
    return [
        f"[{label_in}]split=2[fg{n}][bgsrc{n}]",
        f"[bgsrc{n}]scale={bw}:{bh}:force_original_aspect_ratio=increase,crop={bw}:{bh},"
        f"boxblur=10:2,scale={W}:{H},eq=brightness=-0.08[bg{n}]",
        f"[fg{n}]scale={W}:{H}:force_original_aspect_ratio=decrease[fgs{n}]",
        f"[bg{n}][fgs{n}]overlay=(W-w)/2:(H-h)/2[{label_out}]",
    ]


def _color_filters(col: dict) -> list[str]:
    out = []
    b, c, s, g = col["brightness"], col["contrast"], col["saturation"], col["gamma"]
    if (b, c, s, g) != (0.0, 1.0, 1.0, 1.0):
        out.append(f"eq=brightness={b:.3f}:contrast={c:.3f}:saturation={s:.3f}:gamma={g:.3f}")
    t = col["temperature"]
    if t:
        k = 0.25 * t
        out.append(f"colorbalance=rs={k:.3f}:gs={k / 4:.3f}:bs={-k:.3f}:rm={k / 2:.3f}:bm={-k / 2:.3f}")
    return out


def _silence(ranges: list | None, src_in: float, speed: float) -> list[str]:
    """volume=0 over each muted section; times are converted from source seconds to clip time."""
    out = []
    for a, b in ranges or []:
        s0, s1 = max(0.0, (a - src_in) / speed), max(0.0, (b - src_in) / speed)
        if s1 - s0 > 0.01:
            out.append(f"volume=0:enable='between(t,{s0:.3f},{s1:.3f})'")
    return out


def _atempo(speed: float) -> list[str]:
    """atempo accepts 0.5-2.0 per instance (older FFmpeg); chain for other values."""
    out, s = [], speed
    while s > 2.0:
        out.append("atempo=2.0")
        s /= 2.0
    while s < 0.5:
        out.append("atempo=0.5")
        s /= 0.5
    if abs(s - 1.0) > 1e-6:
        out.append(f"atempo={s:.5f}")
    return out


def plan_render(
    timeline: dict,
    media: dict[str, dict],
    out_path: Path,
    spec: OutputSpec,
    tmp_dir: Path,
    *,
    zoom_supported: bool = True,
) -> RenderPlan:
    clips = timeline["tracks"]["video"]
    if not clips:
        raise PlanError("Add at least one clip to the timeline first.")
    s = timeline["settings"]
    W, H = output_size(timeline, media, spec.resolution)
    first = next((media[c["mediaId"]] for c in clips if c.get("kind") != "card"), {})
    fps = float(s.get("fps") or first.get("fps") or 30)
    fps = min(max(fps, 12.0), 60.0)
    fps_s = f"{fps:.3f}".rstrip("0").rstrip(".")

    args: list[str] = []
    graph: list[str] = []
    n_in = 0

    # Preserve-audio transitions hold the edge frames; work out the padding per clip.
    pad_start = [0.0] * len(clips)
    pad_end = [0.0] * len(clips)
    for i, c in enumerate(clips[:-1]):
        tr = c.get("transitionOut")
        if tr and tr["audioMode"] == "preserve":
            pad_end[i] += tr["duration"] / 2
            pad_start[i + 1] += tr["duration"] / 2

    v_labels, a_labels, v_durs, a_durs = [], [], [], []
    text_files: dict[str, str] = {}
    for i, c in enumerate(clips):
        D = clip_duration(c)
        if c["kind"] == "card":
            dv = D + pad_start[i] + pad_end[i]
            tf = tmp_dir / f"{out_path.stem}.card{i}.txt"
            text_files[str(tf)] = c["text"]
            draw = _drawtext(c["style"], tf, W, H, None)
            graph.append(f"color=c=0x{c['bgColor'][1:]}:s={W}x{H}:r={fps_s}:d={dv + 0.1:.3f},format=yuv420p,{draw},"
                         f"setsar=1,trim=duration={dv:.3f},setpts=PTS-STARTPTS,settb=AVTB[v{i}]")
            graph.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={D:.3f},{AUDIO_FMT}[a{i}]")
            v_labels.append(f"v{i}")
            a_labels.append(f"a{i}")
            v_durs.append(dv)
            a_durs.append(D)
            continue
        m = media[c["mediaId"]]
        path = str(m["path"])
        if c["kind"] == "freeze":
            args += ["-ss", f"{c['in']:.3f}", "-t", "1", "-i", path]
        else:
            args += ["-ss", f"{c['in']:.3f}", "-t", f"{c['out'] - c['in']:.3f}", "-i", path]
        k = n_in
        n_in += 1

        chain = ["setpts=PTS-STARTPTS"]
        if c["kind"] == "freeze":
            # Hold the first frame for D seconds (tpad must run on the source link, before fps).
            chain = ["trim=end_frame=1", "setpts=PTS-STARTPTS", f"tpad=stop_mode=clone:stop_duration={D + 0.1:.3f}"]
        elif c["speed"] != 1:
            chain.append(f"setpts=PTS/{c['speed']}")
        rot = c.get("rotate", 0)
        if rot == 90:
            chain.append("transpose=1")
        elif rot == 270:
            chain.append("transpose=2")
        elif rot == 180:
            chain.append("hflip,vflip")
        crop = c.get("crop")
        if crop:
            chain.append(f"crop=trunc(iw*{crop['w']}/2)*2:trunc(ih*{crop['h']}/2)*2:trunc(iw*{crop['x']}):trunc(ih*{crop['y']})")
        chain += _color_filters(c["color"])
        graph.append(f"[{k}:v]{','.join(chain)}[pre{i}]")
        graph += _fit_filters(s["aspectMethod"], W, H, s["bgColor"], s["cropX"], s["cropY"], f"pre{i}", f"fit{i}", i)
        post = [f"fps={fps_s}", "format=yuv420p", "setsar=1"]
        if pad_start[i] or pad_end[i]:
            post.append(f"tpad=start_mode=clone:start_duration={pad_start[i]:.3f}:stop_mode=clone:stop_duration={pad_end[i] + 0.05:.3f}")
        elif c["kind"] != "freeze":
            post.append("tpad=stop_mode=clone:stop_duration=0.1")  # guard against a frame short at the end
        dv = D + pad_start[i] + pad_end[i]
        post += [f"trim=duration={dv:.3f}", "setpts=PTS-STARTPTS", "settb=AVTB"]
        graph.append(f"[fit{i}]{','.join(post)}[v{i}]")
        v_labels.append(f"v{i}")
        v_durs.append(dv)

        au = c["audio"]
        if m.get("has_audio") and not au["muted"] and c["kind"] != "freeze":
            ach = ["asetpts=PTS-STARTPTS"] + _atempo(c["speed"])
            if au.get("denoise"):
                ach.append(DENOISE[au["denoise"]])
            if au["volume"] != 1:
                ach.append(f"volume={au['volume']:.3f}")
            ach += _silence(au.get("muteRanges"), c["in"], c["speed"])
            if au["fadeIn"] > 0:
                ach.append(f"afade=t=in:st=0:d={au['fadeIn']:.3f}")
            if au["fadeOut"] > 0:
                ach.append(f"afade=t=out:st={max(0.0, D - au['fadeOut']):.3f}:d={au['fadeOut']:.3f}")
            ach += [AUDIO_FMT, "apad", f"atrim=duration={D:.3f}", "asetpts=PTS-STARTPTS"]
            graph.append(f"[{k}:a]{','.join(ach)}[a{i}]")
        else:
            graph.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={D:.3f},{AUDIO_FMT}[a{i}]")
        a_labels.append(f"a{i}")
        a_durs.append(D)

    # ---- join clips --------------------------------------------------------------------
    vacc, L = v_labels[0], v_durs[0]
    aacc, LA = a_labels[0], a_durs[0]
    for i in range(1, len(clips)):
        tr = clips[i - 1].get("transitionOut")
        if tr:
            d = tr["duration"]
            xf = TRANSITIONS[tr["type"]]
            if xf == "zoomin" and not zoom_supported:
                raise PlanError("The Zoom transition needs FFmpeg 5 or newer. Update FFmpeg or pick another transition.")
            graph.append(f"[{vacc}][{v_labels[i]}]xfade=transition={xf}:duration={d:.3f}:offset={L - d:.3f}[vx{i}]")
            vacc, L = f"vx{i}", L + v_durs[i] - d
            mode = tr["audioMode"]
            if mode == "crossfade":
                graph.append(f"[{aacc}][{a_labels[i]}]acrossfade=d={d:.3f}:c1=qsin:c2=qsin[ax{i}]")
                LA = LA + a_durs[i] - d
            elif mode == "cut":
                graph.append(f"[{aacc}]atrim=end={LA - d / 2:.3f}[al{i}]")
                graph.append(f"[{a_labels[i]}]atrim=start={d / 2:.3f},asetpts=PTS-STARTPTS[ar{i}]")
                graph.append(f"[al{i}][ar{i}]concat=n=2:v=0:a=1[ax{i}]")
                LA = LA - d / 2 + a_durs[i] - d / 2
            else:  # preserve
                graph.append(f"[{aacc}][{a_labels[i]}]concat=n=2:v=0:a=1[ax{i}]")
                LA += a_durs[i]
            aacc = f"ax{i}"
        else:
            graph.append(f"[{vacc}][{v_labels[i]}]concat=n=2:v=1:a=0[vx{i}]")
            graph.append(f"[{aacc}][{a_labels[i]}]concat=n=2:v=0:a=1[ax{i}]")
            vacc, aacc = f"vx{i}", f"ax{i}"
            L += v_durs[i]
            LA += a_durs[i]

    total = round(L, 3)
    expected = total_duration(timeline)
    if abs(total - expected) > 0.05:  # internal consistency check
        raise PlanError(f"Internal timing error ({total} vs {expected}).")

    # ---- audio track: music / narration / replacement ---------------------------------------
    items = timeline["tracks"]["audio"]
    voice_labels = [aacc]
    music_labels = []
    for j, it in enumerate(items):
        m = media[it["mediaId"]]
        length = it["out"] - it["in"]
        if it["start"] >= total:
            continue
        length = min(length, total - it["start"])
        args += ["-ss", f"{it['in']:.3f}", "-t", f"{length:.3f}", "-i", str(m["path"])]
        k = n_in
        n_in += 1
        ach = ["asetpts=PTS-STARTPTS", AUDIO_FMT, f"volume={it['volume']:.3f}"]
        ach += _silence(it.get("muteRanges"), it["in"], 1.0)
        if it["fadeIn"] > 0:
            ach.append(f"afade=t=in:st=0:d={min(it['fadeIn'], length):.3f}")
        if it["fadeOut"] > 0:
            fo = min(it["fadeOut"], length)
            ach.append(f"afade=t=out:st={length - fo:.3f}:d={fo:.3f}")
        if it["start"] > 0:
            ms = int(round(it["start"] * 1000))
            ach.append(f"adelay={ms}|{ms}")
        ach += ["apad", f"atrim=duration={total:.3f}"]
        graph.append(f"[{k}:a]{','.join(ach)}[t{j}]")
        (music_labels if it["role"] == "music" else voice_labels).append(f"t{j}")

    if len(voice_labels) > 1:
        graph.append(f"{''.join(f'[{x}]' for x in voice_labels)}amix=inputs={len(voice_labels)}:duration=first:normalize=0[voice]")
    else:
        graph.append(f"[{voice_labels[0]}]anull[voice]")
    final_a = "voice"
    if music_labels:
        if len(music_labels) > 1:
            graph.append(f"{''.join(f'[{x}]' for x in music_labels)}amix=inputs={len(music_labels)}:duration=first:normalize=0[music]")
        else:
            graph.append(f"[{music_labels[0]}]anull[music]")
        ducked = [it for it in items if it["role"] == "music" and it["duck"]]
        if ducked:
            graph.append("[voice]asplit=2[voicemix][voicekey]")
            graph.append("[music][voicekey]sidechaincompress=threshold=0.03:ratio=10:attack=15:release=450:makeup=1[musicd]")
            graph.append("[voicemix][musicd]amix=inputs=2:duration=first:normalize=0[mixed]")
        else:
            graph.append("[voice][music]amix=inputs=2:duration=first:normalize=0[mixed]")
        final_a = "mixed"
    if s.get("normalizeLoudness"):
        graph.append(f"[{final_a}]loudnorm=I={float(s['loudnessTarget']):.1f}:TP=-1.5:LRA=11,aresample=48000,"
                     f"atrim=duration={total:.3f}[aout]")
    else:
        graph.append(f"[{final_a}]atrim=duration={total:.3f}[aout]")

    # ---- text overlays ------------------------------------------------------------------
    vlast = vacc
    for j, x in enumerate(timeline["tracks"]["text"]):
        if x["start"] >= total:
            continue
        tf = tmp_dir / f"{out_path.stem}.text{j}.txt"
        text_files[str(tf)] = x["text"]
        draw = _drawtext(x["style"], tf, W, H, (x["start"], x["start"] + x["duration"]))
        graph.append(f"[{vlast}]{draw}[vt{j}]")
        vlast = f"vt{j}"
    graph.append(f"[{vlast}]trim=duration={total:.3f},format=yuv420p[vout]")

    args += [
        "-filter_complex", ";".join(graph),
        "-map", "[vout]", "-map", "[aout]",
        *spec.video_args, "-pix_fmt", "yuv420p", "-r", fps_s,
        *spec.audio_args, "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart", "-t", f"{total:.3f}",
        str(out_path),
    ]
    return RenderPlan(args=args, duration=total, width=W, height=H, fps=fps, text_files=text_files)


def _drawtext(st: dict, textfile: Path, W: int, H: int, window: tuple[float, float] | None) -> str:
    """drawtext filter reading the user's text from a file (never spliced into the graph)."""
    size = max(8, int(round(st["size"] * min(W, H) / 1080)))
    font = font_file(st["font"], bool(st.get("bold")))
    parts = [f"textfile={_esc(str(textfile))}", f"fontsize={size}", f"fontcolor=0x{st['color'][1:]}",
             f"x=max(0\\,min(w-text_w\\,w*{st['x']:.3f}-text_w/2))",
             f"y=max(0\\,min(h-text_h\\,h*{st['y']:.3f}-text_h/2))",
             "line_spacing=6", "expansion=none"]
    if window:
        parts.append(f"enable='between(t\\,{window[0]:.3f}\\,{window[1]:.3f})'")
    if font:
        parts.insert(1, f"fontfile={_esc(font)}")
    if st["bgOpacity"] > 0:
        parts += ["box=1", f"boxcolor=0x{st['bgColor'][1:]}@{st['bgOpacity']:.2f}", f"boxborderw={max(4, size // 4)}"]
    else:
        parts += ["shadowcolor=black@0.6", f"shadowx={max(1, size // 24)}", f"shadowy={max(1, size // 24)}"]
    return "drawtext=" + ":".join(parts)


def transition_preview_timeline(timeline: dict, clip_index: int, context: float = 1.5) -> dict:
    """A tiny timeline with just the two clips around a transition, for a quick preview."""
    import copy
    clips = timeline["tracks"]["video"]
    if not (0 <= clip_index < len(clips) - 1) or not clips[clip_index].get("transitionOut"):
        raise PlanError("There's no transition after that clip.")
    a, b = copy.deepcopy(clips[clip_index]), copy.deepcopy(clips[clip_index + 1])
    d = a["transitionOut"]["duration"]
    keep = d + context
    if a["kind"] == "video":
        a["in"] = max(a["in"], a["out"] - keep * a["speed"])
    else:
        a["duration"] = min(a["duration"], keep)
    if b["kind"] == "video":
        b["out"] = min(b["out"], b["in"] + keep * b["speed"])
    else:
        b["duration"] = min(b["duration"], keep)
    b["transitionOut"] = None
    t = copy.deepcopy(timeline)
    t["tracks"]["video"] = [a, b]
    t["tracks"]["audio"] = []
    t["tracks"]["text"] = []
    t["settings"] = {**t["settings"], "normalizeLoudness": False}
    return t


def estimate_size_bytes(duration: float, width: int, height: int, quality: str) -> int:
    """Rough estimate from typical x264 bits-per-pixel at each CRF. Shown as 'about'."""
    bpp = {"low": 0.045, "medium": 0.07, "high": 0.11}.get(quality, 0.08)
    video_bps = width * height * 30 * bpp
    return int((video_bps + 192_000) / 8 * duration)


def is_finite(v: Any) -> bool:
    return isinstance(v, (int, float)) and math.isfinite(v)
