"""桌面宠物：镜像你的键盘鼠标、眼睛跟随光标、戴耳机时它也戴，还会提醒你休息喝水。"""
import gc
import os
import queue
import sys
import threading
import time

if sys.platform.startswith("linux") and os.environ.get("XDG_SESSION_TYPE") == "wayland":
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")  # 全局键鼠监听和窗口定位需要 X11 / XWayland

from PySide6.QtCore import QPoint, QPointF, QSettings, QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtGui import QActionGroup, QCursor, QDesktopServices, QIcon, QImage, QPainter
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QLabel, QMenu, QMessageBox, QWidget, QWidgetAction

import inputs
from audio import headphones_connected
from scene import H, SIDE, SPECIES, W, Scene
from stats_view import StatsDialog
from sysmon import SysMon
from tracker import INTERVALS, MODES, REMINDERS, Tracker

WIN = sys.platform.startswith("win")
ACKS = {"sit": "好耶~ 动起来!", "eyes": "眼睛亮晶晶~", "water": "咕嘟咕嘟~\n今天第 {n} 杯水"}
AGAIN = "\n{m} 分钟后再提醒你"  # 选“重复”时补一句
ADMIN_HINT = "这个窗口权限比我高\n我看不到你的键鼠了…\n右键我 →「以管理员身份运行」"
FAST, CALM = 16, 33  # 帧间隔（毫秒）：有动作时 60 帧，安静时 30 帧
clock = time.perf_counter  # 动画用高精度时钟：Windows 上 time.monotonic() 只有 16ms 精度，动画会一顿一顿的


def resource(*parts):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)


def default_data_dir():
    return QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)


