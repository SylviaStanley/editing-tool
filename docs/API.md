# API reference

Base URL `http://127.0.0.1:8765`. Every `/api/*` call needs the header `x-clipship-token: <token>`, except
`/api/health` and the two OAuth callbacks (which are protected by a single-use `state` value instead).
`<img>`, `<video>` and `EventSource` can't send headers, so those URLs take `?token=`.
Errors return `{"detail": "human-readable message"}` (422 for invalid edits or requests, 404 for unknown ids).
Interactive, always-current docs with request/response schemas: <http://127.0.0.1:8765/api/docs>.

## Key ideas
- **Editing:** every change is `POST /api/projects/{id}/ops` with `{op, args}`. `GET /api/ops` lists the operations
  (`add_clips`, `move_clip`, `trim_clip`, `split_clip`, `set_speed`, `add_freeze`, `set_transition`, `set_all_transitions`,
  `set_clip_props`, `rotate_clip`, `set_settings`, `add_title_card`, `update_card`, `add_audio`, `update_audio`,
  `remove_audio`, `detach_audio`, `set_all_clip_audio`, `add_text`, `update_text`, `remove_text`, `set_subtitles`, …).
  Each returns the full `Project` and becomes one undo step.
- **Long work** (preview copies, rendered previews, exports, uploads) runs as a job. Watch `GET /api/jobs/events`
  (Server-Sent Events) or poll `GET /api/jobs/{id}`.
- **Export:** `POST /api/projects/{id}/export` with `{quality: low|medium|high, resolution: auto|720p|1080p|1440p|2160p|source,
  folder?, filename?}` returns `{exportId, jobId, path, fileName, fastPath}`. Existing files are never overwritten.
- **Publish:** `POST /api/projects/{id}/publish` with `{exportId, approved: true, aiGenerated: true|false,
  targets: [{platform, accountId, metadata}]}`. It refuses without `approved: true` and an explicit AI answer.
  Each target becomes a `publication` with status `queued → uploading → processing → published | failed | cancelled`.
  Retrying reuses the same row and resumes; an already-published export is never uploaded twice to the same account.
- Tokens never appear in any response. Account endpoints return names and status only.

## Endpoints

### System
| Method | Path | Notes |
|---|---|---|
| GET | `/api/health` |  |
| GET | `/api/system/check` |  |

### Files
| Method | Path | Notes |
|---|---|---|
| GET | `/api/fs/roots` | Shortcuts shown in the picker; only locations inside the allowed browse roots. |
| GET | `/api/fs/list` |  |

### Projects
| Method | Path | Notes |
|---|---|---|
| GET | `/api/projects` |  |
| POST | `/api/projects` |  |
| GET | `/api/projects/{project_id}` |  |
| PATCH | `/api/projects/{project_id}` |  |
| DELETE | `/api/projects/{project_id}` |  |
| PUT | `/api/projects/{project_id}/timeline` |  |
| POST | `/api/projects/{project_id}/save` |  |
| POST | `/api/projects/{project_id}/restore` |  |
| POST | `/api/projects/{project_id}/undo` |  |
| POST | `/api/projects/{project_id}/redo` |  |
| POST | `/api/projects/{project_id}/duplicate` |  |

### Media
| Method | Path | Notes |
|---|---|---|
| GET | `/api/projects/{project_id}/media` |  |
| POST | `/api/projects/{project_id}/media/import` |  |
| POST | `/api/projects/{project_id}/media/import-folder` |  |
| POST | `/api/projects/{project_id}/media/upload` |  |
| DELETE | `/api/media/{media_id}` |  |
| GET | `/api/media/{media_id}/thumb` |  |
| GET | `/api/media/{media_id}/play` | Streams the source (or its preview copy) with HTTP Range support for seeking. |

### Jobs
| Method | Path | Notes |
|---|---|---|
| GET | `/api/jobs` |  |
| POST | `/api/jobs/{job_id}/cancel` |  |
| GET | `/api/jobs/events` | Server-Sent Events: pushes job changes so the UI can show live progress. |
| GET | `/api/jobs/{job_id}` |  |

### Editing
| Method | Path | Notes |
|---|---|---|
| GET | `/api/ops` |  |
| POST | `/api/projects/{project_id}/ops` |  |
| POST | `/api/projects/{project_id}/preview` |  |
| GET | `/api/previews/{preview_id}/play` |  |
| GET | `/api/audio-previews/{audio_id}/play` |  |

### Auto edit & analysis
| Method | Path | Notes |
|---|---|---|
| GET | `/api/projects/{project_id}/autoedit/scan` |  |
| POST | `/api/projects/{project_id}/autoedit/scene` |  |
| POST | `/api/projects/{project_id}/autoedit/build` |  |
| POST | `/api/projects/{project_id}/analysis/volume-match` |  |
| POST | `/api/projects/{project_id}/analysis/color-match` |  |
| GET | `/api/projects/{project_id}/analysis/silence` |  |
| POST | `/api/projects/{project_id}/subtitles/srt` |  |
| GET | `/api/projects/{project_id}/subtitles/srt` |  |
| POST | `/api/projects/{project_id}/audio-compare` | Short before/after audio snippets for noise reduction comparison. |

### Export
| Method | Path | Notes |
|---|---|---|
| GET | `/api/export/presets` |  |
| GET | `/api/projects/{project_id}/export/estimate` |  |
| POST | `/api/projects/{project_id}/export` |  |
| GET | `/api/projects/{project_id}/exports` |  |
| POST | `/api/exports/{export_id}/reveal` |  |
| GET | `/api/exports/{export_id}/play` |  |

### Publish
| Method | Path | Notes |
|---|---|---|
| GET | `/api/publish/providers` |  |
| PUT | `/api/publish/providers/{provider}` |  |
| DELETE | `/api/publish/providers/{provider}` |  |
| POST | `/api/oauth/{provider}/start` |  |
| GET | `/api/accounts` |  |
| DELETE | `/api/accounts/{platform}/{external_id}` |  |
| POST | `/api/projects/{project_id}/publish/check` |  |
| POST | `/api/projects/{project_id}/publish` |  |
| GET | `/api/projects/{project_id}/publications` |  |
| POST | `/api/publications/{publication_id}/retry` |  |
| POST | `/api/publications/{publication_id}/cancel` |  |
