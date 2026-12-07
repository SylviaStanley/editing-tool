export type TransitionType =
  | "none" | "crossfade" | "fade_black" | "fade_white" | "slide_left" | "slide_right" | "wipe" | "dissolve" | "zoom";
export type AudioMode = "crossfade" | "preserve" | "cut";

export interface Transition { type: TransitionType; duration: number; audioMode: AudioMode }

export interface ClipColor { brightness: number; contrast: number; saturation: number; gamma: number; temperature: number }
export interface ClipAudio { muted: boolean; volume: number; fadeIn: number; fadeOut: number; denoise: null | "light" | "medium" | "strong"; muteRanges?: [number, number][] }
export interface Crop { x: number; y: number; w: number; h: number }

export interface Clip {
  id: string;
  kind: "video" | "freeze" | "card";
  mediaId: string;
  text?: string;
  bgColor?: string;
  style?: TextStyle;
  in: number;
  out: number;
  duration?: number;
  speed: number;
  rotate: 0 | 90 | 180 | 270;
  crop: Crop | null;
  color: ClipColor;
  audio: ClipAudio;
  transitionOut: Transition | null;
}

export interface AudioItem {
  id: string; mediaId: string; role: "music" | "narration" | "replace";
  start: number; in: number; out: number; volume: number; fadeIn: number; fadeOut: number; duck: boolean; muteRanges?: [number, number][]; detachedFrom?: string;
}

export interface TextStyle { font: string; size: number; color: string; bgColor: string; bgOpacity: number; x: number; y: number; bold: boolean }
export interface TextItem { id: string; kind: "text" | "title" | "subtitle"; text: string; start: number; duration: number; style: TextStyle }

export interface TimelineSettings {
  aspect: "source" | "16:9" | "9:16" | "1:1" | "custom";
  width: number | null; height: number | null;
  aspectMethod: "crop" | "fit_blur" | "fit_color" | "resize";
  bgColor: string; cropX: number; cropY: number; fps: number | null;
  normalizeLoudness: boolean; loudnessTarget: number;
}

export interface Timeline {
  schemaVersion: number;
  settings: TimelineSettings;
  tracks: { video: Clip[]; audio: AudioItem[]; text: TextItem[] };
  sceneOverrides: Record<string, number>;
}

export interface ProjectSummary {
  id: string;
  name: string;
  created_at: string;
  updated_at: string;
  media_count: number;
  cover_media_id: string | null;
}

export interface Project extends ProjectSummary {
  current_rev: number;
  saved_rev: number;
  dirty: boolean;
  can_undo: boolean;
  can_redo: boolean;
  timeline: Timeline;
  duration: number;
  zoom_supported: boolean;
}

export type MediaStatus = "processing" | "ready" | "error" | "missing";

export interface Media {
  id: string;
  project_id: string;
  name: string;
  path: string;
  imported_copy: boolean;
  size: number;
  status: MediaStatus;
  error: string | null;
  duration: number;
  width: number;
  height: number;
  fps: number | null;
  has_audio: boolean;
  audio_streams: number;
  audio_codec: string | null;
  video_codec: string;
  rotation: number;
  needs_proxy: boolean;
  has_thumb: boolean;
  preview_ready: boolean;
  scene_no: number | null;
  kind: "video" | "audio";
}

export interface PreviewResult { previewId: string; jobId: string | null; ready: boolean }

export interface ImportResult {
  imported: Media[];
  errors: { file: string; error: string }[];
  skipped?: string[];
}

export interface Job {
  id: string;
  project_id: string | null;
  media_id: string | null;
  type: string;
  status: "queued" | "running" | "done" | "failed" | "cancelled";
  progress: number;
  message: string | null;
  error: string | null;
  started_at?: string | null;
}

export type ExportQuality = "low" | "medium" | "high";
export type ExportResolution = "auto" | "720p" | "1080p" | "1440p" | "2160p" | "source";
export interface ExportEstimate {
  width: number; height: number; duration: number; bytes: number; fastPath: boolean; defaultName: string; defaultFolder: string;
  capped: boolean; requested: string; options: Record<"low" | "medium" | "high", { width: number; height: number; bytes: number }>;
}
export interface ExportStart { exportId: string; jobId: string; path: string; fileName: string; width: number; height: number; fastPath: boolean }
export interface ExportRecord {
  id: string; project_id: string; path: string; fileName: string; folder: string; quality: ExportQuality;
  width: number; height: number; duration: number; size_bytes: number; fast_path: boolean; exists: boolean; created_at: string;
}

export interface FsEntry { name: string; path: string; size?: number }
export interface FsListing { path: string; parent: string | null; dirs: FsEntry[]; files: FsEntry[] }

export interface SystemCheck {
  ok: boolean;
  platform: string;
  version: string;
  library: string;
  checks: { name: string; ok: boolean; detail: string; required: boolean }[];
}

export interface SceneScanItem { mediaId: string; name: string; detected: number | null; override: number | null; scene: number | null; problem: string | null }
export interface SceneScan { ok: boolean; errors: string[]; order: string[]; items: SceneScanItem[] }
export interface SilenceRange { clipId: string; clipIndex: number; start: number; end: number }

export type Platform = "youtube" | "instagram" | "facebook";
export interface ProviderInfo { configured: boolean; clientIdHint: string; redirectUri: string; configId: boolean }
export interface Providers { keychain: boolean; google: ProviderInfo; meta: ProviderInfo }
export interface Account { platform: Platform; id: string; name: string; status: "connected" | "expired"; extra: Record<string, unknown>; connectedAt: string }
export interface PublishTarget { platform: Platform; accountId: string; metadata: Record<string, unknown> }
export interface CheckItem { level: "error" | "warning" | "info"; message: string }
export interface PublishCheck { checks: Partial<Record<Platform, CheckItem[]>>; video: { width: number; height: number; duration: number; bytes: number; vertical: boolean } }
export interface Publication {
  id: string; platform: Platform; accountId: string; accountName: string | null; exportId: string; fileName: string | null;
  status: "queued" | "uploading" | "processing" | "published" | "failed" | "cancelled";
  remoteId: string | null; remoteUrl: string | null; error: string | null; attempts: number; notes: string[];
  title: string | null; jobId: string | null; createdAt: string; updatedAt: string;
}
