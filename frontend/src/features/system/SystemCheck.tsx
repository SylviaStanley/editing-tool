import { useEffect, useState } from "react";
import { api } from "../../api/client";
import type { SystemCheck as Report } from "../../api/types";
import { Icon } from "../../components/Icon";
import { Modal } from "../../components/Modal";

export function useSystemCheck() {
  const [report, setReport] = useState<Report | null>(null);
  useEffect(() => {
    api.system().then(setReport).catch(() => setReport(null));
  }, []);
  return [report, setReport] as const;
}

export function SystemCheckDialog({ onClose }: { onClose: () => void }) {
  const [report, setReport] = useSystemCheck();
  const [busy, setBusy] = useState(false);
  const recheck = async () => {
    setBusy(true);
    try {
      setReport(await api.system(true));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal
      title="System check"
      onClose={onClose}
      wide
      footer={<button className="btn-outline" onClick={recheck} disabled={busy}>{busy ? "Checking…" : "Check again"}</button>}
    >
      {!report ? (
        <p className="text-sm text-mist-400">Checking…</p>
      ) : (
        <div className="space-y-4">
          <div className={`flex items-center gap-3 rounded-xl px-4 py-3 text-sm ${report.ok ? "bg-emerald-500/10 text-emerald-300" : "bg-amber-500/10 text-amber-200"}`}>
            <Icon name={report.ok ? "check" : "alert"} />
            {report.ok
              ? "Everything Clip & Ship needs is installed."
              : "Some required tools are missing. See docs/TROUBLESHOOTING.md for how to install them."}
          </div>
          <div className="grid grid-cols-2 gap-x-6 gap-y-1 text-xs text-mist-400">
            <span>Version {report.version}</span>
            <span>{report.platform}</span>
            <span className="col-span-2 truncate" title={report.library}>Library: {report.library}</span>
          </div>
          <ul className="divide-y divide-white/5 rounded-xl border border-white/5" data-testid="system-checks">
            {report.checks.map((c) => (
              <li key={c.name} className="flex items-center gap-3 px-4 py-2 text-sm">
                <span className={c.ok ? "text-emerald-400" : c.required ? "text-red-400" : "text-mist-400"}>
                  <Icon name={c.ok ? "check" : c.required ? "x" : "info"} size={16} />
                </span>
                <span className="w-48 shrink-0 font-medium">{c.name}</span>
                <span className="text-mist-400">{c.detail}{!c.required && " (optional)"}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Modal>
  );
}
