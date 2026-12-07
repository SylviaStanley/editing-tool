# Clip & Ship v1 — Pre-Implementation Plan

*Edit once. Ship everywhere.*
Status: **Approved by Adora on 5 Dec 2026 (all section 10 defaults accepted). Phase 1 complete.**
Prepared 5 Dec 2026. Platform API facts below were checked against official docs on that date (sources at the end).

---

## 0. What I reviewed

- **Project folder** `/Users/adorajade/Next Step/SMART AI CREATIONS/Clip&Ship` is **empty**, so this is a greenfield build. Nothing to migrate.
- **The spec** (sections 1–22), read in full. Where I think a requirement can't be met exactly as written, I say so in section 1 rather than changing it quietly.
- **Tools on your Mac:** I couldn't check these from here, because my shell runs in a sandbox and not on the Mac itself. Phase 1 adds a **"System check"** screen and a `check` script that report the FFmpeg version, encoders (libx264, AAC) and filters (xfade, drawtext, subtitles, afftdn, loudnorm). They also report the Python and Node versions.

---

## 1. Technical risks and limitations (please read)

### 1.1 Browser limits on importing files
- **A browser never gives a web page the real path of a dropped or picked file.** It hands over a copy of the bytes. So:
  - **Drag-and-drop** has to *upload* (copy) the file into the project's media folder. That uses disk space. The spec says "avoid unnecessary duplication", and this duplication can't be avoided in a browser.
  - **Folder selection** with the browser's folder picker has the same problem.
- **My proposal:** add a built-in **"Browse my computer" picker**. It's a small file browser drawn by the app and served by the local backend, which *can* read real paths. Files imported this way are **referenced in place, not copied**. Drag-and-drop stays available as a convenience that copies, and the app labels it that way. Auto Edit's "select a folder" uses the built-in picker, so nothing gets copied.
- Alternative (not recommended): a native OS dialog through Python's `tkinter`. It's missing from some Python installs, Homebrew's in particular, and it behaves badly when called from a server thread.

### 1.2 Preview is not the same thing as the final render
- HTML5 `<video>` plays one file at a time. It **can't show transitions, overlays, aspect changes or audio mixes live**. The plan:
  - **Instant preview** (no rendering): clips play back to back from small preview copies. Brightness, contrast and saturation are approximated with CSS filters. Crop and aspect ratio are approximated with a CSS frame. Text is drawn as an HTML overlay.
  - **Accurate preview** (one click, rendered): a quick low-resolution render (540p, fast settings) made with the **same FFmpeg pipeline as the export**. A transition preview renders only the ~4 seconds around the transition, so it's quick.
- Instant preview is approximate. The rendered preview and the export match each other.

### 1.3 "Avoid unnecessary re-encoding"
- Copying without re-encoding (stream copy) only works when **no transitions, effects, crops, speed changes, text or audio processing** are used, *and* every clip shares the same codec, resolution, frame rate and audio format.
- Export checks for this case and uses a fast lossless join when it can. Any real edit needs a re-encode. That's a limit of the video formats, not of the app.

### 1.4 Transitions shorten the video
- A 1-second crossfade overlaps two clips by 1 second, so the total length drops by 1 second, and the audio has to overlap too.
- To protect narration, each transition gets an **audio mode**:
  - **Crossfade audio** (default): equal-power crossfade.
  - **Preserve all audio**: holds the last and first frames to make room for the transition, so no speech overlaps or gets cut. Adds the transition time to the length.
  - **Hard cut audio**: the video transitions but the audio cuts cleanly in the middle.
- A transition is limited to just under half the shorter neighbouring clip. The UI enforces this.

### 1.5 Platform publishing limits (verified 5 Dec 2026)

