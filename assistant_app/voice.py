from __future__ import annotations

import shutil
import subprocess
import threading
import time
from pathlib import Path


class VoiceError(RuntimeError):
    pass


class VoiceCancelled(VoiceError):
    pass


class LocalVoice:
    def __init__(self, project_root: Path) -> None:
        self._listen_script = project_root / "windows" / "listen_once.ps1"
        self._speak_script = project_root / "windows" / "speak.ps1"
        self._lock = threading.Lock()
        self._process: subprocess.Popen[str] | None = None

    @staticmethod
    def _powershell() -> str:
        executable = shutil.which("powershell.exe")
        if not executable:
            raise VoiceError("Windows PowerShell was not found.")
        return executable

    def listen_once(self, cancel_event: threading.Event) -> str:
        if not self._listen_script.is_file():
            raise VoiceError("The local speech helper is missing.")
        command = [
            self._powershell(),
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "RemoteSigned",
            "-File",
            str(self._listen_script),
        ]
        no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=no_window,
            )
        except OSError as exc:
            raise VoiceError(f"Could not start local speech recognition: {exc}") from exc

        with self._lock:
            self._process = process
        deadline = time.monotonic() + 18
        try:
            while process.poll() is None:
                if cancel_event.wait(0.1):
                    process.terminate()
                    raise VoiceCancelled("Voice capture stopped.")
                if time.monotonic() >= deadline:
                    process.terminate()
                    raise VoiceError("Voice capture timed out. Try again in a quieter room.")
            stdout, stderr = process.communicate(timeout=2)
            if cancel_event.is_set():
                raise VoiceCancelled("Voice capture stopped.")
            if process.returncode != 0:
                detail = stderr.strip() or stdout.strip() or "Windows speech recognition returned an error."
                raise VoiceError(detail.splitlines()[-1][:300])
            phrase = stdout.strip()
            if not phrase:
                raise VoiceError("I didn't hear a phrase. Try again or type the request.")
            return phrase
        except subprocess.TimeoutExpired as exc:
            process.kill()
            raise VoiceError("Local speech recognition did not stop cleanly.") from exc
        finally:
            with self._lock:
                if self._process is process:
                    self._process = None

    def cancel(self) -> None:
        with self._lock:
            process = self._process
        if process and process.poll() is None:
            process.terminate()

    def speak(self, text: str) -> None:
        if not self._speak_script.is_file():
            return
        command = [
            self._powershell(),
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "RemoteSigned",
            "-File",
            str(self._speak_script),
        ]
        no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            subprocess.run(
                command,
                input=text,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=25,
                creationflags=no_window,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            # Spoken feedback is optional; the visible task result remains authoritative.
            return

