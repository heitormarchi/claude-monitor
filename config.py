"""Carrega configuração local (org_id e cookie de sessão) do config.json.

IMPORTANTE: o cookie de sessão dá acesso total à conta claude.ai — trate-o
como uma senha. Ele NUNCA deve ser obtido via automação de navegador; o
usuário precisa copiá-lo manualmente:

    Chrome DevTools (F12) > Application > Storage > Cookies >
    https://claude.ai > cookie "sessionKey" > copiar o valor > colar em
    config.json no campo "session_cookie".

config.json não deve ser commitado em nenhum repositório git.
"""
from __future__ import annotations

import json
from pathlib import Path

CONFIG_PATH = Path(__file__).parent / "config.json"

DEFAULT_CONFIG = {
    "org_id": "",
    "session_cookie": "",
    "refresh_interval_minutes": 1,
}

SETUP_INSTRUCTIONS = (
    "Preencha 'org_id' e 'session_cookie' em config.json antes de rodar.\n"
    "org_id: aparece na URL quando você acessa claude.ai/api/organizations/<org_id>/usage\n"
    "session_cookie: Chrome DevTools (F12) > Application > Cookies > "
    "https://claude.ai > cookie 'sessionKey' > copie o valor."
)


class ConfigError(Exception):
    pass


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        CONFIG_PATH.write_text(
            json.dumps(DEFAULT_CONFIG, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        raise ConfigError(f"config.json criado em {CONFIG_PATH}.\n\n{SETUP_INSTRUCTIONS}")

    data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    org_id = (data.get("org_id") or "").strip()
    session_cookie = (data.get("session_cookie") or "").strip()

    if not org_id or not session_cookie:
        raise ConfigError(SETUP_INSTRUCTIONS)

    return {
        "org_id": org_id,
        "session_cookie": session_cookie,
        "refresh_interval_minutes": int(data.get("refresh_interval_minutes", 1) or 1),
    }


def save_session_cookie(new_cookie: str) -> None:
    """Atualiza apenas o campo session_cookie em config.json, preservando o resto.

    Usado pelo fluxo de "colar cookie novo" do widget quando a sessão expira —
    é a única forma suportada de atualizar o cookie: colado manualmente pelo
    usuário, nunca extraído automaticamente do navegador.
    """
    data = DEFAULT_CONFIG.copy()
    if CONFIG_PATH.exists():
        data.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    data["session_cookie"] = new_cookie.strip()
    CONFIG_PATH.write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )
