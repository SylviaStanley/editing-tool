import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

/** A few tiny generated clips (needs ffmpeg on PATH). The library is fresh per run (see config). */
export default function globalSetup() {
  const tmp = path.join(os.tmpdir(), "clipship-e2e");
  fs.rmSync(path.join(tmp, "clips"), { recursive: true, force: true });
  const clips = path.join(tmp, "clips", "Gemini clips");
  fs.mkdirSync(clips, { recursive: true });
  for (const [name, size] of [["Scene_1.mp4", "640x360"], ["Scene_2.mp4", "640x360"], ["Scene_3.mkv", "640x360"]]) {
    execFileSync("ffmpeg", [
      "-hide_banner", "-loglevel", "error", "-y",
      "-f", "lavfi", "-i", `testsrc2=size=${size}:rate=24:duration=2`,
      "-f", "lavfi", "-i", "sine=frequency=330:duration=2",
      "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path.join(clips, name),
    ]);
  }
  fs.writeFileSync(path.join(clips, "broken.mp4"), "not really a video");
  const music = path.join(tmp, "clips", "Music");
  fs.mkdirSync(music, { recursive: true });
  execFileSync("ffmpeg", [
    "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=10",
    "-c:a", "libmp3lame", "-b:a", "128k", path.join(music, "theme.mp3"),
  ]);
  fs.writeFileSync(path.join(tmp, "subs.srt"),
    "1\n00:00:00,500 --> 00:00:01,800\nHello there\n\n2\n00:00:02,000 --> 00:00:03,500\nSecond line\n");
}
