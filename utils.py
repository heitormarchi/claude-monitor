"""Pequenos helpers de formatação usados pelo widget."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional


def format_reset(resets_at: Optional[datetime]) -> str:
    if resets_at is None:
        return "—"

    now = datetime.now(timezone.utc)
    if resets_at.tzinfo is None:
        resets_at = resets_at.replace(tzinfo=timezone.utc)

    delta = resets_at - now
    total_minutes = int(delta.total_seconds() // 60)

    if total_minutes <= 0:
        return "resetando agora"

    hours, minutes = divmod(total_minutes, 60)
    local_time = resets_at.astimezone().strftime("%H:%M")

    if hours > 0:
        return f"reseta em {hours}h{minutes:02d}min ({local_time})"
    return f"reseta em {minutes}min ({local_time})"


def severity_color(severity: str, percent: float) -> str:
    if severity == "critical" or percent >= 90:
        return "#e05252"
    if severity == "warning" or percent >= 70:
        return "#e0a952"
    return "#5fb87a"
