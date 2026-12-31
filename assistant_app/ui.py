from __future__ import annotations

import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk
from typing import Any

from .activity import activity_log_path, write_activity
from .commands import (
    CommandError,
    FileRequest,
    SaveRequest,
    parse_file_request,
    parse_save_request,
    validate_file_name,
)
from .files import FileOperationError, perform_file_operation
from .voice import LocalVoice, VoiceCancelled, VoiceError
from .word import WordAutomationError, save_active_document


def _default_folder() -> Path:
    documents = Path.home() / "Documents"
    return documents if documents.is_dir() else Path.home()


def _known_folder(alias: str) -> Path:
    home = Path.home()
    if alias == "documents":
        return home / "Documents"
    if alias == "desktop":
        return home / "Desktop"
    if alias == "downloads":
        return home / "Downloads"
    raise CommandError("That folder name is not supported by this first version. Use the folder picker.")


class AssistantWindow:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.project_root = Path(__file__).resolve().parent.parent
        self.voice = LocalVoice(self.project_root)
        self.busy = False
        self.listening = False
        self.cancel_event: threading.Event | None = None
        self.file_name = tk.StringVar()
        self.selected_file = tk.StringVar(value="No file selected")
        self.destination = tk.StringVar(value=str(_default_folder()))
        self.export_pdf = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Ready. Local controls only; no cloud model or remote connection is active.")
        self.plan = tk.StringVar(value="Choose a folder, then speak or type a save request.")

        root.title("Personal Assistant — local prototype")
        root.geometry("720x610")
        root.minsize(620, 520)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._build_ui()

    def _build_ui(self) -> None:
        container = ttk.Frame(self.root, padding=18)
        container.pack(fill="both", expand=True)

        ttk.Label(container, text="Personal Assistant", font=("Segoe UI", 18, "bold")).pack(anchor="w")
        ttk.Label(
            container,
            text="Local file tasks: save/export the open Word document, or copy, move, and rename a selected file.",
            wraplength=640,
        ).pack(anchor="w", pady=(4, 14))

        ttk.Label(container, text="Request").pack(anchor="w")
        request_row = ttk.Frame(container)
        request_row.pack(fill="x", pady=(3, 8))
        self.request_entry = ttk.Entry(request_row)
        self.request_entry.pack(side="left", fill="x", expand=True)
        self.request_entry.bind("<Return>", lambda _event: self.use_typed_request())
        self.speak_button = ttk.Button(request_row, text="Speak request", command=self.start_voice)
        self.speak_button.pack(side="left", padx=(8, 0))
        self.use_button = ttk.Button(request_row, text="Use request", command=self.use_typed_request)
        self.use_button.pack(side="left", padx=(8, 0))
        self.stop_button = ttk.Button(request_row, text="Stop voice", command=self.stop_voice, state="disabled")
        self.stop_button.pack(side="left", padx=(8, 0))

        ttk.Label(
            container,
            text='Example: “Save this as AI-ML Assignment 9 and export as PDF”',
            foreground="#555555",
        ).pack(anchor="w", pady=(0, 12))

        ttk.Label(container, text="Selected file (for copy, move, or rename)").pack(anchor="w")
        selected_row = ttk.Frame(container)
        selected_row.pack(fill="x", pady=(3, 10))
        ttk.Label(selected_row, textvariable=self.selected_file, wraplength=520).pack(side="left", fill="x", expand=True)
        self.choose_file_button = ttk.Button(selected_row, text="Choose file…", command=self.browse_file)
        self.choose_file_button.pack(side="left", padx=(8, 0))

        ttk.Label(container, text="Destination folder").pack(anchor="w")
        folder_row = ttk.Frame(container)
        folder_row.pack(fill="x", pady=(3, 10))
        self.folder_entry = ttk.Entry(folder_row, textvariable=self.destination)
        self.folder_entry.pack(side="left", fill="x", expand=True)
        self.browse_button = ttk.Button(folder_row, text="Browse…", command=self.browse_folder)
        self.browse_button.pack(side="left", padx=(8, 0))

        ttk.Label(container, text="File name (without extension)").pack(anchor="w")
        self.name_entry = ttk.Entry(container, textvariable=self.file_name)
        self.name_entry.pack(fill="x", pady=(3, 8))
        self.pdf_check = ttk.Checkbutton(container, text="Also export a PDF", variable=self.export_pdf)
        self.pdf_check.pack(anchor="w", pady=(0, 12))

        ttk.Label(container, text="Planned action").pack(anchor="w")
        ttk.Label(container, textvariable=self.plan, wraplength=640, justify="left").pack(anchor="w", pady=(4, 12))
        self.save_button = ttk.Button(container, text="Save open Word document", command=self.save_from_fields)
        self.save_button.pack(anchor="w")

        ttk.Separator(container).pack(fill="x", pady=14)
        ttk.Label(container, textvariable=self.status, wraplength=640, justify="left").pack(anchor="w")
        ttk.Label(
            container,
            text=f"Local activity log: {activity_log_path()}",
            foreground="#555555",
            wraplength=640,
        ).pack(anchor="w", pady=(8, 0))

    def _set_busy(self, value: bool, listening: bool = False) -> None:
        self.busy = value
        self.listening = listening
        state = "disabled" if value else "normal"
        for widget in (self.request_entry, self.speak_button, self.use_button, self.folder_entry, self.browse_button,
                       self.name_entry, self.pdf_check, self.save_button, self.choose_file_button):
            widget.configure(state=state)
        self.stop_button.configure(state="normal" if listening else "disabled")

    def browse_folder(self) -> None:
        selected = filedialog.askdirectory(
            title="Choose where to save the document",
            initialdir=self.destination.get() or str(Path.home()),
            mustexist=True,
        )
        if selected:
            self.destination.set(selected)
            self._update_plan()

    def browse_file(self) -> None:
        selected = filedialog.askopenfilename(title="Choose a file for copy, move, or rename")
        if selected:
            self.selected_file.set(selected)
            self.plan.set(f"Selected file: {selected}")

    def _update_plan(self) -> None:
        name = self.file_name.get().strip()
        folder = self.destination.get().strip()
        if not name:
            self.plan.set("Enter a file name or use a save request.")
            return
        extension = ".docx and .pdf" if self.export_pdf.get() else ".docx"
        self.plan.set(f"Save the active Word document as {name}{extension} in: {folder}")

    def _parse_and_run(self, text: str) -> None:
        try:
            request = parse_save_request(text)
        except CommandError as exc:
            if text.strip().lower().startswith(("copy ", "move ", "rename ", "please copy ", "please move ", "please rename ")):
                try:
                    file_request = parse_file_request(text)
                except CommandError as file_exc:
                    self.status.set(str(file_exc))
                    return
                self._start_file_request(file_request)
                return
            self.status.set(str(exc))
            return
        self.file_name.set(request.file_name)
        self.export_pdf.set(request.export_pdf)
        if request.folder_alias:
            alias_path = _known_folder(request.folder_alias)
            if alias_path.is_dir():
                self.destination.set(str(alias_path))
            else:
                self.status.set(f"The {request.folder_alias.title()} folder was not found. Choose the destination with Browse…")
                return
        self._update_plan()
        self._start_save(request)

    def _start_file_request(self, request: FileRequest) -> None:
        selected = self.selected_file.get()
        if not selected or selected == "No file selected":
            self.status.set("Choose the source file first, then repeat the request.")
            return
        source = Path(selected)
        folder: Path | None = None
        if request.operation in {"copy", "move"}:
            if request.folder_alias:
                alias_path = _known_folder(request.folder_alias)
                if alias_path.is_dir():
                    self.destination.set(str(alias_path))
                else:
                    self.status.set(f"The {request.folder_alias.title()} folder was not found. Choose a destination with Browse…")
                    return
            folder = Path(self.destination.get().strip()).expanduser()
            if not folder.is_dir():
                self.status.set("Choose an existing destination folder before copying or moving.")
                return
            folder = folder.resolve()
            target_label = str(folder / source.name)
            self.plan.set(f"{request.operation.title()} the selected file to: {target_label}")
        else:
            self.file_name.set(request.new_name or "")
            self.plan.set(f"Rename the selected file to: {request.new_name or '(name required)'}")
        self._start_file_operation(request.operation, source, folder, request.new_name)

    def _start_file_operation(
        self,
        operation: str,
        source: Path,
        destination_folder: Path | None,
        new_name: str | None,
    ) -> None:
        self._set_busy(True)
        self.status.set(f"{operation.title()} in progress…")

        def file_worker() -> None:
            result: dict[str, Any] | None = None
            failure: FileOperationError | None = None
            try:
                result = perform_file_operation(
                    operation=operation,
                    source_path=source,
                    destination_folder=destination_folder,
                    new_name=new_name,
                )
            except (FileOperationError, CommandError) as exc:
                if isinstance(exc, FileOperationError):
                    failure = exc
                else:
                    failure = FileOperationError(str(exc))
            self.root.after(0, self._file_finished, operation, source, result, failure)

        threading.Thread(target=file_worker, daemon=True).start()

    def _file_finished(
        self,
        operation: str,
        source: Path,
        result: dict[str, Any] | None,
        failure: FileOperationError | None,
    ) -> None:
        self._set_busy(False)
        target_path = None
        if result:
            target_path = result.get("target_path")
        elif failure and failure.result:
            target_path = failure.result.get("target_path")
        outputs = [str(target_path)] if target_path else []
        destination = str(Path(target_path).parent) if target_path else str(source.parent)
        log_warning = False
        try:
            write_activity(
                action=f"file_{operation}",
                file_name=source.name,
                destination=destination,
                status="failed" if failure else "completed",
                outputs=outputs,
                error=str(failure) if failure else None,
            )
        except OSError:
            log_warning = True

        if failure:
            message = f"File operation failed: {failure}"
            if log_warning:
                message += " Activity history could not be written."
            self.status.set(message)
            return
        assert result is not None
        if operation in {"move", "rename"}:
            self.selected_file.set(str(result["target_path"]))
        message = f"Done. Verified file: {result['target_path']}"
        if log_warning:
            message += " Activity history could not be written."
        self.status.set(message)
        threading.Thread(target=self.voice.speak, args=(f"File {operation} complete.",), daemon=True).start()

    def use_typed_request(self) -> None:
        if self.busy:
            return
        self._parse_and_run(self.request_entry.get())

    def start_voice(self) -> None:
        if self.busy:
            return
        self.cancel_event = threading.Event()
        self._set_busy(True, listening=True)
        self.status.set("Listening locally for one task request. Press Stop voice to cancel.")

        def listen_worker() -> None:
            try:
                phrase = self.voice.listen_once(self.cancel_event or threading.Event())
                self.root.after(0, self._voice_finished, phrase, None)
            except (VoiceError, VoiceCancelled) as exc:
                self.root.after(0, self._voice_finished, None, str(exc))

        threading.Thread(target=listen_worker, daemon=True).start()

    def _voice_finished(self, phrase: str | None, error: str | None) -> None:
        self._set_busy(False)
        if error:
            self.status.set(error)
            return
        assert phrase is not None
        self.request_entry.delete(0, "end")
        self.request_entry.insert(0, phrase)
        self._parse_and_run(phrase)

    def stop_voice(self) -> None:
        if not self.listening:
            return
        if self.cancel_event:
            self.cancel_event.set()
        self.voice.cancel()
        self.status.set("Stopping voice capture…")

    def save_from_fields(self) -> None:
        if self.busy:
            return
        try:
            name = validate_file_name(self.file_name.get())
        except CommandError as exc:
            self.status.set(str(exc))
            return
        self._start_save(SaveRequest(name, self.export_pdf.get()))

    def _start_save(self, request: SaveRequest) -> None:
        folder_text = self.destination.get().strip()
        folder = Path(folder_text).expanduser()
        if not folder.is_dir():
            self.status.set("Choose an existing destination folder before saving.")
            return
        folder = folder.resolve()
        self._update_plan()
        self._set_busy(True)
        self.status.set("Saving through the active desktop Word session…")

        def save_worker() -> None:
            result: dict[str, Any] | None = None
            failure: WordAutomationError | None = None
            try:
                result = save_active_document(folder, request.file_name, request.export_pdf)
            except WordAutomationError as exc:
                failure = exc
                result = exc.result or None
            self.root.after(0, self._save_finished, request, folder, result, failure)

        threading.Thread(target=save_worker, daemon=True).start()

    def _save_finished(
        self,
        request: SaveRequest,
        folder: Path,
        result: dict[str, Any] | None,
        failure: WordAutomationError | None,
    ) -> None:
        self._set_busy(False)
        outputs: list[str] = []
        if result:
            if result.get("docx_path") and result.get("docx_saved"):
                outputs.append(str(result["docx_path"]))
            if result.get("pdf_path") and result.get("pdf_saved"):
                outputs.append(str(result["pdf_path"]))
        log_warning = False
        try:
            write_activity(
                action="save_word_document",
                file_name=request.file_name,
                destination=str(folder),
                status="failed" if failure else "completed",
                outputs=outputs,
                error=str(failure) if failure else None,
            )
        except OSError:
            # A logging failure must not turn a verified document save into a false failure.
            log_warning = True

        if failure:
            details = failure.result
            if details.get("docx_saved") and not details.get("pdf_saved"):
                message = f"DOCX saved, PDF export failed: {failure}"
            else:
                message = f"Save failed: {failure}"
            if log_warning:
                message += " Activity history could not be written."
            self.status.set(message)
            return

        assert result is not None
        output_text = " and ".join(outputs)
        message = f"Done. Verified output: {output_text}"
        if log_warning:
            message += " Activity history could not be written."
        self.status.set(message)
        threading.Thread(target=self.voice.speak, args=("Document saved." if len(outputs) == 1 else "Document and PDF saved." ,), daemon=True).start()

    def close(self) -> None:
        if self.cancel_event:
            self.cancel_event.set()
        self.voice.cancel()
        self.root.destroy()


def run() -> None:
    root = tk.Tk()
    AssistantWindow(root)
    root.mainloop()

