"""OAuth secrets live only in the OS credential store (macOS Keychain, Windows Credential
Manager, Linux Secret Service) via `keyring`. Nothing secret is written to SQLite or logs."""
from __future__ import annotations

import json
from typing import Any

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

SERVICE = "Clip&Ship"


class SecretStoreError(RuntimeError):
    pass


def _check() -> None:
    kr = keyring.get_keyring()
    if getattr(kr, "priority", 1) <= 0 and type(kr).__module__.startswith("keyring.backends.fail"):
        raise SecretStoreError(
            "No secure credential store is available. On Linux, install and unlock GNOME Keyring or KWallet "
            "(see docs/TROUBLESHOOTING.md).")


def put(key: str, value: dict[str, Any]) -> None:
    _check()
    try:
        keyring.set_password(SERVICE, key, json.dumps(value))
    except KeyringError as e:
        raise SecretStoreError("Couldn't save to the system keychain.") from e


def get(key: str) -> dict[str, Any] | None:
    _check()
    try:
        raw = keyring.get_password(SERVICE, key)
    except KeyringError as e:
        raise SecretStoreError("Couldn't read from the system keychain.") from e
    return json.loads(raw) if raw else None


def delete(key: str) -> None:
    try:
        keyring.delete_password(SERVICE, key)
    except (PasswordDeleteError, KeyringError):
        pass


def available() -> bool:
    try:
        _check()
        return True
    except SecretStoreError:
        return False
