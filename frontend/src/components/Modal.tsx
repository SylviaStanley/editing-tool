import { useEffect, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Icon } from "./Icon";

export function Modal({ title, onClose, children, footer, wide }: {
  title: string; onClose: () => void; children: ReactNode; footer?: ReactNode; wide?: boolean;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  // Rendered into <body> so a parent panel's transform/backdrop-filter can't trap or clip the dialog.
  return createPortal(
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-ink-950/70 p-6 backdrop-blur-sm" onMouseDown={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={`panel flex max-h-[85vh] w-full flex-col shadow-2xl animate-fade-up ${wide ? "min-w-[min(640px,100%)] max-w-3xl" : "max-w-md"}`}
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-white/5 px-5 py-4">
          <h2 className="text-base font-semibold">{title}</h2>
          <button className="btn-ghost h-8 w-8 p-0" aria-label="Close" onClick={onClose}>
            <Icon name="x" size={16} />
          </button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-white/5 px-5 py-3">{footer}</div>}
      </div>
    </div>,
    document.body,
  );
}

export function ConfirmDialog({ title, message, confirmLabel, danger, onConfirm, onCancel }: {
  title: string; message: ReactNode; confirmLabel: string; danger?: boolean; onConfirm: () => void; onCancel: () => void;
}) {
  return (
    <Modal
      title={title}
      onClose={onCancel}
      footer={
        <>
          <button className="btn-ghost" onClick={onCancel}>Cancel</button>
          <button className={danger ? "btn-danger" : "btn-primary"} onClick={onConfirm} data-testid="confirm-button">
            {confirmLabel}
          </button>
        </>
      }
    >
      <div className="text-sm leading-relaxed text-mist-300">{message}</div>
    </Modal>
  );
}

export function PromptDialog({ title, label, initial, confirmLabel, onSubmit, onCancel }: {
  title: string; label: string; initial: string; confirmLabel: string; onSubmit: (v: string) => void; onCancel: () => void;
}) {
  return (
    <Modal title={title} onClose={onCancel}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const v = String(new FormData(e.currentTarget).get("value") ?? "").trim();
          if (v) onSubmit(v);
        }}
        className="space-y-4"
      >
        <label className="block space-y-1.5">
          <span className="label">{label}</span>
          <input name="value" className="input" defaultValue={initial} autoFocus maxLength={120} data-testid="prompt-input" />
        </label>
        <div className="flex justify-end gap-2">
          <button type="button" className="btn-ghost" onClick={onCancel}>Cancel</button>
          <button type="submit" className="btn-primary" data-testid="prompt-submit">{confirmLabel}</button>
        </div>
      </form>
    </Modal>
  );
}
