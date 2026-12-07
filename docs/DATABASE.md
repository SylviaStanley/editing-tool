# Database schema

SQLite file: `~/Clip&Ship Library/clipship.db`. Migrations live in `backend/clipship/store/migrations/` and run automatically at startup (tracked in `schema_migrations`).

| Table | Purpose | Key columns |
|---|---|---|
| `projects` | One row per project | `id`, `name`, `current_rev` (what you see), `saved_rev` (last **Save** checkpoint), timestamps |
| `revisions` | Autosaved timeline history (undo/redo) | `project_id`, `rev`, `timeline_json`, `op_label`. Max 200 kept; the saved checkpoint is never pruned |
| `media` | Imported clips | `path` (original location), `imported_copy` (1 = drag-drop copy), `size`, `mtime`, `status` (processing/ready/error/missing), probe fields (`duration`, `width`, `height`, `fps`, `has_audio`, `video_codec`), `thumb_path`, `proxy_path`, `needs_proxy`, `scene_no`, `kind` (video/audio) |
| `jobs` | Background work | `type`, `status` (queued/running/done/failed/cancelled), `progress` 0–1, `message`, `error` |
| `exports` | Finished exports | `project_id`, `path`, `quality`, `width`, `height`, `duration`, `size_bytes`, `fast_path`, `job_id` |
| `accounts` | Connected accounts (names only) | `platform`, `external_id`, `display_name`, `status` (connected/expired), `extra_json`. **Tokens are stored in the OS keychain, never here.** |
| `publications` | One row per platform per export | `export_id`, `platform`, `account_id`, `status`, `remote_id`, `remote_url`, `error`, `attempts`, `metadata_json`, `upload_session` (resume info, no tokens), `notes`. Used to retry without duplicates |

## Undo / redo model
Every edit stores a full timeline snapshot as a new revision. Undo and redo move `current_rev` back and forward. A new edit after an undo deletes the redo branch. **Restore last saved** copies the `saved_rev` snapshot into a new revision, so it can be undone too.
