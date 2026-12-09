"""ZENO HUD: animated core, live transcript, system stats, sensor indicators, chat mode and tray icon."""
from __future__ import annotations

import html
import math
from pathlib import Path

import psutil
from PyQt6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QBrush, QColor, QFont, QIcon, QPainter, QPen, QPixmap, QRadialGradient
from PyQt6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenu, QProgressBar,
    QPushButton, QSystemTrayIcon, QTextBrowser, QVBoxLayout, QWidget,
)

from core.events import UI

ASSETS = Path(__file__).parent / "assets"

STATE_COLORS = {
    "idle": QColor(0, 140, 210),
    "listening": QColor(0, 229, 255),
    "thinking": QColor(70, 120, 255),
    "speaking": QColor(130, 240, 255),
}
STATE_LABELS = {"idle": "STANDBY", "listening": "LISTENING", "thinking": "PROCESSING", "speaking": "SPEAKING"}


class HudBridge(QObject, UI):
    """Receives UI events from the assistant thread and re-emits them as Qt signals (thread-safe)."""

    s_state = pyqtSignal(str)
    s_level = pyqtSignal(float)
    s_user = pyqtSignal(str, str)
    s_delta = pyqtSignal(str)
    s_end = pyqtSignal()
    s_message = pyqtSignal(str)
    s_note = pyqtSignal(str)
    s_indicator = pyqtSignal(str, bool)
    s_privacy = pyqtSignal(bool)
    s_chat = pyqtSignal(bool)
    s_closing = pyqtSignal()

    def state(self, s): self.s_state.emit(s)
    def level(self, v): self.s_level.emit(float(v))
    def user(self, text, source="voice"): self.s_user.emit(text, source)
    def assistant_delta(self, text): self.s_delta.emit(text)
    def assistant_end(self): self.s_end.emit()
    def assistant_message(self, text): self.s_message.emit(text)
    def note(self, text): self.s_note.emit(text)
    def indicator(self, kind, on): self.s_indicator.emit(kind, bool(on))
    def privacy(self, on): self.s_privacy.emit(bool(on))
    def chat_mode(self, on): self.s_chat.emit(bool(on))
    def closing(self): self.s_closing.emit()


def make_icon() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    g = QRadialGradient(QPointF(32, 32), 30)
    g.setColorAt(0, QColor(220, 255, 255))
    g.setColorAt(0.35, QColor(0, 229, 255))
    g.setColorAt(1, QColor(0, 60, 140, 0))
    p.setBrush(QBrush(g))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QPointF(32, 32), 30, 30)
    p.setPen(QPen(QColor(0, 229, 255), 3))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(32, 32), 24, 24)
    p.end()
    return QIcon(pm)


