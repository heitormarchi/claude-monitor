"""Cliente HTTP para o endpoint interno de uso do claude.ai.

Este endpoint não faz parte da API pública documentada da Anthropic — é o
mesmo endpoint que o frontend do claude.ai chama para desenhar o indicador
de uso (janela de 5h / 7 dias). Autentica via cookie de sessão do usuário
(ver config.py) e pode mudar de formato sem aviso, já que é interno.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

import requests

USAGE_URL_TEMPLATE = "https://claude.ai/api/organizations/{org_id}/usage"
REQUEST_TIMEOUT_SECONDS = 15


@dataclass
class LimitWindow:
    label: str
    percent: float
    resets_at: Optional[datetime]
    severity: str


@dataclass
class UsageReport:
    session: LimitWindow  # janela de 5 horas
    weekly: LimitWindow  # janela de 7 dias (todos os modelos)
    scoped_weekly: list[LimitWindow] = field(default_factory=list)  # limites por modelo


class UsageFetchError(Exception):
    pass


def _parse_iso(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _to_window(limit: Optional[dict], fallback: Optional[dict], label: str) -> LimitWindow:
    if limit:
        return LimitWindow(
            label=label,
            percent=float(limit.get("percent", 0) or 0),
            resets_at=_parse_iso(limit.get("resets_at")),
            severity=limit.get("severity") or "normal",
        )
    fallback = fallback or {}
    return LimitWindow(
        label=label,
        percent=float(fallback.get("utilization", 0) or 0),
        resets_at=_parse_iso(fallback.get("resets_at")),
        severity="normal",
    )


def fetch_usage(org_id: str, session_cookie: str) -> UsageReport:
    url = USAGE_URL_TEMPLATE.format(org_id=org_id)
    headers = {
        "Cookie": f"sessionKey={session_cookie}",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) claude-monitor/1.0",
        "Accept": "application/json",
    }

    try:
        response = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT_SECONDS)
    except requests.RequestException as exc:
        raise UsageFetchError(f"Falha de rede ao consultar uso: {exc}") from exc

    if response.status_code in (401, 403):
        raise UsageFetchError(
            f"Sessão expirada ou cookie inválido (HTTP {response.status_code}). "
            "Atualize 'session_cookie' em config.json."
        )
    if response.status_code != 200:
        raise UsageFetchError(f"Resposta inesperada da API: HTTP {response.status_code}")

    try:
        data = response.json()
    except ValueError as exc:
        raise UsageFetchError(f"Resposta não é JSON válido: {exc}") from exc

    limits = data.get("limits") or []
    session_limit = next((l for l in limits if l.get("kind") == "session"), None)
    weekly_limit = next((l for l in limits if l.get("kind") == "weekly_all"), None)
    scoped_limits = [l for l in limits if l.get("kind") == "weekly_scoped"]

    scoped_windows = []
    for limit in scoped_limits:
        scope = limit.get("scope") or {}
        model_name = (scope.get("model") or {}).get("display_name") or "modelo"
        scoped_windows.append(
            LimitWindow(
                label=f"Semanal · {model_name}",
                percent=float(limit.get("percent", 0) or 0),
                resets_at=_parse_iso(limit.get("resets_at")),
                severity=limit.get("severity") or "normal",
            )
        )

    return UsageReport(
        session=_to_window(session_limit, data.get("five_hour"), "Sessão (5h)"),
        weekly=_to_window(weekly_limit, data.get("seven_day"), "Semanal (7 dias)"),
        scoped_weekly=scoped_windows,
    )
