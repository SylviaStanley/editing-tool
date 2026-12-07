import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../../api/client";
import type { Account, Providers } from "../../api/types";
import { Modal } from "../../components/Modal";
import { useToast } from "../../components/Toasts";

const PROVIDERS = [
  { id: "google" as const, label: "Google (YouTube)", platforms: ["youtube"], guide: "docs/OAUTH-GOOGLE.md",
    hint: "Create an OAuth client of type “Desktop app” in Google Cloud Console and enable the YouTube Data API v3." },
  { id: "meta" as const, label: "Meta (Facebook and Instagram)", platforms: ["facebook", "instagram"], guide: "docs/OAUTH-META.md",
    hint: "Create a Meta app with Facebook Login for Business. Instagram must be a Professional account linked to your Facebook Page." },
];

export function useAccounts() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const refresh = useCallback(() => api.accounts().then(setAccounts).catch(() => {}), []);
  useEffect(() => { refresh(); }, [refresh]);
  return { accounts, refresh };
}

export function AccountsDialog({ onClose, onChanged }: { onClose: () => void; onChanged: () => void }) {
  const toast = useToast();
  const [providers, setProviders] = useState<Providers | null>(null);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [editing, setEditing] = useState<"google" | "meta" | null>(null);
  const [form, setForm] = useState({ clientId: "", clientSecret: "", configId: "" });
  const [waiting, setWaiting] = useState<string | null>(null);
  const poll = useRef<number | null>(null);

  const load = useCallback(async () => {
    try {
      setProviders(await api.providers());
    } catch (e) {
      toast((e as Error).message, "error");
    }
    setAccounts(await api.accounts().catch(() => []));
  }, [toast]);
  useEffect(() => { load(); return () => { if (poll.current) window.clearInterval(poll.current); }; }, [load]);

  const connect = async (p: "google" | "meta") => {
    try {
      const { authUrl } = await api.oauthStart(p);
      window.open(authUrl, "_blank", "noopener");
      setWaiting(p);
      const before = accounts.length;
      let n = 0;
      if (poll.current) window.clearInterval(poll.current);
      poll.current = window.setInterval(async () => {
        n += 1;
        const list = await api.accounts().catch(() => null);
        if (list && (list.length !== before || list.some((a) => a.status === "connected" && !accounts.find((b) => b.id === a.id && b.status === "connected")))) {
          setAccounts(list);
          onChanged();
          setWaiting(null);
          window.clearInterval(poll.current!);
          toast("Account connected", "success");
        } else if (n > 90) {
          setWaiting(null);
          window.clearInterval(poll.current!);
        }
      }, 2000);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const save = async () => {
    if (!editing) return;
    try {
      setProviders(await api.setProvider(editing, { ...form, configId: form.configId || undefined }));
      setEditing(null);
      setForm({ clientId: "", clientSecret: "", configId: "" });
      toast("Saved to your system keychain", "success");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <Modal title="Accounts" onClose={onClose} wide>
      {providers && !providers.keychain && (
        <p className="mb-3 rounded-lg bg-red-500/10 px-3 py-2 text-xs text-red-300">No secure keychain is available on this computer, so accounts can't be connected. See Troubleshooting.</p>
      )}
      <p className="mb-4 text-xs leading-relaxed text-mist-400">
        Clip & Ship connects with <b>your own</b> developer app, so your videos go straight from this computer to the platform. Sign-in tokens are stored in your system keychain and never shown in the browser.
      </p>
      <div className="space-y-4">
        {PROVIDERS.map((p) => {
          const info = providers?.[p.id];
          const list = accounts.filter((a) => p.platforms.includes(a.platform));
          return (
            <section key={p.id} className="rounded-xl border border-white/5 p-4" data-testid={`provider-${p.id}`}>
              <div className="flex items-center gap-2">
                <h3 className="flex-1 text-sm font-semibold">{p.label}</h3>
                {info?.configured ? (
                  <>
                    <span className="text-[11px] text-mist-400">App {info.clientIdHint}</span>
                    <button className="btn-ghost px-2 py-1 text-xs" onClick={() => { setEditing(p.id); }}>Change</button>
                    <button className="btn-primary px-3 py-1.5 text-xs" onClick={() => connect(p.id)} disabled={waiting === p.id} data-testid={`connect-${p.id}`}>
                      {waiting === p.id ? "Waiting for sign-in…" : list.length ? "Connect another" : "Connect"}
                    </button>
                  </>
                ) : (
                  <button className="btn-outline px-3 py-1.5 text-xs" onClick={() => setEditing(p.id)} data-testid={`setup-${p.id}`}>Set up</button>
                )}
              </div>
              {waiting === p.id && <p className="mt-2 text-[11px] text-cyan-glow">Finish signing in in the new browser tab. This updates automatically.</p>}
              {editing === p.id && (
                <div className="mt-3 space-y-2 rounded-lg bg-ink-900 p-3">
                  <p className="text-[11px] leading-relaxed text-mist-400">{p.hint} Step-by-step guide: <code>{p.guide}</code> in the Clip & Ship folder.</p>
                  <div className="text-[11px] text-mist-300">Redirect URI to add in your app: <code className="select-all rounded bg-ink-950 px-1.5 py-0.5 text-cyan-glow" data-testid="redirect-uri">{info?.redirectUri}</code></div>
                  <input className="input text-xs" placeholder={p.id === "google" ? "Client ID" : "App ID"} value={form.clientId} onChange={(e) => setForm({ ...form, clientId: e.target.value })} data-testid="client-id" />
                  <input className="input text-xs" type="password" placeholder={p.id === "google" ? "Client secret" : "App secret"} value={form.clientSecret} onChange={(e) => setForm({ ...form, clientSecret: e.target.value })} data-testid="client-secret" autoComplete="off" />
                  {p.id === "meta" && <input className="input text-xs" placeholder="Facebook Login for Business configuration ID (recommended)" value={form.configId} onChange={(e) => setForm({ ...form, configId: e.target.value })} />}
                  <div className="flex justify-end gap-2">
                    {info?.configured && <button className="btn-ghost px-2 py-1 text-xs text-red-300" onClick={async () => { setProviders(await api.removeProvider(p.id)); setEditing(null); }}>Remove app</button>}
                    <button className="btn-ghost px-3 py-1 text-xs" onClick={() => setEditing(null)}>Cancel</button>
                    <button className="btn-primary px-3 py-1 text-xs" disabled={!form.clientId || !form.clientSecret} onClick={save} data-testid="save-provider">Save</button>
                  </div>
                </div>
              )}
              {list.length > 0 && (
                <ul className="mt-3 space-y-1.5">
                  {list.map((a) => (
                    <li key={`${a.platform}-${a.id}`} className="flex items-center gap-2 text-sm" data-testid={`account-${a.platform}`}>
                      <PlatformBadge platform={a.platform} />
                      <span className="flex-1 truncate">{a.name}</span>
                      {a.status === "expired" ? <span className="text-[11px] text-amber-300">Sign-in expired, reconnect</span> : <span className="text-[11px] text-emerald-300">Connected</span>}
                      <button className="btn-ghost px-2 py-1 text-xs" onClick={async () => { await api.disconnect(a.platform, a.id); load(); onChanged(); }}>Disconnect</button>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          );
        })}
      </div>
    </Modal>
  );
}

const COLORS: Record<string, string> = { youtube: "bg-red-500/15 text-red-300", instagram: "bg-fuchsia-500/15 text-fuchsia-300", facebook: "bg-blue-500/15 text-blue-300" };
const NAMES: Record<string, string> = { youtube: "YouTube", instagram: "Instagram", facebook: "Facebook" };
export function PlatformBadge({ platform }: { platform: string }) {
  return <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${COLORS[platform]}`}>{NAMES[platform]}</span>;
}
export const platformName = (p: string) => NAMES[p] ?? p;
