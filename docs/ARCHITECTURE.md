# Architecture

```
Browser (React + TypeScript + Tailwind, built by Vite)
   │  JSON REST + Server-Sent Events (job progress)
FastAPI on 127.0.0.1:8765  ──  serves the built UI from frontend/dist
   ├─ api/        HTTP routes (projects, media, fs, jobs, editor, autoedit, exports, publish, system)
   ├─ core/       projects + revisions (undo/redo), timeline model + operations, media import, Scene parser,
   │              Auto Edit, deterministic analysis (volume/colour match, silence), SRT, exporter
   ├─ media/      ffprobe inspection, thumbnails, preview copies, capability check, FFmpeg runner,
   │              render planner (timeline → one FFmpeg filter graph, used for previews and exports)
   ├─ jobs/       in-process queue; 2 worker threads that run FFmpeg subprocesses
   ├─ publish/    OAuth (loopback redirect, PKCE), keychain secrets, YouTube resumable upload,
   │              Facebook/Instagram Reels (rupload), publish service with retry
   └─ store/      SQLite (stdlib sqlite3) + SQL migrations
```

## Principles
- **One process, no extra services.** Heavy work happens in FFmpeg subprocesses, so a small thread pool keeps the API responsive. No Celery, Redis or Docker.
- **Non-destructive.** Sources are read only. Every write goes through `core/safepath.ensure_writable`, which only allows paths inside the library folder. A project is a JSON edit decision list stored as revisions in SQLite.
- **Same pipeline for preview and export** (from Phase 2): the render planner turns the timeline into one FFmpeg command, so a rendered preview matches the export.
- **Ready for AI later.** All edits are timeline operations through one API, so a future AI module would suggest operations through the same API without architecture changes.

## Media flow
1. **Import:** the path is validated against allowed roots, then FFprobe JSON is turned into `MediaInfo` (duration, size, fps, rotation, audio streams).
2. **Derive job:** a thumbnail (JPEG, 480 px) is made, plus a **preview copy** (540p H.264) *only* when the source won't play smoothly in browsers (MKV, HEVC, ProRes, >1920 px). Mac uses VideoToolbox for this when available.
3. **Cache:** files are keyed by (path, size, mtime) under `Library/cache`, so they're reused across projects and re-made if the source changes. The cache is always safe to delete.
4. **Playback:** `/api/media/{id}/play` streams the source or its preview copy with HTTP Range support for seeking.

## Render pipeline
`media/render_plan.plan_render()` turns a normalised timeline into one FFmpeg command: per-clip trim (input `-ss/-t`),
speed, rotation, crop, colour, aspect fit (crop / blurred / colour / resize), freeze frames and title cards, `xfade`
transitions with matching audio crossfades, the music/narration track (with ducking), noise reduction, loudness
normalisation, and text/subtitles via `drawtext` reading text from files. The same plan renders the accurate preview
(540p, fast) and the export (x264 presets: Low CRF 26 veryfast 720p, Medium CRF 22 medium 1080p, High CRF 18 slow 1080p;
AAC 192 kbps; `+faststart`). An untouched single H.264/AAC clip is stream-copied instead. Exports are written to a hidden
`.part` file, checked with ffprobe (codec and duration), then renamed.

## Publishing
- Your own Google / Meta developer apps (see `OAUTH-GOOGLE.md`, `OAUTH-META.md`). Client secrets and tokens are stored
  with `keyring` in the OS keychain; SQLite only records which accounts are connected.
- One job per platform. Upload sessions are saved on the publication row, so Retry resumes and can detect an upload
  that actually completed (no duplicates).
- Checks before upload: Facebook Reels 3–90 s, Instagram 3 s–15 min / 300 MB / ≤1920 px wide, 9:16 warnings,
  YouTube title/description/tag limits. The AI answer maps to `status.containsSyntheticMedia` (YouTube) and
  `is_ai_generated` (Instagram container, Facebook Reel finish).
- Tests use fake platform endpoints only (`backend/tests/fakes.py`).

## Security
- Binds to `127.0.0.1`. Requests with a non-local `Host` header are refused, which blocks DNS rebinding.
- A per-launch token is injected into the served page and is required on every `/api` call. CORS only allows the app's own origin, so other websites can't read the token or call the API.
- FFmpeg is always run with an argument list (never a shell). Filenames are passed as separate arguments after `-i` or `--`.
- OAuth callbacks need a valid single-use `state` (10 minutes). Logs scrub anything that looks like a token, and HTTP client request logging is off.
- Uploads are stored under a sanitised name. Folder browsing is limited to the home folder and external volumes (override with `CLIPSHIP_BROWSE_ROOTS`).

## Configuration (environment variables)
| Variable | Default |
|---|---|
| `CLIPSHIP_PORT` | `8765` |
| `CLIPSHIP_LIBRARY` | `~/Clip&Ship Library` |
| `CLIPSHIP_FFMPEG` / `CLIPSHIP_FFPROBE` | `ffmpeg` / `ffprobe` on PATH |
| `CLIPSHIP_BROWSE_ROOTS` | home + `/Volumes` (Mac) / `/media`, `/mnt` (Linux) / drive letters (Windows) |
| `CLIPSHIP_PUBLISHING` | off. Set to `1` to show the Publish feature (YouTube, Instagram, Facebook) |