| | YouTube | Instagram | Facebook |
|---|---|---|---|
| Account needed | Any channel | **Professional** (Business or Creator) account **linked to a Facebook Page** | A **Page** (Reels API can't post to a personal profile) |
| Upload of a local file | Yes (resumable) | Yes, but **only through Facebook Login for Business** (resumable upload). The Instagram-Login variant needs a *public URL*, which a local app doesn't have. | Yes (rupload, resumable) |
| Length limits | Long-form OK | Reels 3 s – 15 min, ≤ 300 MB, max width 1920 px | Reels **3 – 90 s**, 9:16, 24–60 fps |
| AI disclosure via API | **Yes**: `status.containsSyntheticMedia` | **Yes**: `is_ai_generated` on the media container (added June 2026) | **Yes**: `is_ai_generated` on `/{page}/video_reels` |
| Daily API limits | 100 uploads/day per project (default quota) | 100 API posts / 24 h | 30 API posts / 24 h per Page |

**Effects on the design:**
- **Facebook Reels max is 90 seconds.** A stitched Gemini video that runs longer can't go out as a Facebook Reel. The Publish screen will **warn before upload** and suggest posting it as a regular Page video instead (that's a different endpoint, and I can add it on request) or trimming it.
- **Instagram and Facebook need 9:16**, or at least look right only in 9:16. If the export is 16:9, the Publish screen offers a one-click 9:16 version made with your chosen aspect method.
- **AI disclosure is supported on all three platforms through the API**, so the mandatory Yes/No question maps straight onto a platform field everywhere. If a platform rejects the field (for example on an older API version), the app shows **manual steps** for that platform.

**YouTube settings mapping:**

| Spec setting | API field | Notes |
|---|---|---|
| Visibility | `status.privacyStatus` | Private / Unlisted / Public. Default **Private** (safest). Your call. |
| Made for kids: No | `status.selfDeclaredMadeForKids = false` | Sent explicitly |
| Paid promotion: No | `paidProductPlacementDetails.hasPaidProductPlacement = false` | **Must be sent explicitly.** Since 16 Nov 2026 it no longer defaults to false. |
| AI disclosure | `status.containsSyntheticMedia` | From the mandatory question |
| Age restriction: Off | — | **Not settable through the Data API as far as I can find.** Off is YouTube's default, so the "Off" default works. If you switch it **On**, the app explains that you need to set it in YouTube Studio and links to the video. I'll re-verify in Phase 6. |
| Tags / hashtags | `snippet.tags`; hashtags go into title or description | |

### 1.6 OAuth for a local app (the biggest practical hurdle)
- Clip & Ship has no server of its own, so **you need your own Google Cloud project and your own Meta developer app**. Both are free. I'll write step-by-step setup guides. The client IDs and secrets stay on your machine.
- **Google:** while the OAuth app is in "Testing" mode, refresh tokens for sensitive scopes like `youtube.upload` **expire after about 7 days**, so you'd reconnect weekly. Moving to "In production" for personal use may need Google verification. Workable, but worth knowing about.
- **Meta:** an app in Development mode works for accounts that hold a role on the app (you), with no App Review. Publishing for *other people's* accounts would need App Review and Business Verification, which is out of scope for v1.
- **Redirect URIs:** both platforms allow `http://localhost` callbacks for desktop or development use. I'll confirm the exact rules when I build Phase 6.