class CoreWidget(QWidget):
    """The glowing core: breathes when idle, pulses to the microphone while listening and to the
    voice while speaking, spins while thinking."""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(300, 300)
        self.state = "idle"
        self.level = 0.0
        self._ls = 0.0
        self._t = 0.0
        self._color = QColor(STATE_COLORS["idle"])
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)

    def set_state(self, s: str) -> None:
        self.state = s if s in STATE_COLORS else "idle"

    def set_level(self, v: float) -> None:
        self.level = max(0.0, min(1.0, v))

    def _tick(self) -> None:
        self._t += 0.033
        self.level *= 0.88  # decays if the source stops reporting
        target = self.level if self.state in ("listening", "speaking") else 0.0
        self._ls += (target - self._ls) * 0.4
        tc, c = STATE_COLORS[self.state], self._color
        self._color = QColor(*(int(a + (b - a) * 0.12) for a, b in ((c.red(), tc.red()), (c.green(), tc.green()), (c.blue(), tc.blue()))))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h, t, ls, col = self.width(), self.height(), self._t, self._ls, self._color
        c = QPointF(w / 2, h / 2)
        R = min(w, h) / 2 - 8
        spin = {"idle": 0.25, "listening": 0.5, "thinking": 3.0, "speaking": 0.9}[self.state]
        breathe = {"idle": 0.035 * math.sin(t * 1.3), "listening": 0.04 * math.sin(t * 3),
                   "thinking": 0.03 * math.sin(t * 7), "speaking": 0.03 * math.sin(t * 5)}[self.state]
        pulse = breathe + 0.32 * ls
        r0 = R * 0.40 * (1 + pulse)

        # outer glow
        g = QRadialGradient(c, R * (0.95 + pulse * 0.6))
        g.setColorAt(0.0, QColor(col.red(), col.green(), col.blue(), 150))
        g.setColorAt(0.5, QColor(col.red(), col.green(), col.blue(), 45))
        g.setColorAt(1.0, QColor(col.red(), col.green(), col.blue(), 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(c, R, R)

        # tick ring
        p.setPen(QPen(QColor(col.red(), col.green(), col.blue(), 90), 1))
        for i in range(72):
            a = math.radians(i * 5 + t * spin * 8)
            r1, r2 = R * 0.96, R * (0.99 if i % 6 else 1.0)
            p.drawLine(QPointF(c.x() + r1 * math.cos(a), c.y() + r1 * math.sin(a)),
                       QPointF(c.x() + r2 * math.cos(a), c.y() + r2 * math.sin(a)))

        # rotating arc rings
        for radius, speed, n, width, alpha in ((0.88, 1.0, 3, 2.0, 200), (0.74, -1.6, 4, 1.5, 150), (0.60, 2.4, 2, 2.5, 120)):
            pen = QPen(QColor(col.red(), col.green(), col.blue(), alpha), width)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            rr = R * radius
            rect = QRectF(c.x() - rr, c.y() - rr, rr * 2, rr * 2)
            for k in range(n):
                start = (t * spin * speed * 40 + k * 360 / n) % 360
                p.drawArc(rect, int(start * 16), int(360 / n * 0.55 * 16))

        # audio-reactive spectrum bars
        bars = 64
        for i in range(bars):
            a = 2 * math.pi * i / bars
            wave = 0.5 + 0.5 * math.sin(i * 0.9 + t * 7) * math.sin(i * 0.37 - t * 3)
            amp = 0.06 + 0.05 * math.sin(i * 0.5 + t * 1.5) + ls * (0.25 + 0.75 * wave)
            r1, r2 = r0 * 1.22, r0 * 1.22 + R * 0.22 * amp
            p.setPen(QPen(QColor(col.red(), col.green(), col.blue(), 210), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(c.x() + r1 * math.cos(a), c.y() + r1 * math.sin(a)),
                       QPointF(c.x() + r2 * math.cos(a), c.y() + r2 * math.sin(a)))

        # the core
        g2 = QRadialGradient(c, r0)
        g2.setColorAt(0.0, QColor(235, 255, 255, 255))
        g2.setColorAt(0.35, QColor(min(255, col.red() + 90), min(255, col.green() + 40), 255, 240))
        g2.setColorAt(1.0, QColor(col.red(), col.green(), col.blue(), 140))
        p.setPen(QPen(QColor(col.red(), col.green(), col.blue(), 255), 2))
        p.setBrush(QBrush(g2))
        p.drawEllipse(c, r0, r0)
        p.end()


class StatsPanel(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        title = QLabel("SYSTEM")
        title.setObjectName("sectionTitle")
        lay.addWidget(title)
        self.bars: dict[str, tuple[QProgressBar, QLabel]] = {}
        for key in ("CPU", "RAM", "BAT"):
            row = QHBoxLayout()
            name = QLabel(key)
            name.setFixedWidth(34)
            name.setObjectName("statName")
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setTextVisible(False)
            bar.setFixedHeight(8)
            val = QLabel("--")
            val.setFixedWidth(86)
            val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            val.setObjectName("statVal")
            row.addWidget(name)
            row.addWidget(bar, 1)
            row.addWidget(val)
            lay.addLayout(row)
            self.bars[key] = (bar, val)
        psutil.cpu_percent(None)  # prime the counter
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(2000)
        self.refresh()

    def refresh(self) -> None:
        cpu = psutil.cpu_percent(None)
        mem = psutil.virtual_memory().percent
        self._set("CPU", cpu, f"{cpu:.0f}%")
        self._set("RAM", mem, f"{mem:.0f}%")
        bat = psutil.sensors_battery()
        if bat is None:
            self._set("BAT", 0, "no battery")
        else:
            self._set("BAT", bat.percent, f"{bat.percent:.0f}%{' ⚡' if bat.power_plugged else ''}")

    def _set(self, key: str, pct: float, text: str) -> None:
        bar, val = self.bars[key]
        bar.setValue(int(pct))
        val.setText(text)


class Chip(QLabel):
    def __init__(self, text: str, kind: str = "sensor"):
        super().__init__(text)
        self.setObjectName("chip")
        self.setProperty("kind", kind)
        self.setProperty("active", False)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def set_active(self, on: bool) -> None:
        self.setProperty("active", on)
        self.style().unpolish(self)
        self.style().polish(self)


class HudWindow(QMainWindow):
    def __init__(self, controller, bridge: HudBridge, user_name: str = "Harshit"):
        super().__init__()
        self.ctl = controller
        self.user_name = user_name
        self._messages: list[tuple[str, str]] = []  # (role, text)
        self._streaming = False
        self._mic_off_token = 0
        self._tray_hint_shown = False
        self.setWindowTitle("ZENO")
        self.setWindowIcon(make_icon())
        self.resize(1040, 660)
        qss = ASSETS / "hud.qss"
        if qss.exists():
            self.setStyleSheet(qss.read_text(encoding="utf-8"))

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(22, 18, 22, 18)
        outer.setSpacing(22)

        # ---- left: header, core, indicators, controls ----
        left = QVBoxLayout()
        title = QLabel("ZENO")
        title.setObjectName("title")
        f = QFont("Segoe UI", 34, QFont.Weight.Bold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 14)
        title.setFont(f)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status = QLabel(STATE_LABELS["idle"])
        self.status.setObjectName("status")
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.core = CoreWidget()
        left.addWidget(title)
        left.addWidget(self.status)
        left.addWidget(self.core, 1)

        chips = QHBoxLayout()
        self.chips = {"mic": Chip("● MIC"), "screen": Chip("● SCREEN"), "camera": Chip("● CAMERA"), "privacy": Chip("🔒 PRIVACY", "privacy")}
        for c in self.chips.values():
            chips.addWidget(c)
        left.addLayout(chips)

        btns = QHBoxLayout()
        self.btn_chat = QPushButton("CHAT MODE")
        self.btn_chat.setCheckable(True)
        self.btn_privacy = QPushButton("PRIVACY MODE")
        self.btn_privacy.setCheckable(True)
        self.btn_stop = QPushButton("STOP")
        for b in (self.btn_chat, self.btn_privacy, self.btn_stop):
            btns.addWidget(b)
        left.addLayout(btns)
        outer.addLayout(left, 5)

        # ---- right: stats, transcript, chat bar ----
        right = QVBoxLayout()
        right.addWidget(StatsPanel())
        t_title = QLabel("TRANSCRIPT")
        t_title.setObjectName("sectionTitle")
        right.addSpacing(8)
        right.addWidget(t_title)
        self.transcript = QTextBrowser()
        self.transcript.setObjectName("transcript")
        right.addWidget(self.transcript, 1)
        self.chat_bar = QWidget()
        cb = QHBoxLayout(self.chat_bar)
        cb.setContentsMargins(0, 0, 0, 0)
        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText("Type to Zeno and press Enter…")
        self.btn_send = QPushButton("SEND")
        cb.addWidget(self.chat_input, 1)
        cb.addWidget(self.btn_send)
        self.chat_bar.setVisible(False)
        right.addWidget(self.chat_bar)
        outer.addLayout(right, 4)

        # ---- tray ----
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(make_icon(), self)
            self.tray.setToolTip("ZENO")
            menu = QMenu()
            self.act_show = QAction("Show / hide HUD", menu)
            self.act_chat = QAction("Chat mode", menu, checkable=True)
            self.act_privacy = QAction("Privacy mode", menu, checkable=True)
            act_quit = QAction("Quit ZENO", menu)
            for a in (self.act_show, self.act_chat, self.act_privacy):
                menu.addAction(a)
            menu.addSeparator()
            menu.addAction(act_quit)
            self.act_show.triggered.connect(self.toggle_visible)
            self.act_chat.triggered.connect(self.btn_chat.setChecked)
            self.act_chat.triggered.connect(self._chat_clicked)
            self.act_privacy.triggered.connect(self.btn_privacy.setChecked)
            self.act_privacy.triggered.connect(self._privacy_clicked)
            act_quit.triggered.connect(self.quit_app)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(lambda r: self.toggle_visible() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
            self.tray.show()

        # ---- signals ----
        self.btn_chat.clicked.connect(self._chat_clicked)
        self.btn_privacy.clicked.connect(self._privacy_clicked)
        self.btn_stop.clicked.connect(self.ctl.interrupt)
        self.btn_send.clicked.connect(self._send)
        self.chat_input.returnPressed.connect(self._send)
        bridge.s_state.connect(self.on_state)
        bridge.s_level.connect(self.core.set_level)
        bridge.s_user.connect(self.on_user)
        bridge.s_delta.connect(self.on_delta)
        bridge.s_end.connect(self.on_end)
        bridge.s_message.connect(self.on_message)
        bridge.s_note.connect(self.on_note)
        bridge.s_indicator.connect(self.on_indicator)
        bridge.s_privacy.connect(self.on_privacy)
        bridge.s_chat.connect(self.on_chat_mode)
        bridge.s_closing.connect(self.quit_app)
        self.on_chat_mode(getattr(controller, "chat_mode", False))

    # ---- controls ----
    def _chat_clicked(self, *_):
        self.ctl.set_chat_mode(self.btn_chat.isChecked())

    def _privacy_clicked(self, *_):
        self.ctl.set_privacy(self.btn_privacy.isChecked())

    def _send(self):
        text = self.chat_input.text().strip()
        if text:
            self.chat_input.clear()
            self.ctl.submit_text(text)

    def toggle_visible(self):
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    def quit_app(self):
        if self.tray:
            self.tray.hide()
        self.ctl.shutdown()
        QApplication.quit()

    def closeEvent(self, e):
        if self.tray and self.tray.isVisible():
            e.ignore()  # minimise to tray; Zeno keeps listening
            self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self.tray.showMessage("ZENO", "Still running in the tray. Right-click the icon to quit.",
                                      QSystemTrayIcon.MessageIcon.Information, 3000)
        else:
            self.quit_app()
            e.accept()

    # ---- bridge slots ----
    def on_state(self, s: str):
        self.core.set_state(s)
        self.status.setText(STATE_LABELS.get(s, s.upper()))

    def on_indicator(self, kind: str, on: bool):
        chip = self.chips.get(kind)
        if chip is None:
            return
        if kind == "mic":  # debounce: the mic is re-opened between listening windows
            self._mic_off_token += 1
            if on:
                chip.set_active(True)
            else:
                token = self._mic_off_token
                QTimer.singleShot(700, lambda: chip.set_active(False) if token == self._mic_off_token else None)
        else:
            chip.set_active(on)

    def on_privacy(self, on: bool):
        self.chips["privacy"].set_active(on)
        for w in (self.btn_privacy,):
            w.blockSignals(True)
            w.setChecked(on)
            w.setText("PRIVACY MODE: ON" if on else "PRIVACY MODE")
            w.blockSignals(False)
        if self.tray:
            self.act_privacy.setChecked(on)

    def on_chat_mode(self, on: bool):
        self.btn_chat.blockSignals(True)
        self.btn_chat.setChecked(on)
        self.btn_chat.setText("CHAT MODE: ON" if on else "CHAT MODE")
        self.btn_chat.blockSignals(False)
        self.chat_bar.setVisible(on)
        if on:
            self.chat_input.setFocus()
        if self.tray:
            self.act_chat.setChecked(on)

    def on_user(self, text: str, source: str):
        self._streaming = False
        self._add("you", text)

    def on_delta(self, text: str):
        if self._streaming and self._messages and self._messages[-1][0] == "zeno":
            self._messages[-1] = ("zeno", self._messages[-1][1] + text)
        else:
            self._messages.append(("zeno", text))
            self._streaming = True
        self._render()

    def on_end(self):
        self._streaming = False

    def on_message(self, text: str):
        self._streaming = False
        self._add("zeno", text)

    def on_note(self, text: str):
        self._add("note", text)

    def _add(self, role: str, text: str):
        self._messages.append((role, text))
        self._messages = self._messages[-200:]
        self._render()

    def _render(self):
        parts = []
        for role, text in self._messages:
            body = html.escape(text.strip()).replace("\n", "<br>")
            if role == "you":
                parts.append(f'<p><span style="color:#7aa7ff;font-weight:bold">{html.escape(self.user_name.upper())}</span><br>'
                             f'<span style="color:#dfe9ff">{body}</span></p>')
            elif role == "zeno":
                parts.append(f'<p><span style="color:#00e5ff;font-weight:bold">ZENO</span><br>'
                             f'<span style="color:#bff6ff">{body}</span></p>')
            else:
                parts.append(f'<p style="color:#ffb454"><i>{body}</i></p>')
        self.transcript.setHtml("".join(parts))
        sb = self.transcript.verticalScrollBar()
        sb.setValue(sb.maximum())
