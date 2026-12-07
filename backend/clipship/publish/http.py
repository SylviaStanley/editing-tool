"""HTTP helpers shared by the platform clients."""
from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Callable, Iterator

import httpx

GRAPH_VERSION = "v25.0"
GRAPH = f"https://graph.facebook.com/{GRAPH_VERSION}"
RUPLOAD = "https://rupload.facebook.com"
TIMEOUT = httpx.Timeout(30.0, read=300.0, write=300.0)
CHUNK = 8 * 1024 * 1024

_TOKENISH = re.compile(r"(fb_exchange_token|access_token|refresh_token|client_secret|code|token|Authorization)([=:\"'\s]+)([^&\s\"']+)", re.I)


class PublishError(RuntimeError):
    """A user-facing publishing problem. Messages never contain tokens."""

    def __init__(self, message: str, *, retryable: bool = True, reconnect: bool = False):
        super().__init__(scrub(message))
        self.retryable = retryable
        self.reconnect = reconnect


class Cancelled(Exception):
    pass


_BEARER = re.compile(r"\b(Bearer|OAuth)\s+[A-Za-z0-9._\-/+=]+")


def scrub(text: str) -> str:
    text = _BEARER.sub(lambda m: f"{m.group(1)} ***", text or "")
    return _TOKENISH.sub(lambda m: f"{m.group(1)}{m.group(2)}***", text)


def client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT, transport=transport, follow_redirects=False)


def file_chunks(path: Path, start: int, end: int, on_bytes: Callable[[int], None],
                cancel: threading.Event | None) -> Iterator[bytes]:
    with path.open("rb") as f:
        f.seek(start)
        pos = start
        while pos < end:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            data = f.read(min(1024 * 1024, end - pos))
            if not data:
                break
            pos += len(data)
            on_bytes(pos)
            yield data


def graph_error(r: httpx.Response, what: str) -> PublishError:
    try:
        err = r.json().get("error", {})
    except ValueError:
        err = {}
    msg = err.get("error_user_msg") or err.get("message") or f"HTTP {r.status_code}"
    code = err.get("code")
    reconnect = code in (190, 102) or r.status_code == 401
    retryable = r.status_code >= 500 or code in (1, 2, 4, 17, 32, 341, 368) or r.status_code == 429
    if reconnect:
        msg = "The connection to this account expired or was removed. Reconnect it and try again."
    return PublishError(f"{what}: {msg}", retryable=retryable or reconnect, reconnect=reconnect)
