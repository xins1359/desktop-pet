"""场景：宠物（猫 / 狗 / 企鹅）、桌子、面向宠物的键盘鼠标、饮料。全部用 QPainter 画，不依赖图片。

性能：很少变化的部分（桌子和键盘、卡片的静态内容、杯子、文字气泡、粒子）按设备像素缓存成位图，每帧只重画会动的部分。
动画全部按时间推进，帧率高低只影响流畅度，不影响速度。
"""
import math
import random

from PySide6.QtCore import QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QStaticText, QTransform)

PET_W, H = 220, 200  # 宠物和桌子占的区域
SIDE = 68            # 左右两侧各留一栏：左边提醒卡片，右边系统监控卡片
W = PET_W + 2 * SIDE
CARD_W = 60          # 两侧卡片的宽度
BASE_Y = 194         # 卡片底边和桌子底边对齐
REM_ROW = 30         # 提醒卡片每行的高度
RING_ROW = 50        # 到点的那一行更高，放“完成 / 重复”两个按钮
SYS_H = 102          # 系统监控卡片的高度
INK = QColor(60, 60, 72)
WHITE = QColor(255, 255, 255)
PINK = QColor(255, 165, 180)
ACCENT = QColor(255, 140, 90)
PHONES = QColor(134, 208, 190)
KEY = QColor(226, 226, 234)
DESK = QColor(238, 232, 224)
PAD_COLOR = QColor(205, 216, 238)
CUP = QColor(255, 222, 150)
COFFEE = QColor(150, 100, 70)
COLA = QColor(105, 55, 35)
MILK = QColor(255, 252, 242)
LENS = QColor(170, 210, 255, 70)
CUSHION = QColor(255, 246, 232)
EAR_PAD = QColor(255, 190, 205)
DONE_GREEN = QColor(90, 190, 110)
HUD_BG = QColor(22, 28, 46, 235)
HUD_CYAN = QColor(80, 220, 255)
HUD_GREEN = QColor(120, 255, 180)
TIMER_COLORS = {"water": QColor(80, 165, 240), "sit": QColor(110, 195, 110), "eyes": QColor(170, 125, 230)}
SLEEP_AFTER = 60   # 秒无操作后睡觉
HANDS_OFF = 1.5    # 设备多久没操作就把手收回来
IDLE_AFTER = 2.5   # 多久没操作开始做小动作
HOLD_AFTER = 0.3   # 按住超过这个时间算长按
HOLD_TIMEOUT = 15  # 一直收不到松开事件（锁屏、UAC 弹窗）就当作已松开
MOUSE_GAIN = 0.03  # 真实鼠标移动 1 像素，迷你鼠标移动多少

SPECIES = {
    "cat": dict(name="小猫", fur=WHITE, sounds=["喵~", "喵?", "喵喵!", "呼噜~"]),
    "dog": dict(name="小狗", fur=QColor(255, 246, 232), ear=QColor(205, 150, 100),
                patch=QColor(234, 196, 155), sounds=["汪!", "汪汪~", "嗷呜~"]),
    "penguin": dict(name="企鹅", fur=QColor(36, 36, 44), beak=QColor(255, 192, 30), glasses=QColor(255, 192, 30),
                    scarf=QColor(225, 40, 40), sounds=["嘎~", "嘎嘎!", "噗~"]),
}
MODIFIERS = ("Ctrl", "Alt", "Win", "⇧")

HEAD = QPointF(110, 96)
NECK = QPointF(110, 132)
KB = QRectF(58, 154, 108, 30)
PAD = QRectF(9, 152, 38, 36)  # 鼠标垫：宠物视角在键盘右边，迷你鼠标只在垫子里移动
MOUSE = PAD.center()
MOUSE_RX, MOUSE_RY = 9, 12
MOUSE_RANGE = QPointF(PAD.width() / 2 - MOUSE_RX - 2, PAD.height() / 2 - MOUSE_RY - 2)
MUG = QPointF(192, 170)     # 宠物视角：饮料在键盘左边
MUG_GRIP = QPointF(11, -2)  # 杯柄相对杯子中心的位置
SHOULDER_L, SHOULDER_R = QPointF(82, 140), QPointF(138, 140)
REST_L, REST_R = QPointF(90, 153), QPointF(130, 153)  # 空闲时手搭在桌边
DRINKS = {"work": "coffee", "play": "cola", "idle": "milk"}
MODE_LINES = {  # 模式切换时说的话
    ("work", "play"): "下班~ 玩会儿!", ("play", "work"): "开工!",
    ("work", "idle"): "困了…睡一会儿", ("play", "idle"): "玩累了…晚安~",
    ("idle", "work"): "睡醒啦，开工!", ("idle", "play"): "睡饱啦，玩去~",
}
DREAM = QPointF(184, 32)  # 待机时右上角的梦境气泡
DREAMS = {  # 梦境 -> 梦话
    "eat": ["吧唧吧唧…", "好香…", "再来一碗…"], "play": ["嘿嘿…", "接住啦…"], "moon": ["呼…", "星星…"],
    "rainbow": ["好漂亮…"], "heart": ["喜欢你…", "嘿嘿嘿…"], "butterfly": ["别跑…", "抓到了…"],
    "icecream": ["甜甜的…", "冰冰凉…"], "fly": ["飞起来啦…", "呼呼…"],
}

ROWS = [
    [("`", 1)] + [(c, 1) for c in "1234567890-="] + [("backspace", 2)],
    [("tab", 1.5)] + [(c, 1) for c in "qwertyuiop[]"] + [("\\", 1.5)],
    [("caps_lock", 1.75)] + [(c, 1) for c in "asdfghjkl;'"] + [("enter", 2.25)],
    [("shift", 2.25)] + [(c, 1) for c in "zxcvbnm,./"] + [("shift_r", 2.75)],
    [("ctrl_l", 1.25), ("cmd", 1.25), ("alt_l", 1.25), ("space", 6.25),
     ("alt_r", 1.25), ("left", 1.25), ("down", 1.25), ("right", 1.25)],
]


def build_key_rects():
    """键盘面向宠物，所以在观众看来整体旋转了 180°：空格靠近宠物，Q 在右边。"""
    rects, u, rh = {}, KB.width() / 15, KB.height() / 5
    for r, row in enumerate(ROWS):
        x = 0
        for name, kw in row:
            rects[name] = QRectF(KB.right() - x - kw * u + 0.6, KB.bottom() - (r + 1) * rh + 0.6, kw * u - 1.2, rh - 1.2)
            x += kw * u
    return rects


KEY_RECTS = build_key_rects()
HOME_L, HOME_R = KEY_RECTS["j"].center(), KEY_RECTS["f"].center()  # 打字时两只手的基准位置


DESK_AREA = QRectF(0, 140, PET_W, 60)       # 桌子、键盘、鼠标垫：缓存成一张位图
CUP_AREA = QRectF(-15, -29, 34, 43)         # 杯子（相对杯子中心）
PHONES_AREA = QRectF(42, 40, 136, 78)       # 戴好的耳机（头部坐标）
GLASSES_AREA = QRectF(62, 70, 96, 44)       # 戴好的眼镜（头部坐标）
GLYPH_SIZES = (12, 15, 19, 24, 30)          # 粒子字符预先渲染的几档字号，缩放时取最近的一档
PARTICLE_COLORS = {"♥": PINK, "♪": PHONES.darker(130), "!": ACCENT, "✦": QColor(255, 190, 60)}

_FONTS, _TEXTS, _SPRITES, _WIDTHS, _PATHS = {}, {}, {}, {}, {}


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def ease_out_back(x):
    return 1 + 2.7 * (x - 1) ** 3 + 1.7 * (x - 1) ** 2


def approach(cur, target, rate, dt):
    """按时间平滑地靠近目标（数值或 QPointF）：rate 越大越快，和帧率无关。"""
    return cur + (target - cur) * (1 - math.exp(-rate * dt))


def settle(cur, target, rate, dt):
    """同 approach，但足够接近时直接停在目标上：动画结束得干脆，静止的部分也就能用缓存。"""
    v = approach(cur, target, rate, dt)
    return target if abs(target - v) < 0.2 else v


def font(px, bold=True, spacing=0.0):
    """同样的字体只创建一次。"""
    key = (px, bold, spacing)
    f = _FONTS.get(key)
    if f is None:
        f = _FONTS[key] = QFont()
        f.setPixelSize(px)
        f.setBold(bold)
        if spacing:
            f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    return f


def text_width(text, f):
    key = (text, id(f))
    w = _WIDTHS.get(key)
    if w is None:
        if len(_WIDTHS) > 500:
            _WIDTHS.clear()
        w = _WIDTHS[key] = QFontMetricsF(f).horizontalAdvance(text)
    return w


def draw_text(p, rect, align, text, f, color):
    """在 rect 里画一行文字（水平按 align 对齐，垂直居中）。排好版的文字会缓存起来，重复绘制时很快。"""
    key = (text, id(f))
    st = _TEXTS.get(key)
    if st is None:
        if len(_TEXTS) > 500:
            _TEXTS.clear()
        st = _TEXTS[key] = QStaticText(text)
        st.setTextFormat(Qt.PlainText)
        st.prepare(QTransform(), f)
    size = st.size()
    if align & Qt.AlignRight:
        x = rect.right() - size.width()
    elif align & Qt.AlignHCenter:
        x = rect.center().x() - size.width() / 2
    else:
        x = rect.left()
    p.setFont(f)
    p.setPen(color)
    p.drawStaticText(QPointF(x, rect.center().y() - size.height() / 2), st)


def render(rect, scale, draw, offset=QPointF()):
    """把 draw(p) 在 rect 范围里画出的内容渲染成位图：scale 是每个逻辑像素对应的位图像素数，
    offset 是位图像素里的亚像素偏移（让贴到屏幕上的结果和直接画的完全一致）。"""
    pm = QPixmap(max(1, math.ceil(rect.width() * scale + offset.x())), max(1, math.ceil(rect.height() * scale + offset.y())))
    pm.fill(Qt.transparent)
    q = QPainter(pm)
    q.setRenderHint(QPainter.Antialiasing)
    q.translate(offset)
    q.scale(scale, scale)
    q.translate(-rect.topLeft())
    draw(q)
    q.end()
    return pm


def dream_cloud():
    cloud = QPainterPath()
    cloud.setFillRule(Qt.WindingFill)
    for dx, dy, r in ((-14, 3, 13), (0, -6, 16), (15, 1, 13), (1, 8, 13)):
        cloud.addEllipse(DREAM + QPointF(dx, dy), r, r)
    return cloud.simplified()


def dream_moon():
    moon = QPainterPath()
    moon.addEllipse(DREAM + QPointF(-6, 0), 9, 9)
    bite = QPainterPath()
    bite.addEllipse(DREAM + QPointF(-1, -3), 8, 8)
    return moon.subtracted(bite)


def cached_path(name, build):
    """固定形状的路径（梦境云朵、月亮）只算一次。"""
    path = _PATHS.get(name)
    if path is None:
        path = _PATHS[name] = build()
    return path


