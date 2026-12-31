from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from .commands import CommandError, validate_file_name


class FileOperationError(RuntimeError):
    def __init__(self, message: str, result: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.result = result or {}


def _copy_new(source: Path, target: Path, expected_size: int) -> None:
    """Create a new copy exclusively so a racing target cannot be overwritten."""
    created_by_us = False
    try:
        with source.open("rb") as source_stream:
            with target.open("xb") as target_stream:
                created_by_us = True
                shutil.copyfileobj(source_stream, target_stream, length=1024 * 1024)
                target_stream.flush()
    except OSError:
        if created_by_us:
            try:
                target.unlink(missing_ok=True)
            except OSError:
                pass
        raise
    if not target.is_file() or target.stat().st_size != expected_size:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass
        raise FileOperationError("The copied file did not match the source size; the partial copy was removed.")


def perform_file_operation(
    *,
    operation: str,
    source_path: Path,
    destination_folder: Path | None = None,
    new_name: str | None = None,
) -> dict[str, Any]:
    if source_path.is_symlink():
        raise FileOperationError("This first version will not rename or move symbolic links.")
    source = source_path.expanduser().resolve()
    if not source.is_file():
        raise FileOperationError("The selected source file no longer exists.")

    if operation in {"copy", "move"}:
        if destination_folder is None:
            raise FileOperationError("Choose a destination folder for this operation.")
        folder = destination_folder.expanduser().resolve()
        if not folder.is_dir():
            raise FileOperationError("The destination folder does not exist.")
        target = folder / source.name
        if target.exists():
            raise FileOperationError("A file with that name already exists at the destination. Nothing was overwritten.")
        source_size = source.stat().st_size
        try:
            _copy_new(source, target, source_size)
        except FileOperationError:
            raise
        except OSError as exc:
            raise FileOperationError(f"Could not copy the file: {exc}") from exc

        if operation == "copy":
            return {"ok": True, "operation": "copy", "source_path": str(source), "target_path": str(target)}

        try:
            source.unlink()
        except OSError as exc:
            raise FileOperationError(
                f"The copy was verified at {target}, but the original could not be removed: {exc}",
                {"partial": True, "source_path": str(source), "target_path": str(target)},
            ) from exc
        if source.exists() or not target.is_file() or target.stat().st_size != source_size:
            raise FileOperationError(
                "Move verification was incomplete. Check both locations before retrying.",
                {"partial": True, "source_path": str(source), "target_path": str(target)},
            )
        return {"ok": True, "operation": "move", "source_path": str(source), "target_path": str(target)}

    if operation == "rename":
        if not new_name:
            raise FileOperationError("Enter a new file name.")
        candidate = new_name.strip().strip("\"'").strip()
        source_suffix = source.suffix
        requested_suffix = Path(candidate).suffix
        if requested_suffix:
            if requested_suffix.lower() != source_suffix.lower():
                raise CommandError(f"Keep the file type as {source_suffix or 'no extension'} when renaming.")
            candidate = candidate[: -len(requested_suffix)]
        base_name = validate_file_name(candidate)
        target = source.with_name(base_name + source_suffix)
        if target == source:
            return {"ok": True, "operation": "rename", "source_path": str(source), "target_path": str(target)}
        if target.exists():
            raise FileOperationError("A file with that name already exists. Nothing was overwritten.")
        try:
            source.rename(target)
        except OSError as exc:
            raise FileOperationError(f"Could not rename the file: {exc}") from exc
        if not target.is_file() or source.exists():
            raise FileOperationError(
                "Rename verification was incomplete. Check the source and target paths before retrying.",
                {"partial": True, "source_path": str(source), "target_path": str(target)},
            )
        return {"ok": True, "operation": "rename", "source_path": str(source), "target_path": str(target)}

    raise FileOperationError("This file operation is not supported.")

