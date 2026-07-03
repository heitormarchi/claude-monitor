"""Janela sempre-no-topo + ícone na bandeja do sistema para o Claude Monitor.

Layout compacto e sem moldura: pensado para ficar pousado sobre a barra de
tarefas do Windows. Sem títulos/labels nas barras (o usuário já sabe o que
cada uma significa pela ordem) — os detalhes ficam disponíveis via tooltip.
"""
from __future__ import annotations

import ctypes
from datetime import datetime

from PySide6.QtCore import Qt, QTimer, QPoint
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from api_client import LimitWindow, UsageFetchError, fetch_usage
from config import ConfigError, load_config, save_session_cookie
from utils import format_reset, severity_color

DEFAULT_REFRESH_MINUTES = 1
WIDGET_WIDTH = 130
WIDGET_HEIGHT = 50
BAR_GAP = 5

# A barra de tarefas do Windows também é "topmost" e reafirma seu próprio
# z-order com muita frequência (a cada interação, hover, etc.) — bem mais
# rápido do que os 2s usados originalmente aqui. Com um intervalo tão longo o
# widget ficava atrás da barra na maior parte do tempo. Reforçamos o topmost
# via SetWindowPos num intervalo curto para acompanhar isso.
HWND_TOPMOST = -1
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010
KEEP_ON_TOP_INTERVAL_MS = 200

_user32 = ctypes.windll.user32
_user32.SetWindowPos.argtypes = [
    ctypes.c_void_p,  # hWnd
    ctypes.c_void_p,  # hWndInsertAfter
    ctypes.c_int,     # X
    ctypes.c_int,     # Y
    ctypes.c_int,     # cx
    ctypes.c_int,     # cy
    ctypes.c_uint,    # uFlags
]
_user32.SetWindowPos.restype = ctypes.c_int


def make_icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(QColor("#d97757"))
    painter.setPen(Qt.NoPen)
    painter.drawEllipse(4, 4, 56, 56)
    painter.setPen(QColor("white"))
    painter.setFont(QFont("Segoe UI", 24, QFont.Bold))
    painter.drawText(pixmap.rect(), Qt.AlignCenter, "C")
    painter.end()
    return QIcon(pixmap)


class ThinBar(QProgressBar):
    """Barra fina, sem texto — só cor e tooltip com o detalhe.

    Clicar e arrastar em qualquer barra move a janela (não há moldura/handle
    dedicado — as próprias barras servem de área de arraste).
    """

    def __init__(self):
        super().__init__()
        self.setRange(0, 100)
        self.setTextVisible(False)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumHeight(2)
        self.setCursor(Qt.SizeAllCursor)
        self._drag_offset: QPoint | None = None

    def update_values(self, window: LimitWindow):
        pct = round(window.percent)
        self.setValue(pct)
        color = severity_color(window.severity, window.percent)
        self.setStyleSheet(
            f"QProgressBar {{ background-color: #35302b; border-radius: 2px; }}"
            f"QProgressBar::chunk {{ background-color: {color}; border-radius: 2px; }}"
        )
        self.setToolTip(f"{window.label}: {pct}% — {format_reset(window.resets_at)}")

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton and self._drag_offset is not None:
            self.window().move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_offset = None


class MonitorWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Claude Monitor")
        self.setWindowFlags(
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
        )
        self.setFixedSize(WIDGET_WIDTH, WIDGET_HEIGHT)

        self._auto_refresh_enabled = True
        self._scoped_rows: list[ThinBar] = []

        try:
            self._config = load_config()
        except ConfigError as exc:
            self._config = None
            self._config_error = str(exc)
        else:
            self._config_error = None

        self._build_ui()
        self._build_tray()

        interval_minutes = (self._config or {}).get("refresh_interval_minutes", DEFAULT_REFRESH_MINUTES)
        self.timer = QTimer(self)
        self.timer.setInterval(interval_minutes * 60 * 1000)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()

        self._keep_on_top_timer = QTimer(self)
        self._keep_on_top_timer.setInterval(KEEP_ON_TOP_INTERVAL_MS)
        self._keep_on_top_timer.timeout.connect(self._force_topmost)
        self._keep_on_top_timer.start()

        self.refresh()

    def _force_topmost(self):
        if not self.isVisible():
            return
        hwnd = int(self.winId())
        _user32.SetWindowPos(
            hwnd, HWND_TOPMOST, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
        )

    def showEvent(self, event):
        super().showEvent(event)
        self._force_topmost()

    # ---------- UI ----------
    def _build_ui(self):
        self.setStyleSheet(
            """
            QWidget { background-color: #1e1a17; color: #f2ede7; font-family: 'Segoe UI'; }
            QPushButton {
                background-color: #35302b; border: none; border-radius: 4px;
                color: #f2ede7; font-size: 10px; padding: 1px;
            }
            QPushButton:hover { background-color: #443d36; }
            #statusLabel { color: #6f665e; font-size: 8px; }
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(3, BAR_GAP, 3, BAR_GAP)
        root.setSpacing(0)

        content_row = QHBoxLayout()
        content_row.setSpacing(3)

        self.bars_col = QVBoxLayout()
        self.bars_col.setSpacing(BAR_GAP)
        self.session_bar = ThinBar()
        self.bars_col.addWidget(self.session_bar)

        self.weekly_bar = ThinBar()
        self.bars_col.addWidget(self.weekly_bar)

        content_row.addLayout(self.bars_col, 1)

        buttons_col = QVBoxLayout()
        buttons_col.setSpacing(1)
        self.toggle_button = QPushButton("❚❚")
        self.toggle_button.setFixedSize(16, 14)
        self.toggle_button.setToolTip("Pausar auto-refresh")
        self.toggle_button.clicked.connect(self.toggle_auto_refresh)
        buttons_col.addWidget(self.toggle_button)

        self.refresh_button = QPushButton("⟳")
        self.refresh_button.setFixedSize(16, 14)
        self.refresh_button.setToolTip("Atualizar agora")
        self.refresh_button.clicked.connect(self.refresh)
        buttons_col.addWidget(self.refresh_button)

        self.status_label = QLabel("—")
        self.status_label.setObjectName("statusLabel")
        self.status_label.setAlignment(Qt.AlignHCenter)
        buttons_col.addWidget(self.status_label)

        buttons_col.addStretch()
        content_row.addLayout(buttons_col)

        # bars_col não recebe AlignTop de propósito: ele deve esticar para
        # preencher toda a altura da linha, e as barras (Expanding) absorvem
        # esse espaço. buttons_col fica ancorado no topo (tamanho fixo).
        content_row.setAlignment(buttons_col, Qt.AlignTop)

        root.addLayout(content_row)

        # Só aparece quando o cookie expira ou a config está incompleta —
        # fica escondido no uso normal do dia a dia.
        self.update_cookie_button = QPushButton("🔑 colar cookie novo")
        self.update_cookie_button.setFixedHeight(18)
        self.update_cookie_button.setStyleSheet(
            "QPushButton { background-color: #7a3b2e; font-size: 9px; }"
            "QPushButton:hover { background-color: #8f4636; }"
        )
        self.update_cookie_button.clicked.connect(self.prompt_update_cookie)
        self.update_cookie_button.hide()
        root.addWidget(self.update_cookie_button)

    def _build_tray(self):
        self.tray = QSystemTrayIcon(make_icon(), self)
        self.tray.setToolTip("Claude Monitor")

        menu = QMenu()
        show_action = QAction("Mostrar/Ocultar", self)
        show_action.triggered.connect(self.toggle_visibility)
        menu.addAction(show_action)

        self.tray_toggle_action = QAction("Pausar auto-refresh", self)
        self.tray_toggle_action.triggered.connect(self.toggle_auto_refresh)
        menu.addAction(self.tray_toggle_action)

        refresh_action = QAction("Atualizar agora", self)
        refresh_action.triggered.connect(self.refresh)
        menu.addAction(refresh_action)

        menu.addSeparator()

        update_cookie_action = QAction("Colar novo cookie de sessão…", self)
        update_cookie_action.triggered.connect(self.prompt_update_cookie)
        menu.addAction(update_cookie_action)

        menu.addSeparator()

        quit_action = QAction("Sair", self)
        quit_action.triggered.connect(QApplication.instance().quit)
        menu.addAction(quit_action)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    # ---------- Comportamento ----------
    def _on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.toggle_visibility()

    def contextMenuEvent(self, event):
        self.tray.contextMenu().exec(event.globalPos())

    def toggle_visibility(self):
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    def toggle_auto_refresh(self):
        self._auto_refresh_enabled = not self._auto_refresh_enabled
        if self._auto_refresh_enabled:
            self.timer.start()
            tooltip = "Pausar auto-refresh"
        else:
            self.timer.stop()
            tooltip = "Retomar auto-refresh"
        self.toggle_button.setToolTip(tooltip)
        self.tray_toggle_action.setText(tooltip)
        self._update_status_suffix()

    def _clear_scoped_rows(self):
        for row in self._scoped_rows:
            self.bars_col.removeWidget(row)
            row.deleteLater()
        self._scoped_rows = []

    def _update_status_suffix(self):
        now_str = datetime.now().strftime("%H:%M")
        if self._auto_refresh_enabled:
            self.status_label.setText(now_str)
        else:
            self.status_label.setText(f"{now_str} · pausado")

    def prompt_update_cookie(self):
        cookie, ok = QInputDialog.getText(
            self,
            "Atualizar cookie de sessão",
            "Cole o valor do cookie 'sessionKey'\n"
            "(Chrome DevTools > Application > Cookies > https://claude.ai):",
            QLineEdit.Password,
        )
        if not ok or not cookie.strip():
            return

        save_session_cookie(cookie)
        self._config = None  # força recarregar do disco no próximo refresh()
        self.update_cookie_button.hide()
        self.refresh()

    def refresh(self):
        if self._config is None:
            try:
                self._config = load_config()
                self._config_error = None
            except ConfigError as exc:
                self.status_label.setText("erro")
                self.status_label.setToolTip(str(exc))
                self.update_cookie_button.show()
                return

        try:
            report = fetch_usage(self._config["org_id"], self._config["session_cookie"])
        except UsageFetchError as exc:
            self.status_label.setText("erro")
            self.status_label.setToolTip(str(exc))
            self.update_cookie_button.show()
            return

        self.update_cookie_button.hide()
        self.session_bar.update_values(report.session)
        self.weekly_bar.update_values(report.weekly)

        self._clear_scoped_rows()
        for window in report.scoped_weekly:
            bar = ThinBar()
            bar.update_values(window)
            self.bars_col.addWidget(bar)
            self._scoped_rows.append(bar)

        self.status_label.setToolTip("")
        self._update_status_suffix()

    def closeEvent(self, event):
        # Fechar minimiza para a bandeja em vez de encerrar o app —
        # é o que mantém o widget "sempre em primeiro plano até minimizar".
        event.ignore()
        self.hide()
