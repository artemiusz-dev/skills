"""Shared helpers for shelling out to `gh` and writing artifacts.

Kept apart from `diff_anchors.py` so that stays a pure, network-free library.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

# The confirm step shows a rendered review to a human, and review prose routinely carries
# em-dashes and quotes. Windows consoles default to a codepage that turns those into '?', which
# makes the text harder to check at exactly the moment it matters most.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):  # already wrapped, or not a real stream
        pass


class GhError(RuntimeError):
    def __init__(self, args: list[str], code: int, stderr: str, stdout: str = ""):
        self.code = code
        self.stderr = stderr
        self.stdout = stdout
        super().__init__(f"gh {' '.join(args)} exited {code}: {stderr.strip() or stdout.strip()}")


def gh(*args: str, check: bool = True) -> str:
    """Run `gh` and return stdout.

    Endpoints are passed already-quoted by the caller's arg list rather than through a shell,
    so PowerShell never gets a chance to read `{owner}` as a script block.
    """
    proc = subprocess.run(
        ["gh", *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if check and proc.returncode != 0:
        raise GhError(list(args), proc.returncode, proc.stderr, proc.stdout)
    return proc.stdout


def gh_json(*args: str):
    out = gh(*args)
    return json.loads(out) if out.strip() else None


def write_json(path: str, data) -> None:
    """Write UTF-8, LF, no BOM, pure ASCII.

    `gh api --input` rejects a BOM, and escaping non-ASCII here means the payload survives
    whatever codepage the shell happens to be using instead of arriving mangled.
    """
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=True)
        fh.write("\n")


def write_text(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def read_json(path: str):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def out_dir(pr: int, explicit: str | None = None) -> str:
    """Working files live under a temp dir (default .claude/temp/, gitignored).

    Override the base with the PR_REVIEW_TEMP_DIR environment variable.
    """
    base = os.environ.get("PR_REVIEW_TEMP_DIR") or os.path.join(".claude", "temp")
    return explicit or os.path.join(base, "pr-review", str(pr))


def die(msg: str, code: int) -> "None":
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(code)