### 1.7 Other honest limits
- **Noise reduction** with FFmpeg filters (`afftdn`, plus high-pass and low-pass) cuts hiss and hum well but **can dull or thin speech** at Medium and Strong. No promise of perfect speech preservation. A before/after A/B toggle is included.
- **Colour matching** uses simple statistics (average brightness and colour per clip from sampled frames, then a matching brightness, contrast and colour-balance adjustment). It evens out clips. It can't match complex grading.
- **Silence detection** only **marks** silent ranges for you to review. It never cuts anything automatically.
- **Subtitle burn-in and text** need FFmpeg built with `libass` and `freetype`. Homebrew's FFmpeg normally has both. The System check will confirm.
- **Hardware encoding:** Apple's VideoToolbox encoder is fast but gives lower quality per megabyte. I'll use **libx264 for exports** (quality) and VideoToolbox **only for previews** on Macs (speed), falling back to libx264 on other systems.
- **"No application-imposed export limits"** is guaranteed. Platform limits (like Facebook's 90 s) are separate, and I'll show them as warnings, not blocks on export.
- **Linux** needs a running Secret Service (GNOME Keyring or KWallet) for token storage. Documented in troubleshooting.

---

## 2. Simplest viable architecture

```
 Browser (localhost:5173 in dev / served by backend in normal use)
 ┌───────────────────────────────────────────────┐
 │ React + TS + Tailwind                          │
 │  Workspace · Media · Preview · Storyboard      │
 │  Arrange / Fix / Enhance / Publish panels      │
 └───────────────┬───────────────────────────────┘
                 │ JSON REST  + Server-Sent Events (job progress)
 ┌───────────────▼───────────────────────────────┐
 │ FastAPI (bound to 127.0.0.1 only)              │
 │  api/        routes (projects, media, jobs,…)  │
 │  core/       timeline model, validation,       │
 │              scene parser, undo history        │
 │  media/      ffprobe inspect, thumbnails,      │
 │              proxies, render planner →         │
 │              FFmpeg argument builder           │
 │  jobs/       job queue + runner thread that    │
 │              spawns FFmpeg subprocesses,       │
 │              parses -progress, supports cancel │
 │  publish/    youtube.py, meta_instagram.py,    │
 │              meta_facebook.py (plugin-style)   │
 │  store/      SQLite (stdlib sqlite3), keyring  │
 └───────┬────────────────────────┬──────────────┘
         │ subprocess (arg lists, │ HTTPS (only when
         │ never shell=True)      │ connecting/publishing)
     FFmpeg / FFprobe        Google / Meta APIs
```

**Key choices:**
- **One process.** FastAPI plus a small in-process job queue (a thread). The heavy work runs in **FFmpeg subprocesses**, so the API stays responsive. No Celery, Redis or Docker. Only 1–2 render jobs run at once.
- **Progress** comes from FFmpeg's `-progress pipe:1` output and is streamed to the UI over **Server-Sent Events** (built into FastAPI, no extra library). Cancel stops the subprocess and cleans its temp files.
- **Normal use:** the frontend is built once to static files that FastAPI serves, so a non-technical user runs **one launcher script** and the browser opens. Node is only needed for development and building.
- **Ready for AI later:** the timeline is a plain JSON document with a versioned schema, and every edit goes through one `apply_operation()` function. A future AI module would just suggest operations through the same API. Publishers and transitions sit behind small interfaces, so new ones are added without touching the rest.

---

## 3. Repository structure

```
Clip&Ship/
├── README.md
├── docs/
│   ├── ARCHITECTURE.md
│   ├── DATABASE.md            # schema
│   ├── API.md                 # REST contracts (+ FastAPI's auto /docs)
│   ├── SETUP-macOS.md / SETUP-Windows.md / SETUP-Linux.md
│   ├── OAUTH-GOOGLE.md / OAUTH-META.md
│   └── TROUBLESHOOTING.md
├── scripts/
│   ├── install.sh / install.ps1      # venv + pip + npm build
│   ├── start.sh / start.ps1 / start.command (mac double-click)
│   └── check.py                      # FFmpeg/Python capability check
├── backend/
│   ├── pyproject.toml / requirements.txt
│   ├── clipship/
│   │   ├── main.py            # app factory, CORS, static serving
│   │   ├── config.py          # paths, ports, data dir
│   │   ├── api/               # projects.py media.py timeline.py jobs.py
│   │   │                      # export.py publish.py system.py fs.py
│   │   ├── core/              # timeline.py (model+ops) history.py
│   │   │                      # scenes.py validation.py safepath.py
│   │   ├── media/             # probe.py thumbs.py proxy.py
│   │   │                      # render_plan.py ffmpeg_args.py
│   │   │                      # transitions.py audio.py color.py text.py
│   │   ├── jobs/              # queue.py runner.py progress.py
│   │   ├── publish/           # base.py youtube.py instagram.py
│   │   │                      # facebook.py oauth.py tokens.py
│   │   └── store/             # db.py migrations/*.sql
│   └── tests/                 # unit/ integration/ fixtures (tiny
│                              # FFmpeg-generated test clips)
└── frontend/
    ├── package.json, vite.config.ts, tailwind.config.ts, tsconfig.json
    ├── src/
    │   ├── main.tsx, App.tsx
    │   ├── api/               # typed client
    │   ├── state/             # project store (React context + reducer)
    │   ├── components/        # Panel, Button, Tooltip, Slider, Modal…
    │   ├── features/          # media/ preview/ storyboard/ arrange/
    │   │                      # fix/ enhance/ publish/ export/ autoedit/
    │   └── styles/
    └── e2e/                   # Playwright tests
```

**App data** (kept separate from the code) lives in `~/Clip&Ship Library/` by default and can be changed in settings:

```
Clip&Ship Library/
  clipship.db
  projects/<project-id>/
    imported/   # only drag-dropped copies
    cache/      # thumbnails, proxies, waveforms, preview renders (safe to delete)
  exports/      # default output folder
```

---

## 4. UI layout

Premium dark theme (near-black slate `#0B0F17`, panels `#111827`, cyan `#22D3EE` and blue `#3B82F6` accents, soft 16 px radius). Inter or system font, 150–200 ms transitions, glow used only on the active element.

```
┌──────────────────────────────────────────────────────────────────────┐
│ ◈ Clip & Ship   [Project ▾ My Dino Short ✎]  saved ✓   ↶ ↷   [Manual|Auto]   [Export] [Publish ➜] │
├────────────┬───────────────────────────────────────────┬─────────────┤
│ MEDIA      │                                           │ QUICK       │
│ [+ Import] │          LARGE VIDEO PREVIEW              │ ACTIONS     │
│ ┌──┐ ┌──┐  │          (aspect frame 16:9/9:16/1:1)     │             │
│ │S1│ │S2│  │                                           │ ⟷ Arrange   │
│ └──┘ └──┘  │   ▶  00:12.4 / 01:05.0  ━━━━●━━━━  ⛶ 🔊   │ 🛠 Fix       │
│ 0:08 1080p │   [Clip | Project]  [Instant | Rendered]  │ ✨ Enhance  │
│ 24fps 🔊   │                                           │ 🚀 Publish  │
│            │                                           │ (selected   │
│            │                                           │  category's │
│            │                                           │  controls;  │
│            │                                           │  "Advanced ▸│
│            │                                           │  " reveals  │
│            │                                           │  more)      │
├────────────┴───────────────────────────────────────────┴─────────────┤
│ STORYBOARD  [Storyboard | Timeline]                                   │
│ ┌─S1─┐ ◇ ┌─S2─┐ ◇ ┌─S3─┐ ◇ ┌─S4─┐      ◇ = transition chip (click)   │
│ │▒▒▒▒│   │▒▒▒▒│   │▒▒▒▒│   │▒▒▒▒│                                     │
│ ♪ narration ───────────────   ♪ music ═══════════════                 │
└──────────────────────────────────────────────────────────────────────┘
```

**Categories (right panel):**
- **Arrange:** trim, split, duplicate, remove, reorder, speed, freeze frame, transitions (one or all).
- **Fix:** rotate, crop, aspect ratio (Crop to Fit / Fit with Background / Resize to Fit), noise reduction, mute or detach audio.
- **Enhance:** brightness, contrast, saturation, colour match, volume match or normalise, fades, music and narration tracks, ducking, text, titles, subtitles.
- **Publish:** shortcut to the Publish screen.

**Other screens:**
- **Auto Edit:** a step-by-step wizard (Folder → Detected scenes and validation with inline fixes → Transition and duration → Enhancements → Create project). It ends in Manual mode with the generated project, and never exports or publishes.
- **Export:** a modal with filename, folder, quality (**High** preselected; Low and Medium always visible), resolution, estimated size, then progress, elapsed time, time remaining, Cancel, and Open folder.
- **Publish:** a full-screen step flow (platforms → accounts → shared metadata plus per-platform overrides → settings → **AI question with no answer preselected** → review → **Approve & Publish** → a result card for each platform with Retry).
- Tooltips on every icon-only control. Advanced options are collapsed by default.

---

## 5. Dependencies

**Not installed by the app; you install these once.**

| Tool | Why |
|---|---|
| FFmpeg ≥ 6 (includes FFprobe) | All processing. Mac: `brew install ffmpeg` |
| Python ≥ 3.11 | Backend |
| Node.js ≥ 20 LTS | Building the frontend (dev only) |

**Backend Python packages (proposed: 6 runtime + 1 test)**

| Package | Why | Spec status |
|---|---|---|
| fastapi | Backend framework | In spec |
| uvicorn | Server that runs FastAPI | Required by FastAPI |
| python-multipart | Receiving drag-and-drop uploads | **Needs your approval** (only needed for drag-drop) |
| httpx | HTTPS calls to YouTube and Meta, including resumable uploads. Also used by FastAPI's test client. | **Needs your approval.** I'm choosing this instead of Google's heavier `google-api-python-client`. |
| keyring | Stores OAuth tokens in macOS Keychain, Windows Credential Manager or Linux Secret Service | **Needs your approval.** It's how the spec's "OS credential storage" requirement gets met. |
| pytest | Backend tests | In spec |

SQLite uses Python's built-in `sqlite3` (no ORM). No numpy, Pillow or OpenCV: thumbnails and statistics come from FFmpeg.

**Frontend npm packages**

| Package | Why | Spec status |
|---|---|---|
| react, react-dom, typescript, vite, @vitejs/plugin-react | Core | In spec |
| tailwindcss (+ its Vite plugin) | Styling | In spec |
| @playwright/test | E2E tests | In spec |

- **No** drag-and-drop library (native HTML5 drag events), **no** state library (React context and a reducer), **no** UI kit, **no** icon pack (inline SVG icons).
- **Not used:** RNNoise. Only if you ask for it later.

---

## 6. How local video processing works

1. **Import:** the file path is validated (real file, allowed extension, inside an allowed location, readable). Then `ffprobe -print_format json` gives the duration, resolution, fps, rotation and audio streams. A corrupt or unsupported file produces a clear error such as "Laboratory.mp4 could not be read: no video stream found."
2. **Thumbnails and preview copies** (background jobs): one JPEG thumbnail, and a **540p H.264 preview copy** made only when the source won't play smoothly in the browser (MKV, HEVC, 4K, ProRes, and so on). They're cached under `cache/` with keys built from the file's path, size and modified time, so they're reused until the source changes.
3. **Render planner** (pure Python, fully unit-tested): turns the timeline JSON into one FFmpeg command:
   - Each clip gets a chain of `trim/atrim` → `setpts` (speed) → `transpose` (rotate) → `crop` → `scale/pad` or blurred background (aspect) → `eq` / `colorbalance` (colour) → `tpad` (freeze).
   - Clips are joined with **`xfade`** (fade, fadeblack, fadewhite, slideleft, slideright, wipeleft, dissolve, zoomin) and **`acrossfade`**, or with `concat` when there's no transition.
   - Audio: `volume`, `afade`, `afftdn` and filters (noise), `amix` (music and narration), `sidechaincompress` (ducking), `loudnorm` (normalise), `silencedetect` (analysis only).
   - Text and subtitles: `drawtext` and `subtitles` (SRT written from the timeline).
4. **Execution:** the `subprocess.Popen([...args])` **argument list**, never `shell=True`. User text (titles, subtitles) is written to temp files and passed by file path, never spliced into the filter string. Output goes to a temp file and is renamed into place only when it succeeds.
5. **Export presets** (libx264 + AAC 192k, `-movflags +faststart`, yuv420p):

| Preset | Resolution | Encoder settings |
|---|---|---|
| Low | 720p | CRF 26, `veryfast` |
| Medium | 1080p | CRF 22, `medium` |
| **High** (default) | 1080p | CRF 18, `slow` |

   Source or 4K options are offered only when the source is that big, so nothing gets upscaled. Estimated size is a bitrate heuristic, labelled "approximately". After rendering, the output is re-probed to validate it.
6. **Memory:** FFmpeg streams from disk, and Python never loads a video into memory. Temp files are deleted on success, cancel and failure, and also at startup (anything older than 24 h).

---

## 7. How non-destructive editing works

- **Source files are read-only to the app.** It never writes, renames or deletes them. Every write goes through a guard that only allows paths inside the app's library folder or the chosen export folder.
- **A project is a JSON "edit decision list"**, for example:

```json
{
  "schemaVersion": 1,
  "settings": {"aspect": "9:16", "aspectMethod": "fit_blur", "fps": 30},
  "tracks": {
    "video": [
      {"id": "c1", "mediaId": "m1", "in": 0.0, "out": 7.5, "speed": 1.0,
       "rotate": 0, "crop": null, "color": {"brightness": 0, "contrast": 1},
       "audio": {"muted": false, "volume": 1.0, "denoise": null},
       "transitionOut": {"type": "crossfade", "duration": 0.8, "audioMode": "crossfade"}}
    ],
    "audio": [{"id": "a1", "mediaId": "m9", "role": "music", "start": 0,
               "in": 0, "out": 60, "volume": 0.3, "fadeIn": 1, "duck": true}],
    "text": [{"id": "t1", "kind": "title", "text": "…", "start": 0, "dur": 3}]
  },
  "sceneOverrides": {"m4": 3}
}
```

- **Every edit is an operation** (`move_clip`, `trim_clip`, `split_clip`, `set_transition`, …) applied by `core/timeline.py`. It's validated (for example, a transition can't exceed the clip length), then saved.
- **Undo and redo:** each operation saves a full snapshot of the timeline. These are small (kilobytes), and the history keeps the last 200. Undo moves back one, redo moves forward. The history survives a restart.
- **Autosave:** every operation is saved straight away, so nothing is lost on a crash. **"Save"** creates a named checkpoint. **"Restore last saved"** jumps back to that checkpoint, and that jump can itself be undone.
- **Manual and Auto modes share one project model.** Auto Edit only *generates* operations, so switching modes never loses work.
- **Scene number corrections** are stored in `sceneOverrides`. Files are never renamed.

