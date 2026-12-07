"""OAuth 2.0 for a local app, using the person's own Google / Meta developer app.

* The browser is sent to the provider; the provider redirects back to this local server
  (loopback redirect). A random, single-use `state` (10 minute lifetime) guards the callback.
* Google uses PKCE as well. Tokens are kept in the OS keychain; SQLite only stores
  "which accounts are connected" so the UI can say "Connected as …".
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets as pysecrets
import threading
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx

from clipship.config import Settings
from clipship.publish import secrets
from clipship.publish.http import GRAPH, GRAPH_VERSION, PublishError, client, graph_error
from clipship.store.db import Database, now_iso

GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE = "https://oauth2.googleapis.com/revoke"
GOOGLE_SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"]
META_AUTH = f"https://www.facebook.com/{GRAPH_VERSION}/dialog/oauth"
META_SCOPES = ["pages_show_list", "pages_read_engagement", "pages_manage_posts", "business_management",
               "instagram_basic", "instagram_content_publish"]
PROVIDERS = ("google", "meta")
PLATFORM_PROVIDER = {"youtube": "google", "facebook": "meta", "instagram": "meta"}
STATE_TTL = 600


@dataclass
class _Pending:
    provider: str
    verifier: str
    created: float


class OAuthManager:
    def __init__(self, settings: Settings, db: Database, transport: httpx.BaseTransport | None = None):
        self.s, self.db, self.transport = settings, db, transport
        self._pending: dict[str, _Pending] = {}
        self._lock = threading.Lock()

    # ---- client app credentials (the person's own developer app) -------------------------
    def redirect_uri(self, provider: str) -> str:
        host = "127.0.0.1" if provider == "google" else "localhost"
        return f"http://{host}:{self.s.port}/api/oauth/{provider}/callback"

    def client_config(self, provider: str) -> dict | None:
        return secrets.get(f"oauth-client:{provider}")

    def providers(self) -> dict[str, Any]:
        out: dict[str, Any] = {"keychain": secrets.available()}
        for p in PROVIDERS:
            cfg = self.client_config(p) if out["keychain"] else None
            cid = (cfg or {}).get("client_id", "")
            out[p] = {"configured": bool(cfg), "clientIdHint": (cid[:6] + "…" + cid[-4:]) if len(cid) > 12 else cid,
                      "redirectUri": self.redirect_uri(p), "configId": bool((cfg or {}).get("config_id"))}
        return out

    def set_client(self, provider: str, client_id: str, client_secret: str, config_id: str | None = None) -> None:
        if provider not in PROVIDERS:
            raise PublishError("Unknown provider.", retryable=False)
        client_id, client_secret = client_id.strip(), client_secret.strip()
        if not client_id or not client_secret:
            raise PublishError("Enter both the client ID and the client secret.", retryable=False)
        secrets.put(f"oauth-client:{provider}", {"client_id": client_id, "client_secret": client_secret,
                                                 "config_id": (config_id or "").strip() or None})

    def remove_client(self, provider: str) -> None:
        secrets.delete(f"oauth-client:{provider}")

    # ---- authorisation flow ---------------------------------------------------------------
    def begin(self, provider: str) -> str:
        cfg = self.client_config(provider)
        if not cfg:
            raise PublishError("Add your app's client ID and secret first (see the setup guide).", retryable=False)
        state = pysecrets.token_urlsafe(24)
        verifier = pysecrets.token_urlsafe(48)
        with self._lock:
            now = time.time()
            self._pending = {k: v for k, v in self._pending.items() if now - v.created < STATE_TTL}
            self._pending[state] = _Pending(provider, verifier, now)
        if provider == "google":
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
            q = {"client_id": cfg["client_id"], "redirect_uri": self.redirect_uri("google"), "response_type": "code",
                 "scope": " ".join(GOOGLE_SCOPES), "access_type": "offline", "prompt": "consent",
                 "include_granted_scopes": "true", "state": state,
                 "code_challenge": challenge, "code_challenge_method": "S256"}
            return f"{GOOGLE_AUTH}?{urlencode(q)}"
        q = {"client_id": cfg["client_id"], "redirect_uri": self.redirect_uri("meta"), "response_type": "code", "state": state}
        if cfg.get("config_id"):  # Facebook Login for Business configuration
            q["config_id"] = cfg["config_id"]
        else:
            q["scope"] = ",".join(META_SCOPES)
        return f"{META_AUTH}?{urlencode(q)}"

    def complete(self, provider: str, code: str | None, state: str | None, error: str | None = None) -> list[dict]:
        with self._lock:
            pending = self._pending.pop(state or "", None)
        if not pending or pending.provider != provider or time.time() - pending.created > STATE_TTL:
            raise PublishError("This sign-in link is invalid or expired. Start connecting again from Clip & Ship.", retryable=False)
        if error:
            raise PublishError("Sign-in was cancelled or permission was not granted.", retryable=False)
        if not code:
            raise PublishError("The provider didn't return an authorisation code.", retryable=False)
        cfg = self.client_config(provider) or {}
        with client(self.transport) as http:
            return self._google(http, cfg, code, pending.verifier) if provider == "google" else self._meta(http, cfg, code)

    def _google(self, http: httpx.Client, cfg: dict, code: str, verifier: str) -> list[dict]:
        r = http.post(GOOGLE_TOKEN, data={"code": code, "client_id": cfg["client_id"], "client_secret": cfg["client_secret"],
                                          "redirect_uri": self.redirect_uri("google"), "grant_type": "authorization_code",
                                          "code_verifier": verifier})
        if r.status_code != 200:
            raise PublishError("Google didn't accept the sign-in. Check the client ID, secret and redirect URI.", retryable=False)
        tok = r.json()
        if not tok.get("refresh_token"):
            raise PublishError("Google didn't return a long-lived token. Remove Clip & Ship's access in your Google account and connect again.", retryable=False)
        ch = http.get("https://www.googleapis.com/youtube/v3/channels", params={"part": "snippet", "mine": "true"},
                      headers={"Authorization": f"Bearer {tok['access_token']}"})
        if ch.status_code != 200:
            raise PublishError("Couldn't read your YouTube channel.", retryable=False)
        items = ch.json().get("items", [])
        if not items:
            raise PublishError("This Google account doesn't have a YouTube channel yet. Create one in YouTube first.", retryable=False)
        out = []
        for it in items:
            cid, title = it["id"], it["snippet"]["title"]
            secrets.put(f"token:youtube:{cid}", {"refresh_token": tok["refresh_token"], "access_token": tok["access_token"],
                                                 "expires_at": time.time() + int(tok.get("expires_in", 3600)) - 60})
            out.append(self._save_account("youtube", cid, title, {"handle": it["snippet"].get("customUrl")}))
        return out

    def _meta(self, http: httpx.Client, cfg: dict, code: str) -> list[dict]:
        r = http.get(f"{GRAPH}/oauth/access_token", params={"client_id": cfg["client_id"], "client_secret": cfg["client_secret"],
                                                            "redirect_uri": self.redirect_uri("meta"), "code": code})
        if r.status_code != 200:
            raise graph_error(r, "Meta didn't accept the sign-in")
        short = r.json()["access_token"]
        r = http.get(f"{GRAPH}/oauth/access_token", params={"grant_type": "fb_exchange_token", "client_id": cfg["client_id"],
                                                            "client_secret": cfg["client_secret"], "fb_exchange_token": short})
        user_token = r.json().get("access_token", short) if r.status_code == 200 else short
        r = http.get(f"{GRAPH}/me/accounts", params={"fields": "id,name,access_token,tasks,instagram_business_account{id,username}",
                                                     "limit": 100, "access_token": user_token})
        if r.status_code != 200:
            raise graph_error(r, "Couldn't list your Facebook Pages")
        pages = r.json().get("data", [])
        if not pages:
            raise PublishError("No Facebook Pages were shared with Clip & Ship. Facebook Reels and Instagram publishing need a Page.", retryable=False)
        secrets.put("token:meta:user", {"access_token": user_token})
        out = []
        for p in pages:
            secrets.put(f"token:facebook:{p['id']}", {"access_token": p["access_token"]})
            out.append(self._save_account("facebook", p["id"], p["name"], {"canPost": "CREATE_CONTENT" in (p.get("tasks") or ["CREATE_CONTENT"])}))
            ig = p.get("instagram_business_account")
            if ig:
                secrets.put(f"token:instagram:{ig['id']}", {"access_token": p["access_token"]})
                out.append(self._save_account("instagram", ig["id"], f"@{ig.get('username') or ig['id']}",
                                              {"pageId": p["id"], "pageName": p["name"]}))
        return out

    def _save_account(self, platform: str, external_id: str, name: str, extra: dict) -> dict:
        self.db.execute(
            "INSERT INTO accounts (platform, external_id, display_name, created_at, status, extra_json) VALUES (?,?,?,?, 'connected', ?) "
            "ON CONFLICT(platform, external_id) DO UPDATE SET display_name=excluded.display_name, status='connected', extra_json=excluded.extra_json",
            (platform, external_id, name, now_iso(), json.dumps(extra)))
        return {"platform": platform, "id": external_id, "name": name}

    # ---- accounts ----------------------------------------------------------------------
    def accounts(self) -> list[dict]:
        rows = self.db.query("SELECT platform, external_id, display_name, status, extra_json, created_at FROM accounts ORDER BY platform, display_name")
        return [{"platform": r["platform"], "id": r["external_id"], "name": r["display_name"], "status": r["status"],
                 "extra": json.loads(r["extra_json"] or "{}"), "connectedAt": r["created_at"]} for r in rows]

    def account(self, platform: str, external_id: str) -> dict:
        for a in self.accounts():
            if a["platform"] == platform and a["id"] == external_id:
                return a
        raise PublishError("That account isn't connected any more.", retryable=False)

    def disconnect(self, platform: str, external_id: str) -> None:
        tok = secrets.get(f"token:{platform}:{external_id}") if secrets.available() else None
        if platform == "youtube" and tok and tok.get("refresh_token"):
            try:
                with client(self.transport) as http:
                    http.post(GOOGLE_REVOKE, data={"token": tok["refresh_token"]})
            except httpx.HTTPError:
                pass  # best effort; the local copy is removed regardless
        secrets.delete(f"token:{platform}:{external_id}")
        self.db.execute("DELETE FROM accounts WHERE platform=? AND external_id=?", (platform, external_id))
        if not self.db.one("SELECT 1 FROM accounts WHERE platform IN ('facebook','instagram')"):
            secrets.delete("token:meta:user")

    def mark_expired(self, platform: str, external_id: str) -> None:
        self.db.execute("UPDATE accounts SET status='expired' WHERE platform=? AND external_id=?", (platform, external_id))

    # ---- tokens for publishing -----------------------------------------------------------
    def access_token(self, platform: str, external_id: str, http: httpx.Client) -> str:
        tok = secrets.get(f"token:{platform}:{external_id}")
        if not tok:
            self.mark_expired(platform, external_id)
            raise PublishError("This account needs to be connected again.", reconnect=True)
        if platform != "youtube":
            return tok["access_token"]
        if tok.get("access_token") and tok.get("expires_at", 0) > time.time():
            return tok["access_token"]
        cfg = self.client_config("google") or {}
        r = http.post(GOOGLE_TOKEN, data={"client_id": cfg.get("client_id"), "client_secret": cfg.get("client_secret"),
                                          "refresh_token": tok["refresh_token"], "grant_type": "refresh_token"})
        if r.status_code != 200:
            self.mark_expired(platform, external_id)
            raise PublishError("Google sign-in expired (apps in Testing mode expire after about 7 days). Reconnect YouTube and retry.",
                               reconnect=True)
        data = r.json()
        tok.update(access_token=data["access_token"], expires_at=time.time() + int(data.get("expires_in", 3600)) - 60)
        secrets.put(f"token:youtube:{external_id}", tok)
        return tok["access_token"]