def outlined(p, path_or_line, fill, width, outline=3.5):
    """画带描边的粗线条（手臂、尾巴、发箍、吸管）。"""
    for color, w in ((INK, width + outline), (fill, width)):
        p.setPen(QPen(color, w, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        if isinstance(path_or_line, QPainterPath):
            p.drawPath(path_or_line)
        else:
            p.drawLine(*path_or_line)


class Paw:
    def __init__(self, home):
        self.pos, self.target = QPointF(home), QPointF(home)
        self.down_until = self.busy_until = 0.0


class Scene:
    def __init__(self, species="cat", now=0.0):
        self.species = species if species in SPECIES else "cat"
        self.now, self.t0 = now, now
        self.last_input = now
        self.last_key_t, self.last_key_at = -9.0, QPointF(KB.center())
        self.mouse_t = self.mouse_move_t = -9.0
        self.mouse_off = QPointF()
        self.keys_lit = {}  # 键位 -> 高亮截止时间
        self.held = {}      # 正在按住的键位 -> 字符气泡
        self.popups = []
        self.lpaw, self.rpaw = Paw(REST_L), Paw(REST_R)  # 观众左边的爪子管鼠标，右边的管键盘
        self.buttons, self.scroll_t = set(), -9.0
        self.eye, self.tilt = QPointF(), 0.0
        self.next_blink, self.blink_t = now + 2, -9.0
        self.next_twitch, self.twitch_t, self.twitch_side = now + 5, -9.0, 1
        self.bounce_t = -9.0
        self.talk_text, self.talk_until, self.mouth_until = "", 0.0, 0.0
        self.reminder = None  # 正在提醒的类型，点一下宠物确认
        self.particles, self.spawn_t = [], 0.0
        self.hover = self.near = self.sleeping = False
        self.phones, self.phones_shown, self.hp = False, False, 0.0  # hp: 耳机动画进度 0~1
        self.action, self.action_t, self.next_action = None, 0.0, now + 4
        self.said = self.forced = False
        self.pose, self.mug_angle = {}, 0.0
        self.mode = "work"
        self.glasses = 1.0    # 眼镜进度：0 摘下，1 戴好
        self.dozing = False   # 手动待机：睡着了，不理会键鼠
        self.drink, self.drink_prev, self.drink_t = "coffee", None, -9.0  # 桌上的饮料，换的时候有动画
        self.timers, self.timers_t = [], now  # 提醒队列：[(类型, 任务名, 剩余秒数, 总秒数)]，最快到点的在前
        self.rem_rows, self.row_y, self.rem_h = [], {}, 0.0  # 提醒卡片正在显示的行、每行的位置、卡片高度
        self.acked = (None, -9.0)  # 刚处理完的提醒，打个勾
        self.leaving = {}          # 刚完成、正在淡出的行：类型 -> (行, 开始时间, 原来的位置)
        self.hits = {}             # 卡片上能点的按钮：(动作, 类型) -> 窗口坐标里的区域
        self.cursor_win = QPointF(-99, -99)
        self.orbit = [0.0, 0.0]    # 系统监控里两个光点的角度（累加，转速随负载平滑变化）
        self.sys_on, self.sys, self.sys_t, self.sys_h = False, None, now, 0.0  # 系统监控：开关、(CPU%, 内存%)、读数时间、卡片高度
        self.cpu_disp = self.mem_disp = 0.0
        self.cpu_hist = []
        self.dream, self.dream_t, self.dream_len, self.mumble_at = None, 0.0, 6.0, None
        self.dream_since = now  # 这次睡着、开始做梦的时间
        self.bubble_t = now   # 鼻涕泡的周期起点
        self.show_chars = True
        self.dscale = None    # 设备缩放（窗口缩放 × 屏幕 DPR），用来渲染位图缓存；为空时直接矢量绘制（生成图标）
        self.rem_goal = 0.0   # 提醒卡片的目标高度
        self.rows_moving = False
        self.slots = {}       # 只缓存最新一张的位图：名字 -> (键, 位图)
        self.bubble_cache = (None, None)  # 说话气泡：(文字, 大小)
        self.talk_t = -9.0    # 这句话开始说的时间（气泡弹出动画）

    @property
    def look(self):
        return SPECIES[self.species]

    # ---------- 输入 ----------
    def wake(self, now):
        if self.sleeping and now - self.last_input > 3:
            self.particles.append(["!", HEAD.x() + 40, HEAD.y() - 50, now, 0])
        self.last_input = now

    def press_key(self, pos, label, now):
        """按下一个键。返回 False 表示这是按住不放时系统发来的自动重复。"""
        if pos in self.held:
            return False
        rect = KEY_RECTS[pos]
        c = rect.center()
        self.keys_lit[pos] = now + HOLD_TIMEOUT
        paw = self.lpaw if c.x() < KB.center().x() else self.rpaw
        paw.target, paw.down_until, paw.busy_until = QPointF(c), now + 0.1, now + 0.5
        self.last_key_t, self.last_key_at = now, c
        # 组合键：按住 Ctrl / Alt / Win / Shift 时再按别的键，显示成 Ctrl+C
        mods = [h for h in self.held.values() if h["label"] in MODIFIERS]
        names = sorted({h["label"] for h in mods}, key=MODIFIERS.index)
        if label not in MODIFIERS and names and not (len(label) == 1 and names == ["⇧"]):
            for h in mods:
                h["hidden"] = True
            label = "+".join(names + [label.upper() if len(label) == 1 else label])
        popup = dict(label=label, x=c.x(), y=rect.top(), down=now, up=None, hidden=False)
        self.held[pos] = popup
        if self.show_chars:
            self.popups = self.popups[-9:] + [popup]
        self.wake(now)
        return True

    def release_key(self, pos, now):
        popup = self.held.pop(pos, None)
        if popup:
            popup["up"] = now
        self.keys_lit[pos] = now + 0.1

    def use_mouse(self, now):
        self.mouse_t, self.lpaw.busy_until = now, 0
        self.wake(now)

    def mouse_button(self, name, pressed, now):
        (self.buttons.add if pressed else self.buttons.discard)(name)
        self.use_mouse(now)

    def scroll(self, now):
        self.scroll_t = now
        self.use_mouse(now)

    def mouse_moved(self, dx, dy, now):
        # 鼠标面向宠物，从观众看方向相反；碰到鼠标垫边缘就停住
        r = MOUSE_RANGE
        self.mouse_off = QPointF(clamp(self.mouse_off.x() - dx * MOUSE_GAIN, -r.x(), r.x()),
                                 clamp(self.mouse_off.y() - dy * MOUSE_GAIN, -r.y(), r.y()))
        self.mouse_move_t = now
        self.use_mouse(now)

    def say(self, text, now, duration=1.2):
        self.mumble(text, now, duration)
        self.mouth_until = now + 0.8

    def mumble(self, text, now, duration):
        """只显示气泡、不张嘴（睡着时的梦话）。同一句话还没说完时不重新弹出。"""
        if text != self.talk_text or now >= self.talk_until:
            self.talk_t = now
        self.talk_text, self.talk_until = text, now + duration

    def poke(self, now):
        if self.dozing:  # 睡得正香，只嘟囔一声
            self.mumble("Zzz…", now, 1.2)
            return
        self.say(random.choice(self.look["sounds"]), now)
        self.bounce_t = now
        self.wake(now)

    # ---------- 模式 ----------
    def init_mode(self, mode, dozing=False):
        """启动时直接设好模式，不播切换动画。"""
        self.mode, self.dozing = mode, dozing
        self.glasses = 1.0 if mode == "work" else 0.0
        self.drink, self.drink_prev = DRINKS[mode], None

    def set_mode(self, mode, now):
        if mode == self.mode:
            return
        line = MODE_LINES.get((self.mode, mode))
        if line and not self.reminder:
            self.say(line, now, 1.6)
            self.bounce_t = now
        if mode == "idle":
            self.clear_activity()
        self.mode = mode

    def clear_activity(self):
        """进入待机：松开所有按键、清掉字符气泡、停下手头的小动作。"""
        self.held.clear()
        self.popups, self.keys_lit = [], {}
        self.buttons.clear()
        self.last_key_t = self.mouse_t = -9.0
        for paw in (self.lpaw, self.rpaw):
            paw.busy_until = paw.down_until = 0
        self.action, self.pose, self.forced = None, {}, False

    def wake_up(self, now):
        """待机时被双击叫醒。"""
        self.dozing = False
        self.last_input = now
        self.bounce_t = now
        self.particles.append(["!", HEAD.x() + 40, HEAD.y() - 50, now, 0])
        self.start_action("stretch", now, forced=True)

    def remind(self, kind, text, action, now):
        """定时提醒：气泡一直显示，直到点一下宠物或超时。"""
        self.reminder = kind
        self.say(text, now, 45)
        self.start_action(action, now, forced=True)
        self.bounce_t = now
        self.particles.append(["!", HEAD.x() + 44, HEAD.y() - 46, now, 0])

    def ack(self, kind, text, now):
        self.acked = (kind, now)
        self.reminder = None
        self.say(text, now, 1.6)
        self.bounce_t = now
        for dx in (-24, 0, 24):
            self.particles.append(["♥", HEAD.x() + dx, HEAD.y() - 44, now, dx / 60])

    # ---------- 空闲小动作 ----------
    def action_pose(self, u):
        """当前小动作在第 u 秒的姿势：l / r 爪子目标，mug 拿着杯子，squint 眯眼，yawn 张嘴，look 眼神，say 说话。"""
        a, hx, hy = self.action, HEAD.x(), HEAD.y()
        handle = MUG + MUG_GRIP
        if a == "sip":  # 喝饮料：伸手 -> 端到嘴边 -> 喝 -> 放回去
            if u < 0.6:
                return dict(r=handle)
            if u < 3.0:
                lifted = 0.9 < u < 2.5
                sip = 1.2 < u < 2.4
                return dict(r=QPointF(hx + 23, hy + 28) if lifted else handle, mug=True, sip=sip, squint=sip,
                            say="哈~" if u > 2.4 else None)
            return dict(done=u > 3.4)
        if a == "wave":  # 挥手打招呼
            if u < 2.2:
                return dict(l=QPointF(48 + math.sin(u * 12) * 8, 94), squint=True, say="嗨~" if u > 0.4 else None)
            return dict(done=u > 2.6)
        if a == "stretch":  # 伸懒腰打哈欠
            if u < 2.4:
                return dict(l=QPointF(58, 50), r=QPointF(162, 50), squint=True, yawn=0.5 < u < 2.0)
            return dict(done=u > 2.8)
        if a == "look":  # 左右张望
            if u < 2.6:
                return dict(look=QPointF(-300 if u < 1.3 else 520, 90))
            return dict(done=u > 2.8)
        if a == "rub":  # 揉脸
            if u < 2.2:
                return dict(r=QPointF(hx + 30, hy + 18 + math.sin(u * 14) * 4), squint=u > 0.4)
            return dict(done=u > 2.5)
        return dict(done=True)

    def start_action(self, name, now, forced=False):
        self.action, self.action_t, self.said, self.forced = name, now, False, forced

    def update_action(self, now):
        idle = now - self.last_input > IDLE_AFTER and not self.sleeping and not self.hover
        if not idle and not self.forced:
            self.action, self.pose = None, {}
            self.next_action = max(self.next_action, now + 1)
            return
        if self.action is None:
            if now < self.next_action:
                return
            self.start_action(random.choice(["sip", "sip", "wave", "stretch", "look", "rub"]), now)
        self.pose = self.action_pose(now - self.action_t)
        if self.pose.get("say") and not self.said and not self.reminder:
            self.say(self.pose["say"], now, 0.9)
            self.said = True
        if self.pose.get("done"):
            self.action, self.pose, self.forced = None, {}, False
            self.next_action = now + random.uniform(5, 12)

    # ---------- 每帧更新 ----------
    def step(self, now, cursor):
        """cursor: 光标在窗口坐标系（未缩放）中的位置"""
        dt = clamp(now - self.now, 0, 0.1)
        self.now = now
        self.cursor_win = QPointF(cursor)
        cursor = cursor - QPointF(SIDE, 0)
        dx, dy = cursor.x() - HEAD.x(), cursor.y() - HEAD.y()
        self.hover = (dx / 54) ** 2 + (dy / 44) ** 2 < 1
        self.near = math.hypot(dx, dy) < 150
        sleepy = self.mode == "idle" or now - self.last_input > SLEEP_AFTER
        self.sleeping = self.dozing or (sleepy and not self.hover)
        self.update_action(now)
        pose = self.pose

        # 眼镜：进入工作模式时戴上，离开时摘下
        self.glasses = clamp(self.glasses + (dt if self.mode == "work" else -dt) / 0.8, 0, 1)

        if self.reminder and now > self.talk_until:
            self.reminder = None
        if self.reminder and now - self.bounce_t > 4:  # 提醒期间时不时跳一下引起注意
            self.bounce_t = now

        if self.phones != self.phones_shown:
            self.particles.append(["♪" if self.phones else "?", HEAD.x() + 50, HEAD.y() - 34, now, 0.4])
            self.phones_shown = self.phones
        self.hp = clamp(self.hp + (dt if self.phones else -dt) / 0.7, 0, 1)

        # 眼神：打字时看键盘，做小动作时按动作来，否则看光标
        typing = now - self.last_key_t < 0.8
        look = self.last_key_at if typing else pose.get("look", cursor)
        lx, ly = look.x() - HEAD.x(), look.y() - HEAD.y() - 2
        dist = math.hypot(lx, ly) or 1
        k = min(1, dist / 80) / dist
        self.eye = approach(self.eye, QPointF(lx * k * 5, ly * k * 4), 12, dt)
        tilt = 4 if self.sleeping else 0 if typing else clamp(lx / 30, -1, 1) * 6
        self.tilt = approach(self.tilt, tilt, 4, dt)

        if now > self.next_blink:
            self.blink_t, self.next_blink = now, now + random.uniform(2, 6)
        if now > self.next_twitch:
            self.twitch_t, self.twitch_side, self.next_twitch = now, random.choice((-1, 1)), now + random.uniform(4, 10)

        # 鼠标停下一会儿后慢慢回到鼠标垫中间
        if now - self.mouse_move_t > 1:
            self.mouse_off *= math.exp(-2 * dt)

        # 手：哪个设备在用就放在哪个设备上，都不用就空出来
        keys = now - self.last_key_t < HANDS_OFF or bool(self.held)
        mouse = bool(self.buttons) or now - self.mouse_t < HANDS_OFF
        mouse_home = MOUSE + self.mouse_off + QPointF(0, -6)
        home_l = mouse_home if mouse and self.mouse_t >= self.last_key_t else HOME_L if keys else pose.get("l", REST_L)
        home_r = HOME_R if keys else pose.get("r", REST_R)
        if 0 < self.glasses < 1 and not keys:  # 抬手推眼镜
            home_r = QPointF(HEAD.x() + 27, HEAD.y() + 6 - (1 - ease_out_back(self.glasses)) * 20)
        for paw, home in ((self.lpaw, home_l), (self.rpaw, home_r)):
            if now > paw.busy_until:
                paw.target = QPointF(home)
            paw.pos = approach(paw.pos, paw.target, 19 if keys or mouse else 8, dt)
        tilt_cup = pose.get("sip") and self.drink != "cola"  # 可乐用吸管喝，不用倾斜
        self.mug_angle = approach(self.mug_angle, -28 if tilt_cup else 0, 5, dt)

        # 长时间收不到松开事件的键当作已松开
        for pos, popup in list(self.held.items()):
            if now - popup["down"] > HOLD_TIMEOUT:
                self.release_key(pos, now)

        # 小粒子：摸头冒爱心，睡觉冒 z，戴耳机冒音符
        if now - self.spawn_t > 0.7:
            self.spawn_t = now
            if self.hover and not self.dozing:
                self.particles.append(["♥", HEAD.x() + random.uniform(-30, 30), HEAD.y() - 45, now, random.uniform(-0.3, 0.3)])
            elif self.sleeping and random.random() < 0.6:
                if self.mode == "idle":  # 右上角是梦境气泡，z 从左边冒
                    self.particles.append(["z", HEAD.x() - 44, HEAD.y() - 40, now, -0.6])
                else:
                    self.particles.append(["z", HEAD.x() + 40, HEAD.y() - 40, now, 0.6])
            elif self.phones and random.random() < (0.5 if self.mode == "play" else 0.3):
                self.particles.append(["♪", HEAD.x() + random.choice((-58, 58)), HEAD.y() - 10, now, random.uniform(-0.4, 0.4)])

        # 待机做梦：每个梦做 5~8 秒，随机换下一个，有时说梦话
        if self.mode == "idle" and self.sleeping:
            if self.dream is None:
                self.dream_since = now
            if self.dream is None or now - self.dream_t > self.dream_len:
                self.dream = random.choice([d for d in DREAMS if d != self.dream])
                self.dream_t, self.dream_len = now, random.uniform(5, 8)
                self.mumble_at = now + random.uniform(1.5, 3) if random.random() < 0.5 else None
            if self.mumble_at and now > self.mumble_at and now > self.talk_until:
                self.mumble(random.choice(DREAMS[self.dream]), now, 1.8)
                self.mumble_at = None
        else:
            self.dream = None
            self.bubble_t = now

        # 换模式时换饮料：旧的缩下去，新的弹出来
        if DRINKS[self.mode] != self.drink:
            self.drink_prev, self.drink, self.drink_t = self.drink, DRINKS[self.mode], now
            for dx in (-12, 0, 12):
                self.particles.append(["✦", MUG.x() + dx - 4, MUG.y() - 16, now, dx / 40])

        # 两侧卡片：高度平滑展开 / 收起；提醒顺序变化时，行滑到新位置
        # 提醒在任何模式下都显示；刚完成的行在原位置打勾淡出，其余的行再滑上来
        self.leaving = {k: v for k, v in self.leaving.items() if now - v[1] < 0.8}
        rows = list(self.timers[:3])
        for row, _, idx in sorted(self.leaving.values(), key=lambda v: v[2]):
            rows.insert(min(idx, len(rows)), row)
        if rows:
            self.rem_rows = rows
        heights = [RING_ROW if row[4] and row[0] not in self.leaving else REM_ROW for row in self.rem_rows]
        self.rem_goal = 18 + sum(heights) + 6 if rows else 0
        self.rem_h = settle(self.rem_h, self.rem_goal, 7, dt)
        y, self.rows_moving = 0, False
        for row, rh in zip(self.rem_rows, heights):
            cur = self.row_y.get(row[0])
            self.row_y[row[0]] = y if cur is None or self.rem_h < 2 else settle(cur, y, 7, dt)
            self.rows_moving = self.rows_moving or self.row_y[row[0]] != y
            y += rh
        self.sys_h = settle(self.sys_h, SYS_H if self.sys_on else 0, 6.5, dt)

        # 系统监控：数值平滑过渡（第一次读数时两个仪表从 0 扫上去）；CPU 很高时宠物冒汗
        if self.sys and self.sys_on:
            self.cpu_disp = approach(self.cpu_disp, self.sys[0], 3, dt)
            self.mem_disp = approach(self.mem_disp, self.sys[1], 3, dt)
            for i, val in enumerate((self.cpu_disp, self.mem_disp)):  # 光点慢慢转，负载越高稍快一点
                self.orbit[i] = (self.orbit[i] + dt * (0.5 + val * 0.012)) % (2 * math.pi)
            if self.cpu_disp > 85 and not self.sleeping and random.random() < 0.6 * dt:
                self.particles.append(["drop", HEAD.x() + random.choice((-36, 36)), HEAD.y() - 20, now, 0])
        self.particles = [p for p in self.particles if now - p[3] < 1.6]
        self.popups = [p for p in self.popups if p["up"] is None or now - p["up"] < 0.6]

    def lively(self):
        """现在有没有快速的动作（打字、动画、过渡）。没有时窗口降到 30 帧，省电。"""
        now = self.now
        ringing = any(row[4] or row[2] - (now - self.timers_t) < 11 for row in self.timers[:3])  # 闹铃摇晃、最后 10 秒抖动
        return bool(now - self.last_input < 2 or self.action or self.particles or self.popups or self.hover
                    or self.leaving or ringing or now - self.bounce_t < 1 or now - self.drink_t < 1
                    or 0 < self.hp < 1 or 0 < self.glasses < 1 or now - self.acked[1] < 1.5 or now - self.talk_t < 0.3
                    or 0 < self.talk_until - now < 0.2 or now - self.dream_since < 0.7 or self.rows_moving
                    or self.rem_h != self.rem_goal or self.sys_h != (SYS_H if self.sys_on else 0))

    def set_timers(self, items, now):
        """提醒队列的最新状态：[(类型, 任务名, 剩余秒数, 总秒数, 是否在响)]。"""
        old = {row[0]: (i, row) for i, row in enumerate(self.timers[:3])}
        kinds = {row[0] for row in items}
        for kind, (i, row) in old.items():
            if kind not in kinds and kind not in self.leaving:  # 这项提醒刚被完成 / 关闭
                self.leaving[kind] = (row[:4] + (False,), now, i)
        for kind in kinds:
            self.leaving.pop(kind, None)
        self.timers, self.timers_t = items, now

    def push_sys(self, cpu, mem):
        """系统监控的新读数（每秒一次）。"""
        self.sys, self.sys_t = (cpu, mem), self.now
        self.cpu_hist = (self.cpu_hist + [cpu])[-24:]

    # ---------- 绘制 ----------
    def blit(self, p, key, rect, draw, smooth=False, at=None, slot=None):
        """很少变化的部分：第一次用 draw(p) 渲染成位图缓存起来，之后直接贴图。
        rect 是 draw 画的范围，at 是贴到哪里（默认原位）。
        普通的贴图对齐到设备像素，亚像素偏移直接画进位图，和矢量绘制的结果一模一样；
        smooth 用于旋转、缩放着贴的图（两倍超采样 + 平滑插值）。
        slot 不为空时只缓存最新的一张（内容经常变的，比如倒计时那一行）。"""
        pos = rect.topLeft() if at is None else at + rect.topLeft()
        dscale = self.dscale
        t = p.transform()
        if not smooth and (t.m12() or t.m21() or abs(t.m11() - t.m22()) > 1e-6):
            smooth = True
        if not dscale:  # 生成图标时没有屏幕缩放信息，直接画
            p.save()
            p.translate(pos - rect.topLeft())
            draw(p)
            p.restore()
            return
        dpr = p.device().devicePixelRatioF()
        if smooth:
            scale, offset, dest = dscale * 2, QPointF(), None
        else:
            scale = t.m11() * dpr  # 当前坐标系里一个单位是多少设备像素
            dev = t.map(pos) * dpr
            ix, iy = math.floor(dev.x()), math.floor(dev.y())
            fx, fy = round((dev.x() - ix) * 4) / 4, round((dev.y() - iy) * 4) / 4
            offset, dest = QPointF(fx, fy), QPointF(ix, iy)
        full_key = (key, rect.x(), rect.y(), rect.width(), rect.height(), round(scale, 4), offset.x(), offset.y())
        if slot is not None:
            cached = self.slots.get(slot)
            pm = cached[1] if cached and cached[0] == full_key else None
        else:
            pm = _SPRITES.get(full_key)
        if pm is None:
            pm = render(rect, scale, draw, offset)
            if slot is not None:
                self.slots[slot] = (full_key, pm)
            else:
                if len(_SPRITES) > 400:
                    _SPRITES.clear()
                _SPRITES[full_key] = pm
        p.save()
        if smooth:
            pm.setDevicePixelRatio(scale)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawPixmap(pos, pm)
        else:
            pm.setDevicePixelRatio(dpr)
            p.resetTransform()
            p.drawPixmap(dest / dpr, pm)
        p.restore()

    def paint(self, p):
        self.hits = {}
        self.draw_reminders(p, self.now - self.t0)
        self.draw_sysmon(p, self.now - self.t0)
        p.save()
        p.translate(SIDE, 0)
        self.paint_pet(p)
        p.restore()

    def paint_pet(self, p):
        now = self.now
        t = now - self.t0
        b = now - self.bounce_t
        lift = -abs(math.sin(b * 12)) * 10 * math.exp(-b * 4) if b < 0.8 else 0
        breath = math.sin(t * (1.2 if self.sleeping else 2)) * 0.8

        p.save()
        p.translate(0, lift)
        self.draw_tail(p, t)
        self.draw_body(p, breath)
        p.save()
        p.translate(NECK)
        p.rotate(self.tilt)
        p.translate(-NECK + QPointF(0, breath + (4 if self.sleeping else 0)))
        self.draw_head(p, t)
        p.restore()
        p.restore()

        holding = bool(self.pose.get("mug"))
        self.draw_desk(p, t, holding)
        on_mouse = (self.lpaw.pos - (MOUSE + self.mouse_off)).manhattanLength() < 12
        self.draw_arm(p, SHOULDER_L + QPointF(0, lift), self.lpaw, on_mouse and bool(self.buttons))
        self.draw_arm(p, SHOULDER_R + QPointF(0, lift), self.rpaw, False, holding)
        self.draw_dream(p, t)
        self.draw_effects(p)

    def draw_tail(self, p, t):
        speed, amp = (0.8, 3) if self.sleeping else (10, 10) if self.hover else (2, 8)
        if self.mode == "play":
            speed *= 1.6
        s = math.sin(t * speed) * amp
        if self.species == "cat":
            path = QPainterPath(QPointF(60, 156))
            path.cubicTo(24, 156, 20 - s * 0.3, 130, 34 - s, 104)
            outlined(p, path, WHITE, 8, 5)
        elif self.species == "dog":
            p.save()
            p.translate(62, 146)
            p.rotate(s * (2.5 if self.hover else 1.5))
            path = QPainterPath(QPointF(0, 0))
            path.quadTo(-16, -2, -20, -20)
            outlined(p, path, self.look["fur"], 8, 5)
            p.restore()

    def draw_body(self, p, breath):
        p.setPen(QPen(INK, 2.5))
        p.setBrush(self.look["fur"])
        p.drawEllipse(QPointF(110, 152 + breath * 0.5), 62, 32)
        if self.species == "penguin":
            p.setPen(Qt.NoPen)
            p.setBrush(WHITE)
            p.drawEllipse(QPointF(110, 160 + breath * 0.5), 44, 28)

    def draw_head(self, p, t):
        now, hx, hy = self.now, HEAD.x(), HEAD.y()
        sp, look = self.species, self.look
        penguin = sp == "penguin"
        twitch = 1 - min(1, (now - self.twitch_t) / 0.25)
        wearing = 0 < self.hp < 1  # 正在戴 / 摘耳机
        squint = (self.hover and not self.dozing) or wearing or 0 < self.glasses < 1 or self.pose.get("squint")
        mouth_open = now < self.mouth_until or self.pose.get("yawn")

        if sp == "cat":
            for side in (-1, 1):
                p.save()
                p.translate(hx + side * 30, hy - 22)
                up = 12 if wearing else 8 if self.sleeping else -6 if self.near else 0
                p.rotate(side * (up + (12 * twitch if side == self.twitch_side else 0)))
                ear = QPainterPath(QPointF(-14 * side, 6))
                ear.quadTo(-4 * side, -36, 6 * side, -38)
                ear.quadTo(14 * side, -24, 19 * side, 10)
                p.setPen(QPen(INK, 2.5))
                p.setBrush(WHITE)
                p.drawPath(ear)
                inner = QPainterPath(QPointF(-7 * side, 2))
                inner.quadTo(-1 * side, -26, 6 * side, -28)
                inner.quadTo(11 * side, -16, 13 * side, 4)
                p.setPen(Qt.NoPen)
                p.setBrush(PINK)
                p.drawPath(inner)
                p.restore()

        if penguin:  # 红围巾垂下来的一角，画在头后面
            p.save()
            p.translate(hx + 22, hy + 40)
            p.rotate(-12 + math.sin(t * 2) * 3)
            p.setPen(QPen(INK, 2.2))
            p.setBrush(look["scarf"])
            p.drawRoundedRect(QRectF(-6, -4, 13, 24), 5, 5)
            p.restore()

        p.setPen(QPen(INK, 2.5))
        p.setBrush(look["fur"])
        p.drawEllipse(HEAD, 52, 42)
        p.setPen(Qt.NoPen)
        if sp == "dog":
            p.setBrush(look["patch"])
            p.drawEllipse(QPointF(hx + 20, hy + 1), 12, 11)

        if not penguin:
            blush = QColor(PINK)
            blush.setAlpha(210 if self.hover else 110)
            p.setBrush(blush)
            for side in (-1, 1):
                p.drawEllipse(QPointF(hx + side * 31, hy + 14), 7, 4)

        # 眼睛（企鹅是黑脸上两只挨着的白色大眼睛）
        blink = now - self.blink_t
        open_ = abs(blink - 0.08) / 0.08 if blink < 0.16 else 1
        for side in (-1, 1):
            ex, ey = (hx + side * 11, hy - 7) if penguin else (hx + side * 20, hy + 2)
            lid = WHITE if penguin else INK
            if self.sleeping or squint:
                path = QPainterPath(QPointF(ex - 6, ey + (0 if self.sleeping else 2)))
                path.quadTo(ex, ey + (5 if self.sleeping else -6), ex + 6, ey + (0 if self.sleeping else 2))
                p.setPen(QPen(lid, 2.5, Qt.SolidLine, Qt.RoundCap))
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)
                continue
            big = 1.2 if self.near else 1
            p.setPen(Qt.NoPen)
            if penguin:
                p.setBrush(WHITE)
                p.drawEllipse(QPointF(ex, ey), 9.5, max(0.8, 12.5 * open_))
                c = QPointF(ex - side * 1.5, ey + 1) + self.eye * 0.8
                p.setBrush(look["fur"])
                p.drawEllipse(c, 4.2 * big, max(0.5, 5.5 * big * open_))
            else:
                c = QPointF(ex, ey) + self.eye
                p.setBrush(INK)
                p.drawEllipse(c, 5 * big, max(0.8, 6.5 * big * open_))
            if open_ > 0.5:
                p.setBrush(WHITE)
                p.drawEllipse(c + QPointF(-1.6, -2.4), 1.6 * big, 1.6 * big)

        if self.glasses > 0:
            self.draw_glasses(p, hx, hy)

        if penguin:
            self.draw_beak(p, hx, hy, mouth_open)
            p.setPen(QPen(INK, 2.2))
            p.setBrush(look["scarf"])
            p.drawRoundedRect(QRectF(hx - 40, hy + 29, 80, 14), 7, 7)
        else:
            self.draw_snout(p, hx, hy, mouth_open)
        if self.sleeping:
            self.draw_snot(p, hx, hy)

        if sp == "dog":  # 耷拉的耳朵画在脸前面
            for side in (-1, 1):
                p.save()
                p.translate(hx + side * 34, hy - 34)
                flap = 10 if wearing else -4 if self.sleeping else 6 + 4 * math.sin(t * 10) if self.hover else 4 if self.near else 0
                p.rotate(-side * (flap + (8 * twitch if side == self.twitch_side else 0)))
                ear = QPainterPath(QPointF(-8 * side, -2))
                ear.cubicTo(-6 * side, 28, 8 * side, 48, 20 * side, 44)
                ear.cubicTo(30 * side, 40, 24 * side, 4, 12 * side, -6)
                ear.quadTo(2 * side, -10, -8 * side, -2)
                p.setPen(QPen(INK, 2.5))
                p.setBrush(look["ear"])
                p.drawPath(ear)
                p.restore()

        self.draw_phones(p, hx, hy)

    def draw_glasses(self, p, hx, hy):
        """工作模式戴的圆框眼镜；戴 / 摘时从额头滑下来 / 滑上去。"""
        g = self.glasses
        p.save()
        p.setOpacity(min(1, g * 2.5))
        p.translate(0, -(1 - ease_out_back(g)) * 20)
        self.blit(p, ("glasses", self.species), GLASSES_AREA, lambda q: self._glasses(q, hx, hy), smooth=True)
        p.restore()

    def _glasses(self, p, hx, hy):
        p.setPen(QPen(self.look.get("glasses", INK), 2, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(LENS)
        if self.species == "penguin":
            for side in (-1, 1):
                p.drawEllipse(QPointF(hx + side * 11.5, hy - 7), 11, 14)
                p.drawLine(QPointF(hx + side * 22.5, hy - 9), QPointF(hx + side * 36, hy - 12))
            return
        for side in (-1, 1):
            p.drawEllipse(QPointF(hx + side * 20, hy + 2), 10.5, 9.5)
            p.drawLine(QPointF(hx + side * 30.5, hy), QPointF(hx + side * 41, hy - 3))
        p.setBrush(Qt.NoBrush)
        bridge = QPainterPath(QPointF(hx - 9.5, hy + 1))
        bridge.quadTo(hx, hy - 4, hx + 9.5, hy + 1)
        p.drawPath(bridge)

    def draw_snout(self, p, hx, hy, mouth_open):
        dog = self.species == "dog"
        p.setPen(Qt.NoPen)
        if dog:
            p.setBrush(INK)
            p.drawEllipse(QPointF(hx, hy + 10), 5.5, 4)
        else:
            p.setBrush(PINK)
            nose = QPainterPath(QPointF(hx - 3.5, hy + 10))
            nose.lineTo(hx + 3.5, hy + 10)
            nose.lineTo(hx, hy + 13.5)
            nose.closeSubpath()
            p.drawPath(nose)
        p.setPen(QPen(INK, 1.8, Qt.SolidLine, Qt.RoundCap))
        if mouth_open:
            p.setBrush(PINK)
            p.drawEllipse(QPointF(hx, hy + 19), 4, 4)
        else:
            if dog and self.hover and not self.sleeping:  # 吐舌头
                p.setBrush(PINK)
                p.drawRoundedRect(QRectF(hx - 3.5, hy + 14, 7, 9), 3.5, 3.5)
            p.setBrush(Qt.NoBrush)
            mouth = QPainterPath(QPointF(hx - 6, hy + 15))
            mouth.quadTo(hx - 3, hy + 19, hx, hy + 14)
            mouth.quadTo(hx + 3, hy + 19, hx + 6, hy + 15)
            p.drawPath(mouth)
        if not dog:
            p.setPen(QPen(INK, 1.3, Qt.SolidLine, Qt.RoundCap))
            for side in (-1, 1):
                p.drawLine(QPointF(hx + side * 42, hy + 6), QPointF(hx + side * 54, hy + 4))
                p.drawLine(QPointF(hx + side * 42, hy + 11), QPointF(hx + side * 54, hy + 12))

    def draw_beak(self, p, hx, hy, mouth_open):
        """宽扁的黄嘴巴，说话时上下分开。"""
        p.setPen(QPen(INK, 1.8))
        p.setBrush(self.look["beak"])
        if mouth_open:
            p.drawEllipse(QPointF(hx, hy + 20), 16, 5)
            p.setBrush(QColor(200, 50, 60))
            p.drawEllipse(QPointF(hx, hy + 15), 13, 5)
            p.setBrush(self.look["beak"])
            p.drawEllipse(QPointF(hx, hy + 9), 23, 6)
        else:
            p.drawEllipse(QPointF(hx, hy + 12), 23, 8)
            p.setBrush(Qt.NoBrush)
            mouth = QPainterPath(QPointF(hx - 20, hy + 11))
            mouth.quadTo(hx, hy + 16, hx + 20, hy + 11)
            p.drawPath(mouth)

    def draw_phones(self, p, hx, hy):
        """耳机：戴上时从头顶落下带一点回弹，摘下时往上飘走淡出。戴好以后直接贴缓存的位图。"""
        if self.hp <= 0:
            return
        if self.hp >= 1:
            self.blit(p, "phones", PHONES_AREA, lambda q: self._phones(q, hx, hy, 0), smooth=True)
            return
        e = ease_out_back(self.hp)
        p.save()
        p.setOpacity(min(1, self.hp * 2.5))
        p.translate(0, -(1 - e) * 46)
        self._phones(p, hx, hy, (1 - e) * 10)
        p.restore()

    def _phones(self, p, hx, hy, spread):
        rect = QRectF(hx - 54 - spread, hy - 47, 108 + spread * 2, 96)
        band = QPainterPath()
        band.arcMoveTo(rect, 160)
        band.arcTo(rect, 160, -140)
        outlined(p, band, PHONES, 3.5, 3.2)
        cushion = QPainterPath()  # 头梁顶上的软垫，带一圈缝线
        cushion.arcMoveTo(rect, 122)
        cushion.arcTo(rect, 122, -64)
        outlined(p, cushion, CUSHION, 7, 3.2)
        stitch = QPen(QColor(240, 160, 180), 1.1, Qt.CustomDashLine, Qt.RoundCap)
        stitch.setDashPattern([0.1, 2.6])
        p.setPen(stitch)
        p.setBrush(Qt.NoBrush)
        p.drawPath(cushion)
        for side in (-1, 1):
            c = QPointF(hx + side * (54 + spread), hy + 4)
            p.setPen(QPen(INK, 1.8))
            p.setBrush(QColor(205, 236, 228))  # 连接头梁和耳罩的小滑块
            p.drawRoundedRect(QRectF(c.x() - side * 2 - 2.5, c.y() - 22, 5, 10), 2.5, 2.5)
            p.setPen(QPen(INK, 2))
            p.setBrush(EAR_PAD)  # 贴着脑袋那一侧露出粉色耳垫
            p.drawEllipse(c + QPointF(-side * 4, 0), 6.5, 12)
            p.setBrush(PHONES)
            p.drawEllipse(c + QPointF(side * 1.5, 0), 9, 13)
            self.draw_heart(p, c + QPointF(side * 1.5, 1.5), 0.3, QColor(255, 140, 170))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 170))
            p.drawEllipse(c + QPointF(side * 5, -6.5), 1.6, 2.6)

    @staticmethod
    def draw_heart(p, c, s, color):
        heart = QPainterPath(QPointF(0, 8))
        heart.cubicTo(-13, -1, -7, -11, 0, -4)
        heart.cubicTo(7, -11, 13, -1, 0, 8)
        p.save()
        p.translate(c)
        p.scale(s, s)
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawPath(heart)
        p.restore()

    @staticmethod
    def draw_desk_base(p):
        """桌子、键盘（所有键都没按下）、鼠标垫：不会变，缓存成一张位图。"""
        p.setPen(QPen(INK, 2.2))
        p.setBrush(DESK)
        p.drawRoundedRect(QRectF(6, 146, 208, 48), 9, 9)
        p.setBrush(WHITE)
        p.drawRoundedRect(KB.adjusted(-3, -3, 3, 3), 4, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(KEY)
        for rect in KEY_RECTS.values():
            p.drawRoundedRect(rect, 1.2, 1.2)
        p.setPen(QPen(INK, 1.8))
        p.setBrush(PAD_COLOR)
        p.drawRoundedRect(PAD, 6, 6)

    def draw_desk(self, p, t, holding):
        now = self.now
        self.blit(p, "desk", DESK_AREA, self.draw_desk_base)
        p.setPen(Qt.NoPen)
        p.setBrush(ACCENT)
        for name, until in self.keys_lit.items():  # 按下的键在上面盖一层高亮
            if until > now:
                p.drawRoundedRect(KEY_RECTS[name], 1.2, 1.2)

        # 鼠标：按键朝向观众这边，宠物的左键在观众右侧
        m = MOUSE + self.mouse_off
        rx, ry = MOUSE_RX, MOUSE_RY
        body = QPainterPath()
        body.addEllipse(m, rx, ry)
        p.save()
        p.setClipPath(body)
        p.setPen(Qt.NoPen)
        p.setBrush(WHITE)
        p.drawRect(body.boundingRect())
        p.setBrush(ACCENT)
        if "left" in self.buttons:
            p.drawRect(QRectF(m.x(), m.y() + 2, rx, ry))
        if "right" in self.buttons:
            p.drawRect(QRectF(m.x() - rx, m.y() + 2, rx, ry))
        p.restore()
        p.setPen(QPen(INK, 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(m.x() - rx, m.y() + 2), QPointF(m.x() + rx, m.y() + 2))
        p.drawLine(QPointF(m.x(), m.y() + 2), QPointF(m.x(), m.y() + ry))
        p.setPen(QPen(INK, 2.2))
        p.drawPath(body)
        p.setPen(Qt.NoPen)
        p.setBrush(ACCENT if now - self.scroll_t < 0.15 or "middle" in self.buttons else INK)
        p.drawRoundedRect(QRectF(m.x() - 1.5, m.y() + 3.5, 3, 5.5), 1.5, 1.5)

        if not holding:  # 换饮料：旧的缩下去，新的带回弹地弹出来
            u = self.now - self.drink_t
            if u < 0.25 and self.drink_prev:
                self.draw_drink_scaled(p, self.drink_prev, 1 - u / 0.25, t)
            else:
                k = clamp((u - 0.25) / 0.4, 0, 1)
                self.draw_drink_scaled(p, self.drink, ease_out_back(k) if k < 1 else 1, t)

    def draw_drink_scaled(self, p, kind, s, t):
        if s <= 0.01:
            return
        base = MUG + QPointF(0, 10)
        p.save()
        p.translate(base)
        p.scale(s, s)
        p.translate(-base)
        self.draw_drink(p, MUG, 0, kind, t if s > 0.98 else None, smooth=s != 1)
        p.restore()

    def draw_drink(self, p, c, angle, kind, t=None, smooth=True):
        """咖啡（工作）、可乐（娱乐）、牛奶（待机）。杯子本身缓存成位图；t 不为空时再画热气和可乐里的气泡。"""
        if t is not None and kind != "cola":
            x, y = c.x(), c.y()
            strength = 120 if kind == "coffee" else 70
            p.setBrush(Qt.NoBrush)
            for i, dx in enumerate((-4, 4)):
                phase = (t * 0.5 + i * 0.5) % 1
                y0, w = y - 16 - phase * 10, math.sin(t * 3 + i * 2)
                steam = QPainterPath(QPointF(x + dx, y0))
                steam.cubicTo(x + dx + 5 * w, y0 - 5, x + dx - 5 * w, y0 - 11, x + dx, y0 - 16)
                p.setPen(QPen(QColor(INK.red(), INK.green(), INK.blue(), int(strength * math.sin(phase * math.pi))),
                              1.8, Qt.SolidLine, Qt.RoundCap))
                p.drawPath(steam)
        p.save()
        p.translate(c)
        p.rotate(angle)
        self.blit(p, ("cup", kind), CUP_AREA, lambda q: self.draw_cup(q, kind), smooth or angle != 0)
        if kind == "cola" and t is not None:  # 往上冒的气泡
            p.setPen(Qt.NoPen)
            for i in range(3):
                k = (t * 0.7 + i / 3) % 1
                p.setBrush(QColor(255, 255, 255, int(200 * (1 - k))))
                p.drawEllipse(QPointF(-3 + i * 3 + math.sin(t * 4 + i) * 0.8, 8 - k * 16), 0.9, 0.9)
        p.restore()

    @staticmethod
    def draw_cup(p, kind):
        """杯子本体（以杯子中心为原点）。"""
        if kind == "cola":
            outlined(p, (QPointF(2, -6), QPointF(-6, -25)), QColor(235, 85, 85), 2.2, 2.4)
            glass = QPainterPath(QPointF(-9, -14))
            glass.lineTo(9, -14)
            glass.lineTo(7, 10)
            glass.lineTo(-7, 10)
            glass.closeSubpath()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(225, 240, 255, 170))
            p.drawPath(glass)
            p.save()
            p.setClipPath(glass)
            p.setBrush(COLA)
            p.drawRect(QRectF(-10, -9, 20, 20))
            p.setBrush(QColor(235, 200, 160))
            p.drawRect(QRectF(-10, -9.5, 20, 2))
            p.setPen(QPen(QColor(255, 255, 255, 220), 1))
            p.setBrush(QColor(220, 240, 255, 200))
            p.drawRoundedRect(QRectF(-6, -8, 6, 6), 1.5, 1.5)
            p.drawRoundedRect(QRectF(1, -6, 5.5, 5.5), 1.5, 1.5)
            p.restore()
            p.setPen(QPen(INK, 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(glass)
            p.setPen(QPen(QColor(255, 255, 255, 170), 1.4, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(-6, -11), QPointF(-4.8, 6))
            return
        milk = kind == "milk"
        p.setPen(QPen(INK, 2.2))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(5, -8, 11, 12), -90 * 16, 180 * 16)
        body = QRectF(-10, -12, 20, 22)
        p.setBrush(WHITE if milk else CUP)
        p.drawRoundedRect(body, 4, 4)
        if milk:  # 奶牛斑点杯
            clip = QPainterPath()
            clip.addRoundedRect(body, 4, 4)
            p.save()
            p.setClipPath(clip)
            p.setPen(Qt.NoPen)
            p.setBrush(INK)
            for x, y, rx, ry in ((-6, -2, 4, 3), (5, 5, 3.2, 2.6), (-3, 8, 2.5, 2)):
                p.drawEllipse(QPointF(x, y), rx, ry)
            p.restore()
            p.setPen(QPen(INK, 2.2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(body, 4, 4)
        else:  # 杯身印上 COFFEE，一眼就能认出来
            p.save()
            p.translate(0, -1)
            p.scale(0.78, 0.9)
            p.setFont(font(5))
            p.setPen(COFFEE.darker(115))
            p.drawText(QRectF(-14, -5, 28, 10), Qt.AlignCenter, "COFFEE")
            p.restore()
            p.setPen(QPen(INK, 2.2))
        p.setBrush(MILK if milk else COFFEE)
        p.drawEllipse(QPointF(0, -12), 10, 3.5)

    def draw_arm(self, p, shoulder, paw, pressed, holding=False):
        now = self.now
        at = QPointF(paw.pos)
        down = now < paw.down_until or pressed
        if down:
            at += QPointF(0, 1.5)
        elif now < paw.busy_until:
            at += QPointF(0, -3)
        fur = self.look["fur"]
        outlined(p, (shoulder, at), fur, 9.5, 4.5)
        if holding:
            self.draw_drink(p, at - MUG_GRIP, self.mug_angle, self.drink)
        p.setPen(QPen(INK, 2))
        p.setBrush(fur)
        p.drawEllipse(at, 7.5, 6.5 * (0.8 if down else 1))

    def draw_effects(self, p):
        now = self.now
        for text, x, y, born, vx in self.particles:
            age = now - born
            p.setOpacity(max(0, 1 - age / 1.6))
            if text == "drop":  # 汗滴：顺着脸往下滑
                at = QPointF(x, y + age * 12)
                drop = QPainterPath(at + QPointF(0, -6))
                drop.cubicTo(at + QPointF(5, 0), at + QPointF(4, 5), at + QPointF(0, 5))
                drop.cubicTo(at + QPointF(-4, 5), at + QPointF(-5, 0), at + QPointF(0, -6))
                p.setPen(QPen(QColor(80, 150, 220), 1.4))
                p.setBrush(QColor(170, 215, 255))
                p.drawPath(drop)
                continue
            self.draw_glyph(p, text, QPointF(x + vx * age * 20, y - age * 22), 12 + age * (8 if text == "z" else 3))

        # 按键气泡：点按时飘走，长按时停在键上方直到松开
        f = font(11)
        for pp in self.popups:
            if pp["hidden"]:
                continue
            gone = now - pp["up"] if pp["up"] is not None else 0
            held_for = (pp["up"] if pp["up"] is not None else now) - pp["down"]
            rise = min(held_for, 0.12) + gone
            p.setOpacity(clamp(1 - gone / 0.6, 0, 1))
            w = max(14, text_width(pp["label"], f) + 8)
            box = QRectF(0, 0, w, 15)
            box.moveCenter(QPointF(clamp(pp["x"], w / 2 + 2, PET_W - w / 2 - 2), pp["y"] - 10 - rise * 24))
            holding = pp["up"] is None and held_for > HOLD_AFTER
            self.blit(p, ("key", pp["label"], holding), QRectF(-1, -1, w + 2, 17),
                      lambda q, label=pp["label"], w=w, holding=holding: self.draw_key_bubble(q, label, w, holding),
                      at=box.topLeft())
        p.setOpacity(1)

        # 说话 / 提醒气泡：在宠物头顶居中，不压住左右两栏；出现时轻轻弹一下，消失时淡出
        if now < self.talk_until:
            text, warn = self.talk_text, bool(self.reminder)
            f = font(11 if "\n" in text else 12)
            if self.bubble_cache[0] != text:  # 气泡大小只在换话时量一次
                r = QFontMetricsF(f).boundingRect(QRectF(0, 0, 196, 200), Qt.TextWordWrap, text)
                self.bubble_cache = (text, QSizeF(max(40, math.ceil(r.width()) + 16), math.ceil(r.height()) + 8))
            size = self.bubble_cache[1]
            box = QRectF(QPointF(), size)
            box.moveCenter(QPointF(HEAD.x(), 0))
            box.moveTop(max(2, 44 - box.height()))
            if self.dream:  # 梦话放在左边，避开右上角的梦境气泡
                box.moveLeft(4)
            pop = clamp((now - self.talk_t) / 0.18, 0, 1)
            p.save()
            p.setOpacity(clamp((self.talk_until - now) / 0.15, 0, 1) * clamp(pop * 3, 0, 1))
            if pop < 1:  # 从气泡底边中间弹出来
                anchor = QPointF(box.center().x(), box.bottom())
                s = 0.6 + 0.4 * ease_out_back(pop)
                p.translate(anchor)
                p.scale(s, s)
                p.translate(-anchor)
            self.blit(p, ("talk", text, warn), QRectF(-1, -1, size.width() + 2, size.height() + 2),
                      lambda q: self.draw_talk_bubble(q, QRectF(QPointF(), size), text, f, warn),
                      at=box.topLeft(), smooth=pop < 1)
            p.restore()

    def draw_glyph(self, p, ch, pos, size):
        """粒子字符（♥ ♪ z …）：按最接近的一档字号缓存成位图，再连续缩放到 size，放大时不会一格一格地跳。"""
        base = next((b for b in GLYPH_SIZES if b >= size), GLYPH_SIZES[-1])
        f, color = font(base), PARTICLE_COLORS.get(ch, INK)

        def draw(q):
            q.setFont(f)
            q.setPen(color)
            q.drawText(QPointF(0, 0), ch)

        p.save()
        p.translate(pos)
        p.scale(size / base, size / base)
        self.blit(p, ("glyph", ch, base), QRectF(-0.2 * base, -1.25 * base, 1.6 * base, 1.65 * base), draw, smooth=True)
        p.restore()

    @staticmethod
    def draw_key_bubble(p, label, w, holding):
        box = QRectF(0, 0, w, 15)
        p.setPen(QPen(ACCENT if holding else INK, 1.4))
        p.setBrush(WHITE)
        p.drawRoundedRect(box, 4, 4)
        draw_text(p, box, Qt.AlignCenter, label, font(11), INK)

    @staticmethod
    def draw_talk_bubble(p, box, text, f, warn):
        p.setPen(QPen(ACCENT if warn else INK, 1.6))
        p.setBrush(WHITE)
        p.drawRoundedRect(box, 8, 8)
        p.setFont(f)
        p.setPen(INK)
        p.drawText(box, Qt.AlignCenter, text)

    def draw_snot(self, p, hx, hy):
        """睡觉时的鼻涕泡：跟着呼吸一胀一缩，越吹越大，第四口气时啪地破掉。"""
        k = (self.now - self.bubble_t) / 2.2
        n, u = int(k) % 4, k % 1
        x0 = hx + (20 if self.species == "penguin" else 4)
        if n == 3 and u > 0.8:
            c = QPointF(x0 + 6, hy + 12)
            p.setPen(QPen(QColor(120, 170, 230), 1.3, Qt.SolidLine, Qt.RoundCap))
            for a in range(0, 360, 60):
                v = QPointF(math.cos(math.radians(a)), math.sin(math.radians(a)))
                p.drawLine(c + v * 6, c + v * 9)
            return
        r = 1.5 + (n + u) * 1.6 * (0.75 + 0.25 * math.sin(u * math.pi * 2))
        c = QPointF(x0 + r * 0.8, hy + 12)
        p.setPen(QPen(QColor(120, 170, 230, 220), 1.2))
        p.setBrush(QColor(185, 220, 255, 120))
        p.drawEllipse(c, r, r)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 200))
        p.drawEllipse(c + QPointF(-r * 0.35, -r * 0.35), r * 0.25, r * 0.25)

    # ---------- 两侧卡片 ----------
    def draw_card(self, p, rect, dark, settled):
        """卡片底板：左边提醒是浅色，右边系统监控是深色。
        展开 / 收起的过程中内容要裁剪在卡片里；完全展开后内容本来就在卡片里，不裁剪（裁剪很费时），底板也直接贴缓存。"""
        if settled:
            self.blit(p, ("card", dark), QRectF(-1, -1, rect.width() + 2, rect.height() + 4),
                      lambda q: self.draw_card_base(q, QRectF(0, 0, rect.width(), rect.height()), dark), at=rect.topLeft())
            return
        self.draw_card_base(p, rect, dark)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 9, 9)
        p.setClipPath(clip)

    @staticmethod
    def draw_card_base(p, rect, dark):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 28))
        p.drawRoundedRect(rect.translated(0, 2), 9, 9)
        p.setPen(QPen(QColor(80, 220, 255, 150), 1.2) if dark else QPen(INK, 1.6))
        p.setBrush(HUD_BG if dark else WHITE)
        p.drawRoundedRect(rect, 9, 9)

    # ---------- 左侧：提醒 ----------
    def draw_reminders(self, p, t):
        """提醒卡片：每行一个提醒，圆环是剩余时间，最快到点的在最上面。"""
        h = self.rem_h
        if h < 1 or not self.rem_rows:
            return
        rect = QRectF(4, BASE_Y - h, CARD_W, h)
        p.save()
        p.setOpacity(clamp(h / 16, 0, 1))
        self.draw_card(p, rect, False, h == self.rem_goal and not self.rows_moving)
        x, top = rect.left(), rect.top()
        self.blit(p, "rem_head", QRectF(0, 0, CARD_W, 19), self.draw_rem_head, at=QPointF(x, top))
        for row in self.rem_rows:
            self.draw_reminder_row(p, x, top + 18 + self.row_y.get(row[0], 0), row, t)
        p.restore()

    @staticmethod
    def draw_rem_head(p):
        Scene.draw_bell(p, QPointF(12, 10), ACCENT, 0.7, 0)
        draw_text(p, QRectF(21, 3, 36, 14), Qt.AlignLeft, "提醒", font(9), INK)
        p.setPen(QPen(QColor(228, 228, 236), 1))
        p.drawLine(QPointF(6, 18), QPointF(CARD_W - 6, 18))

    def draw_reminder_row(self, p, x, y, row, t):
        kind, label, left, total, ring = row
        now = self.now
        leaving = self.leaving.get(kind)
        if leaving:  # 刚完成：打勾、淡出
            ring = False
        left = 0 if ring else max(0.0, left - (now - self.timers_t))  # 两次更新之间平滑走动
        acked = leaving[1] if leaving else self.acked[1] if self.acked[0] == kind else -9
        if ring or leaving or left <= 60 or now - acked < 1.5:  # 在动的行每帧画
            if leaving:
                p.save()
                p.setOpacity(p.opacity() * clamp(1 - (now - leaving[1] - 0.3) / 0.5, 0, 1))
            self.draw_row(p, x, y, kind, label, left, total, ring, leaving, acked, t)
            if leaving:
                p.restore()
            return
        # 平静的行一秒才变一次（倒计时数字），整行缓存成位图
        sec, span = int(math.ceil(left)), int(clamp(left / total, 0, 1) * 360 * 16)
        self.blit(p, (kind, label, sec, span), QRectF(0, 0, CARD_W, REM_ROW),
                  lambda q: self.draw_row(q, 0, 0, kind, label, left, total, False, None, -9, t),
                  at=QPointF(x, y), slot=("row", kind))

    def draw_row(self, p, x, y, kind, label, left, total, ring, leaving, acked, t):
        now = self.now
        color = TIMER_COLORS.get(kind, ACCENT)
        urgent = not ring and not leaving and left < 60
        c = QPointF(x + 14, y + 15)
        if ring:  # 到点了：整行闪烁，圆环换成摇晃的闹铃，下面两个按钮
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 140, 90, int(35 + 35 * abs(math.sin(t * 5)))))
            p.drawRoundedRect(QRectF(x + 3, y + 2, CARD_W - 6, RING_ROW - 4), 7, 7)
            self.draw_bell(p, c, ACCENT, 1.0, math.sin(t * 40) * 18)
            if int(t * 6) % 2:
                p.setPen(QPen(ACCENT, 1.3, Qt.SolidLine, Qt.RoundCap))
                for side in (-1, 1):
                    p.drawLine(c + QPointF(side * 9, -7), c + QPointF(side * 12, -9))
                    p.drawLine(c + QPointF(side * 10, -2), c + QPointF(side * 13, -2))
            for i, (action, text) in enumerate((("done", "完成"), ("repeat", "重复"))):
                r = QRectF(x + 5 + i * 26, y + 31, 24, 14)
                self.hits[(action, kind)] = r
                hot = r.contains(self.cursor_win)
                done = action == "done"
                p.setPen(Qt.NoPen if done else QPen(QColor(205, 205, 215), 1))
                fill = DONE_GREEN if done else WHITE
                p.setBrush(fill.darker(112) if hot else fill)
                p.drawRoundedRect(r, 7, 7)
                draw_text(p, r, Qt.AlignCenter, text, font(8), WHITE if done else INK)
        else:
            p.save()
            p.translate(c)
            if left <= 10 and not leaving:
                p.rotate(math.sin(t * 30) * 8)
            p.setPen(QPen(QColor(232, 232, 240), 2.6))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(0, 0), 9, 9)
            width = 2.6 + (0.9 * abs(math.sin(t * 6)) if urgent else 0)
            p.setPen(QPen(DONE_GREEN if leaving else ACCENT if urgent else color, width, Qt.SolidLine, Qt.RoundCap))
            frac = 1 if leaving else clamp(left / total, 0, 1)
            p.drawArc(QRectF(-9, -9, 18, 18), 90 * 16, -int(frac * 360 * 16))
            if now - acked < 1.5:  # 刚处理完：打个勾
                k = ease_out_back(clamp((now - acked) / 0.4, 0, 1))
                p.scale(k, k)
                p.setPen(QPen(DONE_GREEN, 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                tick = QPainterPath(QPointF(-4, 0))
                tick.lineTo(-1, 3)
                tick.lineTo(4.5, -3.5)
                p.drawPath(tick)
            else:
                p.scale(0.85, 0.85)
                self.draw_timer_icon(p, kind, color)
            p.restore()

        draw_text(p, QRectF(x + 26, y + 3, CARD_W - 28, 12), Qt.AlignLeft, label + ("!" if ring else ""), font(9),
                  ACCENT if ring else QColor(120, 120, 132))
        sec = int(math.ceil(left))
        text = "到点啦" if ring else "完成" if leaving else "%d:%02d" % (sec // 60, sec % 60)
        draw_text(p, QRectF(x + 26, y + 15, CARD_W - 28, 13), Qt.AlignLeft, text, font(9 if ring or leaving else 10),
                  ACCENT if ring or urgent else DONE_GREEN if leaving else color.darker(150))

    @staticmethod
    def draw_bell(p, c, color, s, angle):
        p.save()
        p.translate(c)
        p.rotate(angle)
        p.scale(s, s)
        bell = QPainterPath(QPointF(-7, 5))
        bell.cubicTo(-6, 3, -6.5, -7, 0, -7.5)
        bell.cubicTo(6.5, -7, 6, 3, 7, 5)
        bell.closeSubpath()
        p.setPen(QPen(INK, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(color)
        p.drawPath(bell)
        p.setBrush(INK)
        p.drawEllipse(QPointF(0, 6.5), 1.8, 1.8)
        p.drawEllipse(QPointF(0, -8.5), 1.2, 1.2)
        p.restore()

    @staticmethod
    def draw_timer_icon(p, kind, color):
        p.setPen(QPen(color.darker(125), 1.3, Qt.SolidLine, Qt.RoundCap))
        if kind == "water":  # 水滴
            drop = QPainterPath(QPointF(0, -5.5))
            drop.cubicTo(QPointF(4.5, 0), QPointF(3.8, 4.5), QPointF(0, 4.5))
            drop.cubicTo(QPointF(-3.8, 4.5), QPointF(-4.5, 0), QPointF(0, -5.5))
            p.setBrush(color.lighter(135))
            p.drawPath(drop)
        elif kind == "eyes":  # 眼睛
            eye = QPainterPath(QPointF(-5.5, 0))
            eye.quadTo(0, -5, 5.5, 0)
            eye.quadTo(0, 5, -5.5, 0)
            p.setBrush(WHITE)
            p.drawPath(eye)
            p.setBrush(color)
            p.drawEllipse(QPointF(0, 0), 2, 2)
        else:  # 伸懒腰的小人
            p.setBrush(color)
            p.drawEllipse(QPointF(0, -4), 1.8, 1.8)
            for a, b in (((0, -2), (0, 2.5)), ((0, 2.5), (-2.5, 5.5)), ((0, 2.5), (2.5, 5.5)),
                         ((-3.5, -3.5), (0, -0.5)), ((3.5, -3.5), (0, -0.5))):
                p.drawLine(QPointF(*a), QPointF(*b))

    # ---------- 右侧：系统监控 ----------
    def draw_sysmon(self, p, t):
        """深色科技风卡片：CPU 仪表 + 滚动曲线，内存仪表 + 分段条。打开时从下往上展开。
        不变的部分（标题、刻度、表盘底圈、分段底色）缓存成位图，每帧只画在动的部分。"""
        h = self.sys_h
        if h < 1:
            return
        rect = QRectF(W - 4 - CARD_W, BASE_Y - h, CARD_W, h)
        live = self.sys is not None
        cpu, mem = self.cpu_disp, self.mem_disp
        warn = live and max(cpu, mem) > 80
        settled = h == SYS_H
        p.save()
        p.setOpacity(clamp(h / 16, 0, 1))
        self.draw_card(p, rect, True, settled)
        x, top = rect.left(), BASE_Y - SYS_H  # 内容固定在完全展开的位置，展开时从下往上露出来
        self.blit(p, "sys_static", QRectF(0, 0, CARD_W, SYS_H), self.draw_sys_static, at=QPointF(x, top))

        led = QColor(255, 150, 70) if warn else HUD_GREEN
        blink = abs(math.sin(t * (6 if warn else 2.5)))
        p.setPen(Qt.NoPen)
        for r, a in ((4, 60), (2, 255)):
            p.setBrush(QColor(led.red(), led.green(), led.blue(), int(a * (0.45 + 0.55 * blink))))
            p.drawEllipse(QPointF(rect.right() - 9, top + 9.5), r, r)
        sweep = x + 5 + (CARD_W - 20) * (0.5 + 0.5 * math.sin(t * 1.5))  # 分隔线上来回扫的亮光
        p.setPen(QPen(HUD_CYAN, 1.4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(sweep, top + 18), QPointF(sweep + 10, top + 18))

        self.draw_gauge(p, QPointF(x + 14, top + 32), "CPU", cpu, HUD_CYAN, self.orbit[0], live)
        self.draw_sparkline(p, QRectF(x + 6, top + 46, CARD_W - 12, 13), t)
        self.draw_gauge(p, QPointF(x + 14, top + 74), "MEM", mem, HUD_GREEN, self.orbit[1], live)
        self.draw_segments(p, QRectF(x + 6, top + 88, CARD_W - 12, 6), mem, t)

        y = top + 3 + (t * 35) % (SYS_H + 24) - 12  # 从上往下扫的光带，在卡片圆角处收窄
        d = min(y - top, BASE_Y - y)
        if d > 0:
            inset = 9 - math.sqrt(max(0, 81 - (9 - d) ** 2)) if d < 9 else 0
            p.setPen(QPen(QColor(80, 220, 255, 28), min(6, 2 * d), Qt.SolidLine, Qt.FlatCap))
            p.drawLine(QPointF(x + inset + 1, y), QPointF(rect.right() - inset - 1, y))
        if self.sys_on and SYS_H - h > 1.5:  # 正在展开：顶边一道亮光
            p.setPen(QPen(QColor(160, 240, 255), 2))
            p.drawLine(QPointF(x, rect.top() + 1), QPointF(rect.right(), rect.top() + 1))
        p.restore()

    @staticmethod
    def draw_sys_static(p):
        """系统监控卡片里不变的部分（以卡片左上角为原点）。"""
        draw_text(p, QRectF(7, 3, 44, 13), Qt.AlignLeft, "SYSTEM", font(7, spacing=1.2), HUD_CYAN)
        p.setPen(QPen(QColor(80, 220, 255, 60), 1))
        p.drawLine(QPointF(5, 18), QPointF(CARD_W - 5, 18))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 28), 3))
        for cy in (32, 74):  # 两个表盘的底圈
            p.drawEllipse(QPointF(14, cy), 9, 9)
        p.setPen(QPen(QColor(255, 255, 255, 22), 1))
        for k in (0, 0.5, 1):  # 曲线的刻度线
            p.drawLine(QPointF(6, 46 + 13 * k), QPointF(CARD_W - 6, 46 + 13 * k))
        n, gap = 10, 1.5  # 分段条的底色
        w = (CARD_W - 12 - gap * (n - 1)) / n
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 25))
        for i in range(n):
            p.drawRoundedRect(QRectF(6 + i * (w + gap), 88, w, 6), 1, 1)

    @staticmethod
    def load_color(val, base):
        return QColor(255, 90, 90) if val > 92 else QColor(255, 170, 70) if val > 80 else base

    def draw_gauge(self, p, c, name, val, base, angle, live):
        color = self.load_color(val, base)
        if live:
            span = -int(clamp(val / 100, 0, 1) * 360 * 16)
            rect = QRectF(c.x() - 9, c.y() - 9, 18, 18)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 70), 6, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(rect, 90 * 16, span)  # 光晕
            p.setPen(QPen(color, 2.6, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(rect, 90 * 16, span)
            p.setPen(Qt.NoPen)  # 圈里慢慢转的光点
            p.setBrush(WHITE)
            p.drawEllipse(c + QPointF(math.cos(angle), math.sin(angle)) * 4.5, 1.3, 1.3)
        draw_text(p, QRectF(c.x() + 12, c.y() - 10, 32, 9), Qt.AlignLeft, name, font(7), color)
        draw_text(p, QRectF(c.x() + 12, c.y() - 2, 34, 12), Qt.AlignLeft, "%d%%" % round(val) if live else "--",
                  font(11), WHITE)

    def draw_sparkline(self, p, r, t):
        """CPU 历史曲线：每秒推进一格，中间平滑滚动，最新的点在发光。"""
        hist = self.cpu_hist
        if len(hist) < 2:
            return
        step = r.width() / 20
        shift = clamp(self.now - self.sys_t, 0, 1) * step
        pts = [QPointF(r.right() - 2 - (len(hist) - 1 - i) * step - shift, r.bottom() - r.height() * clamp(v, 0, 100) / 100)
               for i, v in enumerate(hist)]
        color = self.load_color(self.cpu_disp, HUD_CYAN)
        line = QPainterPath(pts[0])
        for pt in pts[1:]:
            line.lineTo(pt)
        area = QPainterPath(line)
        area.lineTo(pts[-1].x(), r.bottom())
        area.lineTo(pts[0].x(), r.bottom())
        grad = QLinearGradient(r.topLeft(), r.bottomLeft())
        grad.setColorAt(0, QColor(color.red(), color.green(), color.blue(), 110))
        grad.setColorAt(1, QColor(color.red(), color.green(), color.blue(), 0))
        p.save()
        p.setClipRect(r.adjusted(0, -3, 0, 1), Qt.IntersectClip)
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawPath(area)
        p.setPen(QPen(color, 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawPath(line)
        glow = 1.5 + abs(math.sin(t * 4))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color.red(), color.green(), color.blue(), 90))
        p.drawEllipse(pts[-1], glow + 1.5, glow + 1.5)
        p.setBrush(WHITE)
        p.drawEllipse(pts[-1], 1.3, 1.3)
        p.restore()

    def draw_segments(self, p, r, val, t):
        """内存分段条：亮起的格数就是占用率，最后一格在呼吸。底色在缓存的静态层里。"""
        n, gap = 10, 1.5
        w = (r.width() - gap * (n - 1)) / n
        lit = int(round(clamp(val, 0, 100) / 10))
        color = self.load_color(val, HUD_GREEN)
        p.setPen(Qt.NoPen)
        for i in range(lit):
            c = QColor(color)
            if i == lit - 1:
                c.setAlpha(int(140 + 115 * abs(math.sin(t * 3))))
            p.setBrush(c)
            p.drawRoundedRect(QRectF(r.left() + i * (w + gap), r.top(), w, r.height()), 1, 1)

    # ---------- 梦境 ----------
    def draw_dream(self, p, t):
        """待机睡觉时右上角的梦境气泡，每次随机梦到一个场景。刚睡着时气泡慢慢浮现。"""
        if not self.dream:
            return
        c = DREAM
        p.save()
        p.setOpacity(clamp((self.now - self.dream_since) / 0.6, 0, 1))
        p.setPen(QPen(INK, 1.8))
        p.setBrush(WHITE)
        p.drawEllipse(QPointF(162, 64), 2.5, 2.5)
        p.drawEllipse(QPointF(168, 55), 3.5, 3.5)
        cloud = cached_path("cloud", dream_cloud)
        p.drawPath(cloud)

        u = self.now - self.dream_t
        p.setClipPath(cloud)
        p.setOpacity(p.opacity() * clamp(min(u, self.dream_len - u) / 0.4, 0, 1))
        p.setPen(QPen(INK, 1.6, Qt.SolidLine, Qt.RoundCap))
        getattr(self, "dream_" + self.dream)(p, c, t, u)
        p.restore()

    def dream_eat(self, p, c, t, u):
        bowl = QPainterPath(QPointF(c.x() - 12, c.y() + 4))
        bowl.quadTo(c.x(), c.y() + 22, c.x() + 12, c.y() + 4)
        bowl.closeSubpath()
        p.setBrush(ACCENT)
        p.drawPath(bowl)
        f = c + QPointF(0, -3 + math.sin(t * 4) * 1.5)
        if self.species == "dog":  # 骨头
            p.setBrush(WHITE)
            for sx in (-1, 1):
                for sy in (-1, 1):
                    p.drawEllipse(f + QPointF(sx * 8, sy * 2.5), 3, 3)
            p.setPen(Qt.NoPen)
            p.drawRect(QRectF(f.x() - 8, f.y() - 2.5, 16, 5))
            p.setPen(QPen(INK, 1.6))
            p.drawLine(f + QPointF(-6, -2.8), f + QPointF(6, -2.8))
            p.drawLine(f + QPointF(-6, 2.8), f + QPointF(6, 2.8))
        else:  # 小鱼
            p.setBrush(QColor(120, 175, 235))
            tail = QPainterPath(f + QPointF(6, 0))
            tail.lineTo(f + QPointF(12, -4))
            tail.lineTo(f + QPointF(12, 4))
            tail.closeSubpath()
            p.drawPath(tail)
            p.drawEllipse(f + QPointF(-1, 0), 8, 4.5)
            p.setBrush(INK)
            p.drawEllipse(f + QPointF(-5, -0.8), 1, 1)

    def dream_play(self, p, c, t, u):
        x = c.x() + math.sin(t * 1.6) * 10
        y = c.y() + 9 - abs(math.sin(t * 4)) * 14
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(60, 60, 72, 50))
        p.drawEllipse(QPointF(x, c.y() + 15), 5, 1.5)
        p.setPen(QPen(INK, 1.6))
        if self.species == "cat":  # 毛线球
            p.setBrush(QColor(255, 160, 190))
            p.drawEllipse(QPointF(x, y), 6.5, 6.5)
            p.setPen(QPen(QColor(200, 90, 130), 1))
            for k in (-3, 0, 3):
                p.drawArc(QRectF(x - 8 + k, y - 6, 12, 12), 60 * 16, 120 * 16)
        else:
            p.setBrush(QColor(255, 120, 120))
            p.drawEllipse(QPointF(x, y), 6, 6)
            p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(x - 9, y - 6, 12, 12), -60 * 16, 120 * 16)

    def dream_moon(self, p, c, t, u):
        p.setBrush(CUP)
        p.drawPath(cached_path("moon", dream_moon))
        p.setFont(font(9, False))
        base = p.opacity()
        for i, (sx, sy) in enumerate(((8, -6), (14, 6), (2, 8))):
            p.setOpacity(base * (0.4 + 0.6 * abs(math.sin(t * 2 + i * 1.3))))
            p.setPen(QColor(240, 180, 40))
            p.drawText(c + QPointF(sx, sy), "✦")
        p.setOpacity(base)

    def dream_rainbow(self, p, c, t, u):
        grow = clamp(u / 1.2, 0, 1)  # 彩虹慢慢画出来
        for i, col in enumerate((QColor(255, 110, 110), QColor(255, 200, 90), QColor(120, 210, 140), QColor(110, 170, 240))):
            r = 18 - i * 3.5
            p.setPen(QPen(col, 3.2, Qt.SolidLine, Qt.FlatCap))
            p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(c.x() - r, c.y() + 10 - r, 2 * r, 2 * r), 180 * 16, -int(180 * 16 * grow))
        p.setPen(QPen(INK, 1.2))
        p.setBrush(WHITE)
        for sx in (-1, 1):
            p.drawEllipse(QPointF(c.x() + sx * 15, c.y() + 10), 6, 4)

    def dream_heart(self, p, c, t, u):
        s = 1 + 0.15 * abs(math.sin(t * 4))  # 怦怦跳
        p.save()
        p.translate(c + QPointF(0, 1))
        p.scale(s, s)
        heart = QPainterPath(QPointF(0, 8))
        heart.cubicTo(-13, -1, -7, -11, 0, -4)
        heart.cubicTo(7, -11, 13, -1, 0, 8)
        p.setPen(QPen(INK, 1.4))
        p.setBrush(PINK)
        p.drawPath(heart)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 180))
        p.drawEllipse(QPointF(-5, -3), 2, 1.5)
        p.restore()
        p.setFont(font(8, False))
        p.setPen(PINK)
        for i in range(2):
            k = (t * 0.6 + i * 0.5) % 1
            p.drawText(c + QPointF(-16 + i * 26, 10 - k * 22), "♥")

    def dream_butterfly(self, p, c, t, u):
        flap = 0.35 + 0.65 * abs(math.cos(t * 9))
        p.save()
        p.translate(c.x() + math.sin(t * 1.3) * 12, c.y() + math.sin(t * 2.6) * 5)
        p.setPen(QPen(INK, 1.2))
        for side in (-1, 1):
            p.setBrush(QColor(255, 170, 90))
            p.drawEllipse(QPointF(side * 4.5 * flap, -2.5), 4.5 * flap, 4)
            p.setBrush(QColor(255, 210, 120))
            p.drawEllipse(QPointF(side * 3.5 * flap, 3), 3.2 * flap, 3)
        p.setPen(QPen(INK, 1.6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(0, -4), QPointF(0, 5))
        p.setPen(QPen(INK, 1, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(0, -4), QPointF(-2.5, -7.5))
        p.drawLine(QPointF(0, -4), QPointF(2.5, -7.5))
        p.restore()

    def dream_icecream(self, p, c, t, u):
        x, y, wob = c.x(), c.y(), math.sin(t * 3) * 1.2
        cone = QPainterPath(QPointF(x - 7, y - 1))
        cone.lineTo(x + 7, y - 1)
        cone.lineTo(x, y + 16)
        cone.closeSubpath()
        p.setBrush(QColor(235, 185, 110))
        p.drawPath(cone)
        p.setPen(QPen(QColor(190, 130, 60), 1))
        p.drawLine(QPointF(x - 4, y + 1), QPointF(x + 2, y + 9))
        p.drawLine(QPointF(x + 4, y + 1), QPointF(x - 2, y + 9))
        p.setPen(QPen(INK, 1.4))
        p.setBrush(QColor(170, 230, 200))
        p.drawEllipse(QPointF(x + wob, y - 4), 7.5, 6)
        p.setBrush(QColor(255, 170, 190))
        p.drawEllipse(QPointF(x + wob * 1.5, y - 11), 6.5, 5.5)
        p.setBrush(QColor(230, 60, 70))
        p.drawEllipse(QPointF(x + wob * 2, y - 17.5), 2.2, 2.2)

    def dream_fly(self, p, c, t, u):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(205, 228, 250))
        for i in range(3):  # 往后飘的云
            cx = c.x() + 30 - ((t * 16 + i * 20) % 60)
            p.drawEllipse(QPointF(cx, c.y() + (-10, 9, 0)[i]), 6, 3)
        px, py = c.x() + 2, c.y() + math.sin(t * 3) * 3
        p.setPen(QPen(INK, 1, Qt.DotLine))
        p.drawLine(QPointF(px - 10, py + 1), QPointF(px - 26, py + 4))
        plane = QPainterPath(QPointF(px + 11, py))
        plane.lineTo(px - 8, py - 7)
        plane.lineTo(px - 4, py)
        plane.lineTo(px - 8, py + 6)
        plane.closeSubpath()
        p.setPen(QPen(INK, 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(WHITE)
        p.drawPath(plane)
        p.drawLine(QPointF(px - 4, py), QPointF(px + 11, py))
