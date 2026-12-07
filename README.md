# Clip & Ship

**Edit once. Ship everywhere.**

A lightweight, local-first video editor and social publisher for content creators. Import your
Google Gemini clips, arrange and polish them, and publish to YouTube, Instagram and Facebook.
All video processing happens on your own computer. No cloud, no subscription, no watermark.

> **Status: version 1.0.** Publishing to YouTube/Instagram/Facebook is **switched off for now** (the app edits and exports MP4s). The code is kept: start with `CLIPSHIP_PUBLISHING=1 scripts/start.sh` to turn it back on, then follow the setup guides below.

## Quick start (macOS)

```bash
brew install python@3.12 ffmpeg node     # one time
cd "/path/to/Clip&Ship"
scripts/install.sh                       # one time
scripts/start.sh                         # or double-click scripts/start.command
```

Your browser opens at <http://127.0.0.1:8765>. Press `Ctrl+C` in the terminal to stop.

Windows and Linux: see [docs/SETUP-Windows.md](docs/SETUP-Windows.md) and [docs/SETUP-Linux.md](docs/SETUP-Linux.md).

## Where things live

| What | Where |
|---|---|
| Your original videos | Wherever they already are. Clip & Ship **never** changes, moves or deletes them. |
| Projects database, cache | `~/Clip&Ship Library/` (change with the `CLIPSHIP_LIBRARY` environment variable) |
| Exports | `~/Clip&Ship Library/exports/` by default, or any folder you choose in the Export window |
| Sign-ins for YouTube / Facebook / Instagram | Your system keychain (never in files) |
| Drag-and-dropped copies | `~/Clip&Ship Library/projects/<id>/imported/` |

**Import vs. drag-and-drop:** browsers can't tell a web page where a dropped file lives, so drag-and-drop
has to *copy* the file into the project. The **Import** button opens Clip & Ship's own file browser, which
uses your videos where they are without copying them.

## Phases

| Phase | Status |
|---|---|
| 1 Foundation: projects, import, inspection, preview | ✅ Done |
| 2 Manual editing: storyboard, trim/split, transitions, undo/redo | ✅ Done |
| 3 Auto Edit: Scene-number detection and validation | ✅ Done |
| 4 Audio and video enhancements | ✅ Done |
| 5 Export (MP4, Low/Medium/High) | ✅ Done |
| 6 Publishing (YouTube, Instagram, Facebook) | ✅ Done |
| 7 Testing, polish, launchers | ✅ Done |

## Development

```bash
scripts/dev.sh                                    # backend + Vite hot-reload on http://127.0.0.1:5173
cd backend && .venv/bin/python -m pytest          # backend unit + integration tests
cd frontend && npm run build && npx playwright install chromium && npm run test:e2e
```

API docs (auto-generated) are at <http://127.0.0.1:8765/api/docs> while the app runs.

More: [Architecture](docs/ARCHITECTURE.md) · [Database](docs/DATABASE.md) · [API](docs/API.md) ·
[Troubleshooting](docs/TROUBLESHOOTING.md) · [Connect YouTube](docs/OAUTH-GOOGLE.md) · [Connect Facebook & Instagram](docs/OAUTH-META.md)