**SQLite tables (summary):**
- `projects`: id, name, created, updated, current_rev, saved_rev
- `revisions`: project_id, rev, timeline_json, op_label, created
- `media`: id, project_id, path, imported_copy, size, mtime, probe_json, thumb_path, proxy_path, scene_no
- `jobs`: id, type, status, progress, started, finished, error, output
- `exports`: id, project_id, path, preset, created
- `accounts`: platform, display_name, external_id. Tokens are **not** stored here; they live in the OS keychain.
- `publications`: id, project_id, export_id, platform, status, remote_id, remote_url, error, attempts

Retrying a failed upload skips any platform that already has a `published` row, so nothing gets duplicated.

**Scene parser:** case-insensitive regex `(?<![a-z])scene[\s_\-]*0*([1-9]\d*)(?!\d)`. It matches `Scene_5_Dinosaur`, `Laboratory_Scene_6` and `scene4`, and ignores `1080p`, `2026-12-05` and `Scenery_3`. I tested it on every example in your spec. `Scene_0` and `MyScene_2` ("Scene" glued to a preceding word) are **not** detected; they're flagged for you to assign manually, and `Scene_0` gets the message "Scene numbering must begin at 1". More than one Scene token in a name, or none, is also flagged for manual assignment.

---

## 8. Security

