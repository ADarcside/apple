from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any


class WordAutomationError(RuntimeError):
    def __init__(self, message: str, result: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.result = result or {}


def save_active_document(folder: Path, file_name: str, export_pdf: bool) -> dict[str, Any]:
    project_root = Path(__file__).resolve().parent.parent
    script = project_root / "windows" / "save_word_document.ps1"
    if not script.is_file():
        raise WordAutomationError("The Word automation helper is missing.")

    powershell = shutil.which("powershell.exe")
    if not powershell:
        raise WordAutomationError("Windows PowerShell was not found.")

    payload = json.dumps(
        {"folder": str(folder), "file_name": file_name, "export_pdf": export_pdf},
        ensure_ascii=False,
    )
    command = [
        powershell,
        "-NoLogo",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "RemoteSigned",
        "-File",
        str(script),
    ]
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        completed = subprocess.run(
            command,
            input=payload,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            creationflags=no_window,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise WordAutomationError("Word did not finish within 60 seconds. Check Word before retrying.") from exc
    except OSError as exc:
        raise WordAutomationError(f"Could not start the Word automation helper: {exc}") from exc

    result: dict[str, Any] | None = None
    output = completed.stdout.strip()
    if output:
        for line in reversed(output.splitlines()):
            try:
                result = json.loads(line)
                break
            except json.JSONDecodeError:
                continue
    if result is None:
        detail = completed.stderr.strip() or output or "Word returned no result."
        raise WordAutomationError(detail.splitlines()[-1][:500])
    if completed.returncode != 0 or not result.get("ok"):
        raise WordAutomationError(str(result.get("error") or "Word could not complete the save."), result)
    return result

