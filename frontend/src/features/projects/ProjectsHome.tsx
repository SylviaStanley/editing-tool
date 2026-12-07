import { useCallback, useEffect, useState } from "react";
import { api, urls } from "../../api/client";
import type { ProjectSummary } from "../../api/types";
import { Icon } from "../../components/Icon";
import { Logo } from "../../components/Logo";
import { ConfirmDialog, PromptDialog } from "../../components/Modal";
import { useToast } from "../../components/Toasts";
import { IconButton } from "../../components/Tooltip";
import { SystemCheckDialog, useSystemCheck } from "../system/SystemCheck";

function timeAgo(iso: string): string {
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return new Date(iso).toLocaleDateString();
}

export function ProjectsHome({ onOpen }: { onOpen: (id: string) => void }) {
  const toast = useToast();
  const [projects, setProjects] = useState<ProjectSummary[] | null>(null);
  const [dialog, setDialog] = useState<
    { kind: "new" } | { kind: "rename"; p: ProjectSummary } | { kind: "delete"; p: ProjectSummary } | { kind: "system" } | null
  >(null);
  const [report] = useSystemCheck();

  const load = useCallback(async () => {
    try {
      setProjects(await api.listProjects());
    } catch (e) {
      toast((e as Error).message, "error");
      setProjects([]);
    }
  }, [toast]);

  useEffect(() => {
    load();
  }, [load]);

  const run = async (fn: () => Promise<unknown>, ok?: string) => {
    try {
      await fn();
      if (ok) toast(ok, "success");
      await load();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <div className="mx-auto flex min-h-full max-w-6xl flex-col px-8 py-10">
      <header className="mb-12 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Logo size={36} />
          <div>
            <h1 className="text-xl font-semibold tracking-tight">Clip &amp; Ship</h1>
            <p className="text-sm text-mist-400">Edit once. Ship everywhere.</p>
          </div>
        </div>
        <button className="btn-ghost text-xs" onClick={() => setDialog({ kind: "system" })} data-testid="system-check-button">
          <span className={`h-2 w-2 rounded-full ${report == null ? "bg-mist-400" : report.ok ? "bg-emerald-400" : "bg-amber-400"}`} />
          System check
        </button>
      </header>

      {report && !report.ok && (
        <div className="mb-8 flex items-center gap-3 rounded-xl border border-amber-400/20 bg-amber-400/5 px-4 py-3 text-sm text-amber-200">
          <Icon name="alert" />
          Some required tools are missing, so importing or rendering may not work.
          <button className="ml-auto underline underline-offset-2" onClick={() => setDialog({ kind: "system" })}>See details</button>
        </div>
      )}

      <div className="mb-5 flex items-end justify-between">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight">Your projects</h2>
          <p className="mt-1 text-sm text-mist-400">Original videos are never changed. Projects only store your edits.</p>
        </div>
        <button className="btn-primary" onClick={() => setDialog({ kind: "new" })} data-testid="new-project">
          <Icon name="plus" size={16} /> New project
        </button>
      </div>

      {projects === null ? (
        <p className="text-sm text-mist-400">Loading…</p>
      ) : projects.length === 0 ? (
        <button
          onClick={() => setDialog({ kind: "new" })}
          className="panel flex flex-1 flex-col items-center justify-center gap-3 border-dashed py-24 text-mist-400 transition hover:border-cyan-glow/30 hover:text-mist-100"
        >
          <span className="rounded-2xl bg-cyan-glow/10 p-4 text-cyan-glow"><Icon name="film" size={28} /></span>
          <span className="text-base font-medium text-mist-100">Create your first project</span>
          <span className="text-sm">Import your Gemini clips, arrange them, and ship.</span>
        </button>
      ) : (
        <ul className="grid grid-cols-[repeat(auto-fill,minmax(240px,1fr))] gap-5" data-testid="project-list">
          {projects.map((p) => (
            <li key={p.id} className="panel group overflow-hidden transition hover:border-cyan-glow/25 animate-fade-up">
              <button className="block w-full text-left" onClick={() => onOpen(p.id)} data-testid={`open-${p.name}`}>
                <div className="flex aspect-video items-center justify-center bg-ink-900">
                  {p.cover_media_id ? (
                    <img src={urls.thumb(p.cover_media_id)} alt="" className="h-full w-full object-cover opacity-90 transition group-hover:opacity-100" />
                  ) : (
                    <Icon name="film" size={28} className="text-ink-500" />
                  )}
                </div>
                <div className="px-4 pt-3">
                  <div className="truncate font-medium" title={p.name}>{p.name}</div>
                  <div className="mt-0.5 text-xs text-mist-400">
                    {p.media_count} clip{p.media_count === 1 ? "" : "s"} · edited {timeAgo(p.updated_at)}
                  </div>
                </div>
              </button>
              <div className="flex justify-end gap-1 px-2 pb-2 opacity-60 transition group-hover:opacity-100">
                <IconButton label="Rename" onClick={() => setDialog({ kind: "rename", p })} testId={`rename-${p.name}`}><Icon name="edit" size={16} /></IconButton>
                <IconButton label="Duplicate" onClick={() => run(() => api.duplicateProject(p.id), "Project duplicated")} testId={`duplicate-${p.name}`}><Icon name="copy" size={16} /></IconButton>
                <IconButton label="Delete" onClick={() => setDialog({ kind: "delete", p })} testId={`delete-${p.name}`}><Icon name="trash" size={16} /></IconButton>
              </div>
            </li>
          ))}
        </ul>
      )}

      {dialog?.kind === "new" && (
        <PromptDialog
          title="New project"
          label="Project name"
          initial="Untitled project"
          confirmLabel="Create"
          onCancel={() => setDialog(null)}
          onSubmit={async (name) => {
            setDialog(null);
            try {
              const p = await api.createProject(name);
              onOpen(p.id);
            } catch (e) {
              toast((e as Error).message, "error");
            }
          }}
        />
      )}
      {dialog?.kind === "rename" && (
        <PromptDialog
          title="Rename project"
          label="Project name"
          initial={dialog.p.name}
          confirmLabel="Rename"
          onCancel={() => setDialog(null)}
          onSubmit={(name) => {
            const id = dialog.p.id;
            setDialog(null);
            run(() => api.renameProject(id, name));
          }}
        />
      )}
      {dialog?.kind === "delete" && (
        <ConfirmDialog
          title="Delete project?"
          danger
          confirmLabel="Delete project"
          message={
            <>
              <p>
                <strong className="text-mist-100">{dialog.p.name}</strong> and its edits will be deleted. This can't be undone.
              </p>
              <p className="mt-2">Your original video files stay exactly where they are. Only copies made by drag-and-drop are removed.</p>
            </>
          }
          onCancel={() => setDialog(null)}
          onConfirm={() => {
            const id = dialog.p.id;
            setDialog(null);
            run(() => api.deleteProject(id), "Project deleted");
          }}
        />
      )}
      {dialog?.kind === "system" && <SystemCheckDialog onClose={() => setDialog(null)} />}
    </div>
  );
}