- Uvicorn binds to `127.0.0.1` only.
- CORS is limited to the app's own origin, and a random per-launch token is required on API requests, so other websites can't drive the local API.
- Paths go through `safepath.py`: resolved, symlinks checked, an allow-list of roots, so `..` tricks are blocked.
- FFmpeg runs from argument lists only, user text goes in through files, and filenames are passed as arguments, never as filter text.
- OAuth tokens live only in the backend and the OS keychain. The frontend only ever sees "Connected as X". Logs scrub anything that looks like a token.
- Nothing uploads without the explicit **Approve & Publish** click.

---

## 9. Phased implementation plan

Each phase ends with working, testable functionality, a short demo checklist for you, and a report of what's incomplete. **I'll stop and ask before starting each phase.**

| Phase | Delivers | You can test |
|---|---|---|
| **1 Foundation** | Repo, install and start scripts, System check, FastAPI + SQLite + migrations, project CRUD (create, rename, open, duplicate, delete with confirm), built-in file browser + drag-drop import, ffprobe inspection, thumbnails, preview copies, media library cards, HTML5 preview of a single clip, dark UI shell with all four category tabs (placeholders) | Run `start.command`, create a project, import Gemini clips, see duration, resolution, fps and audio, play them |
| **2 Manual Editing** | Storyboard + simple timeline, drag reorder, trim, split, duplicate, remove, rotate, crop, speed, freeze frame, transitions (all 9 incl. zoom) per clip or to all, audio modes, undo/redo, autosave and checkpoints, instant + rendered preview, transition preview | Build a sequence, add crossfades, undo/redo, render a preview |
| **3 Auto Edit** | Folder import through the picker, scene parser, validation with the exact messages from the spec, inline scene fixes, numeric ordering, transition and enhancement presets, generates an editable project | Point at a Gemini folder with a gap or duplicate, see the errors, fix, generate |
| **4 Audio & Video Enhancements** | Mute, detach, replace audio; music and narration tracks with position, trim, volume, fades; ducking; loudness normalise; noise reduction Light/Medium/Strong with A/B; silence markers; brightness, contrast, saturation; colour match; aspect conversion (3 methods + custom); text, titles, SRT import, subtitle editor | Clean up narration, add music with ducking, make a 9:16 version with blurred background, add a title |
| **5 Export** | Export modal, Low/Medium/High (High default), source or 4K when available, size estimate, progress, elapsed time, time remaining, cancel, output validation, open folder, stream-copy fast path | Export to MP4, cancel one midway, open the result |
| **6 Publishing** | OAuth (Google, Meta) with tokens in the keychain, connect and disconnect, platform selection, shared metadata + overrides, YouTube settings, IG and FB reel settings, mandatory AI question, review screen, Approve & Publish, per-platform status, retry without duplicates, platform limit warnings, setup guides | Connect your accounts, publish a test video **as Private/Unlisted** first |
| **7 Testing & Polish** | Playwright E2E for main flows, performance pass (large files, many clips), Windows and Linux checks, UI refinement, error messages, full docs, troubleshooting, double-click launchers | Full walkthrough on the Mac mini |

