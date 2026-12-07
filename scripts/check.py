"""Command-line system check: is everything Clip & Ship needs installed?"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from clipship.config import Settings  # noqa: E402
from clipship.media.capabilities import system_report  # noqa: E402


def main() -> int:
    s = Settings()
    rep = system_report(s.ffmpeg, s.ffprobe)
    print(f"\nClip & Ship system check ({rep['platform']})\n")
    for c in rep["checks"]:
        mark = "OK " if c["ok"] else ("-- " if not c["required"] else "XX ")
        opt = "" if c["required"] else " (optional)"
        print(f"  [{mark}] {c['name']:<28} {c['detail']}{opt}")
    print("\n  All required tools found.\n" if rep["ok"] else "\n  Some required tools are missing. See docs/TROUBLESHOOTING.md\n")
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
