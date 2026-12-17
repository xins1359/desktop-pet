"""桌面宠物：镜像你的键盘鼠标、眼睛跟随光标、戴耳机时它也戴。"""
import os
import queue
import sys
import threading
import time

if sys.platform.startswith("linux") and os.environ.get("XDG_SESSION_TYPE") == "wayland":
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")  # 全局键鼠监听和窗口定位需要 X11 / XWayland

from PySide6.QtCore import QPointF, QSettings, Qt, QTimer
from PySide6.QtGui import QActionGroup, QCursor, QIcon, QPainter
from PySide6.QtWidgets import QApplication, QMenu, QWidget
from pynput import keyboard, mouse

from audio import headphones_connected
from scene import H, KEY_RECTS, ROWS, SPECIES, W, Scene

SHIFTED = dict(zip('~!@#$%^&*()_+{}|:"<>?', "`1234567890-=[]\\;',./"))
ALIAS = {
    "esc": "`", "delete": "backspace", "insert": "backspace", "home": "backspace", "end": "backspace",
    "page_up": "backspace", "page_down": "backspace", "print_screen": "backspace", "up": "down",
    "shift_l": "shift", "ctrl": "ctrl_l", "ctrl_r": "alt_r", "alt": "alt_l", "alt_gr": "alt_r",
    "cmd_l": "cmd", "cmd_r": "alt_r", "menu": "alt_r",
}
LABELS = {
    "space": "␣", "enter": "⏎", "backspace": "⌫", "tab": "⇥", "caps_lock": "⇪", "esc": "Esc",
    "shift": "⇧", "shift_l": "⇧", "shift_r": "⇧", "ctrl": "Ctrl", "ctrl_l": "Ctrl", "ctrl_r": "Ctrl",
    "alt": "Alt", "alt_l": "Alt", "alt_r": "Alt", "alt_gr": "Alt", "cmd": "Win", "cmd_l": "Win",
    "cmd_r": "Win", "left": "←", "right": "→", "up": "↑", "down": "↓", "delete": "Del",
}


def key_info(key):
    """pynput 按键 -> (迷你键盘上的位置, 显示文字)"""
    if isinstance(key, keyboard.Key):
        name = key.name
        label = LABELS.get(name, name.upper() if len(name) <= 3 else name.replace("_", " ").title())
        if name[0] == "f" and name[1:].isdigit():
            name = ROWS[0][min(int(name[1:]), 13)][0]
    else:
        ch, vk = getattr(key, "char", None), getattr(key, "vk", None)
        if not (ch and ch.isprintable()):  # 按住 Ctrl 时 char 是控制字符，用 vk 还原
            ch = chr(vk).lower() if vk and (48 <= vk <= 57 or 65 <= vk <= 90) else "?"
        label, name = ch, SHIFTED.get(ch, ch.lower())
    name = ALIAS.get(name, name)
    return (name if name in KEY_RECTS else "space"), label


def resource(*parts):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)