**Testing throughout:**
- Pytest unit tests for the scene parser, validation, timeline operations, the render planner (exact FFmpeg args) and path safety.
- Integration tests that run real FFmpeg on 1–2 second generated test clips.
- Playwright E2E tests are added per phase, starting in Phase 1 with "create project → import → play".
- Publishing tests use mocked HTTP responses. A live test only happens with your OK.

---

## 10. Decisions I need from you

1. **Approve the plan and Phase 1** to start.
2. **Approve the three extra Python packages:** `python-multipart` (drag-drop), `httpx` (API calls), `keyring` (OS credential storage). Without `keyring` I can't meet "store tokens in OS credential storage".
3. **Built-in file browser** to reference files in place, plus drag-drop that copies (as in section 1.1). OK?
4. **Default YouTube visibility:** I propose **Private**. Unlisted or Public instead?
5. **Library location:** `~/Clip&Ship Library/` OK?
6. May I save this plan into the project folder as `docs/PLAN.md` when Phase 1 starts?

**Assumptions** (tell me if any are wrong):
- English-only UI.
- A single user on one machine.
- One video track (no picture-in-picture or overlapping video), with separate music, narration and text layers.
- Facebook posting is Reels to a Page. Regular Page videos and personal profiles are not included.

---

## Sources (checked 5 Dec 2026)
- YouTube Data API revision history (containsSyntheticMedia, quota, paidProductPlacement default change): https://developers.google.com/youtube/v3/revision_history
- YouTube quota and compliance audits: https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits
- Instagram Content Publishing: https://developers.facebook.com/docs/instagram-platform/content-publishing/
- IG User Media (Reels specs and parameters): https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media
- Instagram Platform changelog (is_ai_generated, 22 Jun 2026): https://developers.facebook.com/documentation/instagram-platform/changelog
- Facebook Reels Publishing API: https://developers.facebook.com/docs/video-api/guides/reels-publishing
- Page video_reels reference (is_ai_generated): https://developers.facebook.com/docs/graph-api/reference/page/video_reels
- Google 7-day refresh token in Testing mode (community reports): https://discuss.google.dev/t/oauth2-refresh-token-expiration-and-youtube-api-v3/160874
