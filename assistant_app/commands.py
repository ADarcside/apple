from __future__ import annotations

import re
from dataclasses import dataclass


class CommandError(ValueError):
    """The request is outside the deliberately small first-version grammar."""


@dataclass(frozen=True)
class SaveRequest:
    file_name: str
    export_pdf: bool
    folder_alias: str | None = None


_PDF_SUFFIX = re.compile(
    r"\s*(?:(?:,\s*)?(?:and|then)\s+)?(?:export|make|create)"
    r"(?:\s+it)?(?:\s+as)?(?:\s+a)?\s+pdf(?:\s+file)?\s*[.!]?\s*$",
    re.IGNORECASE,
)
_SAVE_PREFIX = re.compile(
    r"^(?:please\s+)?save"
    r"(?:\s+(?:this|the\s+(?:open\s+)?(?:word\s+)?document))?"
    r"\s+as\s+(.+?)"
    r"(?:\s+(?:in|to)\s+(documents|desktop|downloads))?\s*[.!]?\s*$",
    re.IGNORECASE,
)
_INVALID_FILENAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WINDOWS_RESERVED = re.compile(r"^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?$", re.IGNORECASE)


def validate_file_name(value: str) -> str:
    name = value.strip().strip("\"'").strip()
    if name.lower().endswith(".docx"):
        name = name[:-5].rstrip()
    if not name:
        raise CommandError("Say or enter a file name first.")
    if name in {".", ".."} or _INVALID_FILENAME.search(name):
        raise CommandError("Use a file name without path separators or Windows-reserved characters.")
    if name.endswith((".", " ")):
        raise CommandError("A Windows file name cannot end with a period or space.")
    if _WINDOWS_RESERVED.match(name):
        raise CommandError("That name is reserved by Windows. Choose another file name.")
    if len(name) > 150:
        raise CommandError("Keep the file name under 151 characters.")
    return name


def parse_save_request(text: str) -> SaveRequest:
    """Parse a narrow save request. Ambiguous requests fail closed."""
    raw = text.strip()
    if not raw:
        raise CommandError("I didn't receive a request.")

    export_pdf = _PDF_SUFFIX.search(raw) is not None
    base_text = _PDF_SUFFIX.sub("", raw).strip() if export_pdf else raw
    match = _SAVE_PREFIX.fullmatch(base_text)
    if not match:
        raise CommandError(
            "This first version understands: ‘Save this as <name>’ and optionally ‘and export as PDF’."
        )

    file_name = validate_file_name(match.group(1))
    alias = match.group(2)
    return SaveRequest(file_name=file_name, export_pdf=export_pdf, folder_alias=alias.lower() if alias else None)

