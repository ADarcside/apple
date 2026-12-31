from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def activity_log_path() -> Path:
    app_data = os.environ.get("LOCALAPPDATA")
    base = Path(app_data) if app_data else Path.home()
    return base / "PersonalAssistant" / "activity.jsonl"


def write_activity(
    *,
    action: str,
    file_name: str,
    destination: str,
    status: str,
    outputs: list[str] | None = None,
    error: str | None = None,
) -> Path:
    """Append task metadata locally; do not log audio or the raw prompt."""
    path = activity_log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    event: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "action": action,
        "file_name": file_name,
        "destination": destination,
        "status": status,
        "outputs": outputs or [],
    }
    if error:
        event["error"] = error[:500]
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(event, ensure_ascii=False) + "\n")
    return path

