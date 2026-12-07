import type { Account, ExportEstimate, Providers, PublishCheck, PublishTarget, Publication, ExportQuality, ExportRecord, ExportResolution, ExportStart, FsEntry, FsListing, ImportResult, Job, Media, PreviewResult, Project, ProjectSummary, SceneScan, SilenceRange, SystemCheck, Timeline } from "./types";

const TOKEN = document.querySelector<HTMLMetaElement>('meta[name="clipship-token"]')?.content ?? "";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  const res = await fetch(url, {
    method,
    headers: { "x-clipship-token": TOKEN, ...(body !== undefined ? { "content-type": "application/json" } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data.detail === "string") msg = data.detail;
      else if (Array.isArray(data.detail)) msg = data.detail.map((d: { msg: string }) => d.msg).join(", ");
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, msg);
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

/** URLs used directly by <img>/<video>/EventSource, which can't send headers. */
export const urls = {
  exportFile: (id: string) => `/api/exports/${id}/play?token=${encodeURIComponent(TOKEN)}`,
  thumb: (id: string) => `/api/media/${id}/thumb?token=${encodeURIComponent(TOKEN)}`,
  play: (id: string) => `/api/media/${id}/play?token=${encodeURIComponent(TOKEN)}`,
  audioPreview: (id: string) => `/api/audio-previews/${id}/play?token=${encodeURIComponent(TOKEN)}`,
  srt: (projectId: string) => `/api/projects/${projectId}/subtitles/srt?token=${encodeURIComponent(TOKEN)}`,
  preview: (id: string) => `/api/previews/${id}/play?token=${encodeURIComponent(TOKEN)}`,
  events: (projectId?: string) =>
    `/api/jobs/events?token=${encodeURIComponent(TOKEN)}${projectId ? `&project_id=${projectId}` : ""}`,
};

export const api = {
  system: (refresh = false) => request<SystemCheck>("GET", `/api/system/check${refresh ? "?refresh=true" : ""}`),

  listProjects: () => request<ProjectSummary[]>("GET", "/api/projects"),
  createProject: (name: string) => request<Project>("POST", "/api/projects", { name }),
  getProject: (id: string) => request<Project>("GET", `/api/projects/${id}`),
  renameProject: (id: string, name: string) => request<Project>("PATCH", `/api/projects/${id}`, { name }),
  saveTimeline: (id: string, timeline: Timeline, label: string) =>
    request<Project>("PUT", `/api/projects/${id}/timeline`, { timeline, label }),
  saveProject: (id: string) => request<Project>("POST", `/api/projects/${id}/save`),
  restoreProject: (id: string) => request<Project>("POST", `/api/projects/${id}/restore`),
  undo: (id: string) => request<Project>("POST", `/api/projects/${id}/undo`),
  redo: (id: string) => request<Project>("POST", `/api/projects/${id}/redo`),
  duplicateProject: (id: string) => request<Project>("POST", `/api/projects/${id}/duplicate`),
  deleteProject: (id: string) => request<void>("DELETE", `/api/projects/${id}`),

  op: (id: string, op: string, args: Record<string, unknown> = {}) =>
    request<Project>("POST", `/api/projects/${id}/ops`, { op, args }),
  job: (jobId: string) => request<Job>("GET", `/api/jobs/${jobId}`),
  exportEstimate: (id: string, quality: ExportQuality, resolution: ExportResolution) =>
    request<ExportEstimate>("GET", `/api/projects/${id}/export/estimate?quality=${quality}&resolution=${resolution}`),
  startExport: (id: string, body: { quality: ExportQuality; resolution: ExportResolution; folder?: string; filename?: string }) =>
    request<ExportStart>("POST", `/api/projects/${id}/export`, body),
  listExports: (id: string) => request<ExportRecord[]>("GET", `/api/projects/${id}/exports`),
  revealExport: (exportId: string) => request<{ ok: boolean }>("POST", `/api/exports/${exportId}/reveal`),

  providers: () => request<Providers>("GET", "/api/publish/providers"),
  setProvider: (p: "google" | "meta", body: { clientId: string; clientSecret: string; configId?: string }) =>
    request<Providers>("PUT", `/api/publish/providers/${p}`, body),
  removeProvider: (p: "google" | "meta") => request<Providers>("DELETE", `/api/publish/providers/${p}`),
  oauthStart: (p: "google" | "meta") => request<{ authUrl: string }>("POST", `/api/oauth/${p}/start`),
  accounts: () => request<Account[]>("GET", "/api/accounts"),
  disconnect: (platform: string, id: string) => request<void>("DELETE", `/api/accounts/${platform}/${encodeURIComponent(id)}`),
  publishCheck: (id: string, exportId: string, targets: PublishTarget[]) =>
    request<PublishCheck>("POST", `/api/projects/${id}/publish/check`, { exportId, targets }),
  publish: (id: string, body: { exportId: string; targets: PublishTarget[]; aiGenerated: boolean; approved: true }) =>
    request<{ results: unknown[]; publications: Publication[] }>("POST", `/api/projects/${id}/publish`, body),
  publications: (id: string) => request<Publication[]>("GET", `/api/projects/${id}/publications`),
  retryPublication: (pubId: string) => request<Publication>("POST", `/api/publications/${pubId}/retry`),
  cancelPublication: (pubId: string) => request<{ ok: boolean }>("POST", `/api/publications/${pubId}/cancel`),

  removeAllMedia: (id: string) => request<{ removed: number }>("DELETE", `/api/projects/${id}/media`),

  renderPreview: (id: string, kind: "project" | "transition" = "project", clipId?: string) =>
    request<PreviewResult>("POST", `/api/projects/${id}/preview`, { kind, clipId }),

  sceneScan: (id: string) => request<SceneScan>("GET", `/api/projects/${id}/autoedit/scan`),
  setScene: (id: string, mediaId: string, scene: number | null) =>
    request<SceneScan>("POST", `/api/projects/${id}/autoedit/scene`, { mediaId, scene }),
  autoBuild: (id: string, transition: unknown, enhancements: Record<string, unknown>) =>
    request<Project>("POST", `/api/projects/${id}/autoedit/build`, { transition, enhancements }),
  volumeMatch: (id: string) => request<Project>("POST", `/api/projects/${id}/analysis/volume-match`),
  colorMatch: (id: string, referenceClip?: string) => request<Project>("POST", `/api/projects/${id}/analysis/color-match`, { referenceClip }),
  silence: (id: string) => request<SilenceRange[]>("GET", `/api/projects/${id}/analysis/silence`),
  importSrt: (id: string, content: string) => request<Project>("POST", `/api/projects/${id}/subtitles/srt`, { content }),
  audioCompare: (id: string, clipId: string, denoise: string | null) =>
    request<{ audioId: string; seconds: number }>("POST", `/api/projects/${id}/audio-compare`, { clipId, denoise }),

  listMedia: (projectId: string) => request<Media[]>("GET", `/api/projects/${projectId}/media`),
  importPaths: (projectId: string, paths: string[]) =>
    request<ImportResult>("POST", `/api/projects/${projectId}/media/import`, { paths }),
  importFolder: (projectId: string, folder: string) =>
    request<ImportResult>("POST", `/api/projects/${projectId}/media/import-folder`, { folder }),
  removeMedia: (id: string) => request<void>("DELETE", `/api/media/${id}`),

  fsRoots: () => request<{ roots: FsEntry[]; extensions: string[] }>("GET", "/api/fs/roots"),
  fsList: (path: string, kind: "video" | "audio" = "video") =>
    request<FsListing>("GET", `/api/fs/list?path=${encodeURIComponent(path)}&kind=${kind}`),

  jobs: (projectId: string) => request<Job[]>("GET", `/api/jobs?project_id=${projectId}&active=true`),
  cancelJob: (id: string) => request<{ ok: boolean }>("POST", `/api/jobs/${id}/cancel`),

  /** Drag-and-drop upload with progress (XHR gives upload progress events; fetch doesn't). */
  upload(projectId: string, file: File, onProgress: (f: number) => void): Promise<Media> {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `/api/projects/${projectId}/media/upload`);
      xhr.setRequestHeader("x-clipship-token", TOKEN);
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
      xhr.onload = () => {
        let data: { detail?: string } & Partial<Media> = {};
        try {
          data = JSON.parse(xhr.responseText);
        } catch {
          /* ignore */
        }
        if (xhr.status >= 200 && xhr.status < 300) resolve(data as Media);
        else reject(new ApiError(xhr.status, data.detail ?? `Upload failed (${xhr.status})`));
      };
      xhr.onerror = () => reject(new ApiError(0, "Upload failed: the app's backend isn't reachable."));
      const form = new FormData();
      form.append("file", file, file.name);
      xhr.send(form);
    });
  },
};