class Pet(QWidget):
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.settings = QSettings("vibe-pet", "pet")
        self.scale = float(self.settings.value("scale", 1.0))
        self.hp_mode = self.settings.value("hp_mode", "auto")
        self.scene = Scene(self.settings.value("species", "cat"), time.monotonic())
        self.scene.show_chars = self.settings.value("show_chars", "true") == "true"
        self.setFixedSize(int(W * self.scale), int(H * self.scale))
        pos = self.settings.value("pos")
        if pos is None:
            geo = QApplication.primaryScreen().availableGeometry()
            pos = geo.bottomRight() - self.rect().bottomRight()
        self.move(pos)
        self.last_cursor = QCursor.pos()
        self.hp_detected = None
        self.drag_from = None

        self.events = queue.SimpleQueue()
        self.listeners = [
            keyboard.Listener(on_press=lambda k: self.events.put(("key", k)),
                              on_release=lambda k: self.events.put(("keyup", k))),
            mouse.Listener(on_click=lambda x, y, b, p: self.events.put(("click", b.name, p)),
                           on_scroll=lambda x, y, dx, dy: self.events.put(("scroll",))),
        ]
        for listener in self.listeners:
            listener.daemon = True
            listener.start()
        threading.Thread(target=self._watch_audio, daemon=True).start()

        self.timer = QTimer(self, timeout=self.tick)
        self.timer.start(25)

    def _watch_audio(self):
        while True:
            self.hp_detected = headphones_connected()
            time.sleep(3)

    def tick(self):
        now, s = time.monotonic(), self.scene
        cur = QCursor.pos()
        if cur != self.last_cursor:
            d = cur - self.last_cursor
            s.mouse_moved(d.x(), d.y(), now)
            self.last_cursor = cur
        while not self.events.empty():
            ev = self.events.get()
            if ev[0] == "key":
                s.press_key(*key_info(ev[1]), now)
            elif ev[0] == "keyup":
                s.release_key(key_info(ev[1])[0], now)
            elif ev[0] == "click":
                s.mouse_button(ev[1], ev[2], now)
            else:
                s.scroll(now)
        s.phones = self.hp_mode == "on" or (self.hp_mode == "auto" and bool(self.hp_detected))
        local = self.mapFromGlobal(cur)
        s.step(now, QPointF(local.x() / self.scale, local.y() / self.scale))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.scale, self.scale)
        self.scene.paint(p)
        p.end()

    # ---------- 交互 ----------
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            g = e.globalPosition().toPoint()
            self.drag_from, self.drag_start, self.dragged = g - self.pos(), g, False

    def mouseMoveEvent(self, e):
        if self.drag_from is not None:
            g = e.globalPosition().toPoint()
            self.dragged = self.dragged or (g - self.drag_start).manhattanLength() > 4
            if self.dragged:
                self.move(g - self.drag_from)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or self.drag_from is None:
            return
        self.drag_from = None
        if self.dragged:
            self.settings.setValue("pos", self.pos())
        else:
            self.scene.poke(time.monotonic())

    def contextMenuEvent(self, e):
        menu = QMenu(self)
        self.add_choice(menu, "形象", "species", self.scene.species, [(k, v["name"]) for k, v in SPECIES.items()])
        self.add_choice(menu, "耳机", "hp_mode", self.hp_mode, [("auto", "自动检测"), ("on", "一直戴着"), ("off", "不戴")])
        self.add_choice(menu, "大小", "scale", self.scale, [(0.8, "小"), (1.0, "中"), (1.4, "大")])
        chars = menu.addAction("显示按键字符")
        chars.setCheckable(True)
        chars.setChecked(self.scene.show_chars)
        chars.toggled.connect(lambda v: self.set_option("show_chars", v))
        menu.addSeparator()
        menu.addAction("退出", QApplication.quit)
        menu.exec(e.globalPos())

    def add_choice(self, menu, title, name, current, choices):
        sub = menu.addMenu(title)
        group = QActionGroup(sub)
        for value, text in choices:
            act = sub.addAction(text)
            act.setCheckable(True)
            act.setChecked(value == current)
            act.setActionGroup(group)
            act.triggered.connect(lambda _=False, v=value: self.set_option(name, v))

    def set_option(self, name, value):
        self.settings.setValue(name, ("true" if value else "false") if isinstance(value, bool) else value)
        if name == "species":
            self.scene.species = value
        elif name == "show_chars":
            self.scene.show_chars = value
        else:
            setattr(self, name, value)
        if name == "scale":
            self.setFixedSize(int(W * value), int(H * value))


def main():
    app = QApplication(sys.argv)
    if os.path.exists(resource("assets", "icon.png")):
        app.setWindowIcon(QIcon(resource("assets", "icon.png")))
    pet = Pet()
    pet.show()
    app.aboutToQuit.connect(lambda: [listener.stop() for listener in pet.listeners])
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
