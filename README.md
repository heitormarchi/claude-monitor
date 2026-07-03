# Claude Monitor

Widget de desktop para Windows que exibe o consumo das janelas de uso (limite de sessão e limite semanal) da sua conta Claude, direto na barra de tarefas.

<img width="245" height="53" alt="image" src="https://github.com/user-attachments/assets/93f16049-381a-4c5f-ace1-9432f62fd623" />

## Funcionalidades

- Janela compacta, sem moldura, sempre no topo — pousada sobre a barra de tarefas.
- Barras de progresso coloridas por severidade (sessão, semanal e janelas semanais com escopo específico, quando existirem).
- Ícone na bandeja do sistema com menu (mostrar/ocultar, pausar auto-refresh, atualizar agora, trocar cookie de sessão, sair).
- Auto-refresh configurável (padrão: a cada 1 minuto).
- Atualização do cookie de sessão direto pela interface, sem precisar editar arquivos manualmente.

## Requisitos

- Windows
- Python 3.10+
- Uma conta Claude (claude.ai) com cookie de sessão válido (`sessionKey`)

## Instalação

```bash
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

## Configuração

Crie um `config.json` na raiz do projeto (este arquivo é ignorado pelo git):

```json
{
  "org_id": "SEU_ORG_ID",
  "session_cookie": "SEU_SESSION_COOKIE",
  "refresh_interval_minutes": 1
}
```

- `org_id`: ID da organização Claude (visível na URL do claude.ai ou nas requisições de rede).
- `session_cookie`: valor do cookie `sessionKey` (Chrome DevTools → Application → Cookies → `https://claude.ai`).
- `refresh_interval_minutes`: intervalo de atualização automática, em minutos.

O cookie também pode ser colado depois, direto pela interface do widget (botão "colar cookie novo" ou menu da bandeja).

## Uso

```bash
.venv\Scripts\pythonw.exe main.py
```

Ou use o atalho `iniciar.bat` incluído no projeto.

## Estrutura

- `main.py` — ponto de entrada da aplicação.
- `widget.py` — janela principal, ícone da bandeja e lógica de "sempre no topo".
- `api_client.py` — cliente para buscar os dados de uso na API do Claude.
- `config.py` — carregamento/salvamento de configuração e cookie de sessão.
- `utils.py` — funções utilitárias (formatação de datas, cores por severidade, etc.).