class Pet(QWidget):
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.settings = QSettings("vibe-pet", "pet")
        self.scale = float(self.settings.value("scale", 1.0))
        self.hp_mode = self.settings.value("hp_mode", "auto")
        self.mode = self.settings.value("mode", "auto")
        self.data_dir = self.settings.value("data_dir") or default_data_dir()
        self.tracker = Tracker(os.path.join(self.data_dir, "stats.json"))
        for kind, info in REMINDERS.items():
            self.tracker.intervals[kind] = int(self.settings.value("remind_" + kind, info["default"]))
        self.scene = Scene(self.settings.value("species", "cat"), clock())
        self.scene.show_chars = self.settings.value("show_chars", "true") == "true"
        self.scene.init_mode(self.current_mode(), dozing=self.mode == "idle")
        self.sysmon = SysMon() if self.settings.value("sysmon", "false") == "true" else None
        self.sys_timer = QTimer(self, timeout=self.sample_sys)
        self.setFixedSize(int(W * self.scale), int(H * self.scale))
        pos = self.settings.value("pos")
        if pos is None:
            geo = QApplication.primaryScreen().availableGeometry()
            pos = geo.bottomRight() - self.rect().bottomRight()
        else:  # 两侧栏的宽度变了（旧版没有侧栏），挪一下窗口让宠物留在原处
            old = int(self.settings.value("side", 52 if self.settings.value("layout") == "2" else 0))
            if old != SIDE:
                pos = pos - QPoint(int((SIDE - old) * self.scale), 0)
                self.settings.setValue("pos", pos)
        self.settings.setValue("side", SIDE)
        self.settings.remove("layout")
        self.move(pos)
        self.hp_detected = None
        self.drag_from = None
        self.admin = inputs.is_admin()
        self.warned_pid = None
        self.last_slow = self.last_save = clock()
        self.hand = False  # 光标是不是手形（指着卡片上的按钮）

        self.events = queue.SimpleQueue()
        inputs.start(self.events.put)
        threading.Thread(target=self._watch_audio, daemon=True).start()

        self.frame = QTimer(self, timeout=self.tick)
        self.frame.setTimerType(Qt.PreciseTimer)  # 默认的粗略定时器在 Windows 上会抖到 30ms 左右
        self.frame.start(FAST)
        self.slow = QTimer(self, timeout=self.slow_tick)
        QTimer.singleShot(300, self.start_slow)  # 窗口出现后很快就展开两侧卡片，不用等满一秒

    def start_slow(self):
        self.slow_tick()
        self.slow.start(1000)
        if self.sysmon:
            self.start_sysmon()

    def start_sysmon(self):
        """打开系统监控卡片：卡片先展开，展开完正好拿到第一次读数，两个仪表从 0 扫上去。"""
        self.scene.sys_on = True
        self.sys_timer.start(450)

    def sample_sys(self):
        self.sys_timer.setInterval(1000)  # 第一次读数之后每秒一次
        reading = self.sysmon.sample() if self.sysmon else None
        if reading:
            self.scene.push_sys(*reading)

    def warm_up(self):
        """显示前把所有元素离屏画一遍：字体加载、位图缓存都在这时完成，第一次出现时就不会卡一下。"""
        s, now = self.scene, clock()
        dpr = self.devicePixelRatioF()
        saved = (s.sys_on, s.sys, s.cpu_hist, s.sys_h, s.timers, s.rem_rows, s.rem_h, s.talk_text, s.talk_until)
        s.sys_on, s.sys, s.cpu_hist, s.sys_h = True, (0.0, 0.0), [0.0, 0.0], 50
        s.timers = s.rem_rows = [("water", "喝水", 90, 600, False), ("sit", "活动", 0, 600, True)]
        s.rem_h, s.talk_text, s.talk_until = 60, "喵~\n…", now + 1
        img = QImage(int(W * self.scale * dpr), int(H * self.scale * dpr), QImage.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(0)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.scale, self.scale)
        s.dscale = self.scale * dpr
        s.paint(p)
        p.end()
        (s.sys_on, s.sys, s.cpu_hist, s.sys_h, s.timers, s.rem_rows, s.rem_h, s.talk_text, s.talk_until) = saved
        s.slots.clear()
        s.hits = {}

    def _watch_audio(self):
        while True:
            self.hp_detected = headphones_connected()
            time.sleep(3)

    def tick(self):
        now, s = clock(), self.scene
        dx = dy = 0
        while not self.events.empty():
            ev = self.events.get()
            if s.dozing:  # 待机：睡着了，不理会键鼠
                continue
            if ev[0] == "move":  # 高回报率鼠标每秒上千条位移，合并成每帧一次
                dx, dy = dx + ev[1], dy + ev[2]
            elif ev[0] == "key":
                _, pos, label, down = ev
                if not down:
                    s.release_key(pos, now)
                elif s.press_key(pos, label, now):
                    self.tracker.add("keys")
            elif ev[0] == "button":
                s.mouse_button(ev[1], ev[2], now)
                if ev[2]:
                    self.tracker.add("clicks")
            elif ev[0] == "wheel":
                s.scroll(now)
        if dx or dy:
            s.mouse_moved(dx, dy, now)
        s.phones = self.hp_mode == "on" or (self.hp_mode == "auto" and bool(self.hp_detected))
        local = self.mapFromGlobal(QCursor.pos())
        cursor = QPointF(local.x() / self.scale, local.y() / self.scale)
        s.step(now, cursor)
        hand = any(r.contains(cursor) for r in s.hits.values())
        if hand != self.hand:  # 指着“完成 / 重复”按钮时换成手形光标
            self.hand = hand
            self.setCursor(Qt.PointingHandCursor) if hand else self.unsetCursor()
        interval = FAST if s.lively() else CALM
        if self.frame.interval() != interval:
            self.frame.setInterval(interval)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.scale, self.scale)
        self.scene.dscale = self.scale * self.devicePixelRatioF()  # 位图缓存按设备像素渲染，换屏幕、改大小都会跟着变
        self.scene.paint(p)
        p.end()

    def current_mode(self):
        if self.mode in MODES:
            return self.mode
        return "play" if inputs.foreground_fullscreen() else "work"

    def slow_tick(self):
        """每秒一次：模式计时、定时提醒、权限检测、保存统计。"""
        now, s = clock(), self.scene
        dt, self.last_slow = min(now - self.last_slow, 5), now
        mode = self.current_mode()
        fired = self.tracker.tick(dt, mode, now - s.last_input)
        if fired and s.mode == "idle":  # 提醒到点会把宠物叫醒：手动待机就切到娱乐模式
            if self.mode == "idle":
                self.mode = "play"
                self.settings.setValue("mode", "play")
                s.wake_up(now)
            else:
                s.wake(now)
        for kind in fired:
            s.remind(kind, self.tracker.reminder_text(kind), REMINDERS[kind]["action"], now)
        s.dozing = self.mode == "idle"
        s.set_mode("idle" if self.tracker.away else mode, now)
        self.update_timers(now)
        if WIN and not self.admin and not s.dozing:
            pid = inputs.foreground_elevated()
            if pid and pid != self.warned_pid and not s.reminder:
                s.say(ADMIN_HINT, now, 6)
            self.warned_pid = pid or self.warned_pid
        if now - self.last_save > 30:
            self.save()

    def update_timers(self, now):
        s = self.scene
        s.set_timers([(kind, REMINDERS[kind]["short"], left, total, ringing)
                      for kind, left, total, ringing in self.tracker.queue()], now)

    def save(self):
        self.last_save = clock()
        try:
            self.tracker.save()
        except OSError:
            pass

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
            return
        pt = e.position() / self.scale
        for (action, kind), rect in self.scene.hits.items():  # 提醒卡片上的“完成 / 重复”
            if rect.contains(pt):
                self.finish(kind, action == "repeat")
                return
        if self.tracker.ringing:  # 有提醒在响时，点宠物就是“完成”
            self.finish(self.tracker.ringing[0], False)
        else:
            self.scene.poke(clock())

    def finish(self, kind, repeat):
        """处理到点的提醒：完成 = 关闭这项提醒；重复 = 重新开始一轮。喝水提醒都会记一杯水。"""
        self.tracker.finish(kind, repeat)
        if not repeat:
            self.settings.setValue("remind_" + kind, 0)
        if kind == "water":
            self.tracker.add("water")
        text = ACKS[kind].format(n=self.tracker.today()["water"])
        if repeat:
            text += AGAIN.format(m=self.tracker.intervals[kind])
        now = clock()
        self.scene.ack(kind, text, now)
        self.update_timers(now)

    def mouseDoubleClickEvent(self, e):
        """待机时双击叫醒，进入娱乐模式。"""
        if e.button() == Qt.LeftButton and self.scene.mode == "idle":
            self.scene.wake_up(clock())
            self.set_option("mode", "play")

    def drink(self):
        if "water" in self.tracker.ringing:  # 喝水提醒正在响：当作“重复”
            self.finish("water", True)
            return
        self.tracker.add("water")
        self.tracker.elapsed["water"] = 0
        now = clock()
        self.scene.ack("water", ACKS["water"].format(n=self.tracker.today()["water"]), now)
        self.update_timers(now)

    # ---------- 右键菜单 ----------
    def contextMenuEvent(self, e):
        menu = QMenu(self)
        self.add_section(menu, "宠物")
        self.add_choice(menu, "形象", "species", self.scene.species, [(k, v["name"]) for k, v in SPECIES.items()])
        self.add_choice(menu, "模式", "mode", self.mode,
                        [("auto", "自动（全屏时算娱乐）"), ("work", "工作"), ("play", "娱乐"), ("idle", "待机")])
        self.add_choice(menu, "耳机", "hp_mode", self.hp_mode, [("auto", "自动检测"), ("on", "一直戴着"), ("off", "不戴")])
        self.add_choice(menu, "大小", "scale", self.scale, [(0.8, "小"), (1.0, "中"), (1.4, "大")])
        chars = menu.addAction("显示按键字符")
        chars.setCheckable(True)
        chars.setChecked(self.scene.show_chars)
        chars.toggled.connect(lambda v: self.set_option("show_chars", v))

        self.add_section(menu, "健康")
        remind = menu.addMenu("定时提醒")
        for kind, info in REMINDERS.items():
            cur = self.tracker.intervals[kind]
            choices = [(m, "%d 分钟" % m if m else "关闭") for m in INTERVALS]
            if cur not in INTERVALS:
                choices.append((cur, "%d 分钟（自定义）" % cur))
            sub = self.add_choice(remind, info["name"], "remind_" + kind, cur, choices)
            sub.addSeparator()
            sub.addAction("自定义…", lambda _=False, k=kind: self.custom_reminder(k))
        menu.addAction("喝了一杯水 +1", self.drink)
        menu.addAction("统计…", self.show_stats)

        self.add_section(menu, "其他")
        data = menu.addMenu("数据位置")
        where = data.addAction(self.tracker.path)
        where.setEnabled(False)
        data.addAction("打开数据文件夹", self.open_data_dir)
        data.addAction("更改位置…", self.change_data_dir)
        monitor = menu.addAction("系统监控（CPU / 内存）")
        monitor.setCheckable(True)
        monitor.setChecked(self.sysmon is not None)
        monitor.toggled.connect(lambda v: self.set_option("sysmon", v))
        if WIN and not self.admin:
            menu.addAction("以管理员身份运行", self.restart_as_admin)
        menu.addAction("退出", QApplication.quit)
        menu.exec(e.globalPos())
        menu.deleteLater()  # 菜单挂在宠物窗口下，不手动释放的话每次右键都会多留一份

    def add_section(self, menu, title):
        if not menu.isEmpty():
            menu.addSeparator()
        label = QLabel(title)
        label.setStyleSheet("color: #8a8a96; font-size: 11px; font-weight: bold; padding: 3px 12px 1px 12px;")
        act = QWidgetAction(menu)
        act.setDefaultWidget(label)
        act.setEnabled(False)
        menu.addAction(act)

    def add_choice(self, menu, title, name, current, choices):
        sub = menu.addMenu(title)
        group = QActionGroup(sub)
        for value, text in choices:
            act = sub.addAction(text)
            act.setCheckable(True)
            act.setChecked(value == current)
            act.setActionGroup(group)
            act.triggered.connect(lambda _=False, v=value: self.set_option(name, v))
        return sub

    def set_option(self, name, value):
        self.settings.setValue(name, ("true" if value else "false") if isinstance(value, bool) else value)
        if name == "species":
            self.scene.species = value
        elif name == "show_chars":
            self.scene.show_chars = value
        elif name == "sysmon":
            self.sysmon = SysMon() if value else None
            if value:
                self.scene.sys, self.scene.cpu_hist, self.scene.cpu_disp, self.scene.mem_disp = None, [], 0, 0
                self.start_sysmon()
            else:
                self.scene.sys_on = False
                self.sys_timer.stop()
        elif name.startswith("remind_"):
            kind = name[len("remind_"):]
            self.tracker.set_interval(kind, value)
        else:
            setattr(self, name, value)
        if name == "scale":
            self.setFixedSize(int(W * value), int(H * value))
        if name == "mode":
            if value != "idle":
                self.scene.dozing = False
                self.scene.wake(clock())
            self.slow_tick()
        if name.startswith("remind_"):
            self.slow_tick()

    def custom_reminder(self, kind):
        cur = self.tracker.intervals[kind] or 30
        value, ok = QInputDialog.getInt(None, REMINDERS[kind]["name"], "提醒间隔（分钟，1-120）：",
                                        min(max(cur, 1), 120), 1, 120, 1, Qt.WindowStaysOnTopHint)
        if ok:
            self.set_option("remind_" + kind, value)

    def show_stats(self):
        StatsDialog(self.tracker).exec()

    def open_data_dir(self):
        os.makedirs(self.data_dir, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.data_dir))

    def change_data_dir(self):
        d = QFileDialog.getExistingDirectory(None, "选择数据保存位置", self.data_dir)
        if not d or os.path.normcase(os.path.normpath(d)) == os.path.normcase(os.path.normpath(self.data_dir)):
            return
        try:
            reused = self.tracker.use_path(os.path.join(d, "stats.json"))
        except OSError as err:
            QMessageBox.warning(None, "数据位置", "无法写入这个文件夹：\n%s" % err)
            return
        self.data_dir = os.path.normpath(d)
        self.settings.setValue("data_dir", self.data_dir)
        self.scene.say("已改用那里的数据~" if reused else "数据搬好啦~", clock(), 2)

    def restart_as_admin(self):
        self.save()
        if inputs.restart_as_admin():
            QApplication.quit()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("vibe-pet")
    app.setQuitOnLastWindowClosed(False)  # 宠物是工具窗口，不算数；否则关掉统计对话框整个程序就退出了
    if os.path.exists(resource("assets", "icon.png")):
        app.setWindowIcon(QIcon(resource("assets", "icon.png")))
    pet = Pet()
    pet.warm_up()
    pet.show()
    app.aboutToQuit.connect(pet.save)
    gc.freeze()  # 启动时创建的对象不再参与垃圾回收扫描，避免运行中偶尔卡顿
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
