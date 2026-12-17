"""场景：宠物（猫 / 狗 / 企鹅）、桌子、面向宠物的键盘鼠标、咖啡。全部用 QPainter 画，不依赖图片。"""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainterPath, QPen

W, H = 220, 200
INK = QColor(60, 60, 72)
WHITE = QColor(255, 255, 255)
PINK = QColor(255, 165, 180)
ACCENT = QColor(255, 140, 90)
PHONES = QColor(134, 208, 190)
KEY = QColor(226, 226, 234)
DESK = QColor(238, 232, 224)
CUP = QColor(255, 222, 150)
COFFEE = QColor(150, 100, 70)
SLEEP_AFTER = 60  # 秒无操作后睡觉
HANDS_OFF = 1.5   # 设备多久没操作就把手收回来
IDLE_AFTER = 2.5  # 多久没操作开始做小动作

SPECIES = {
    "cat": dict(name="小猫", fur=WHITE, sounds=["喵~", "喵?", "喵喵!", "呼噜~"]),
    "dog": dict(name="小狗", fur=QColor(255, 246, 232), ear=QColor(205, 150, 100),
                patch=QColor(234, 196, 155), sounds=["汪!", "汪汪~", "嗷呜~"]),
    "penguin": dict(name="企鹅", fur=QColor(36, 36, 44), beak=QColor(255, 192, 30),
                    scarf=QColor(225, 40, 40), sounds=["嘎~", "嘎嘎!", "噗~"]),
}

HEAD = QPointF(110, 96)
NECK = QPointF(110, 132)
KB = QRectF(56, 154, 110, 30)
MOUSE = QPointF(33, 169)  # 宠物视角：鼠标在键盘右边
MUG = QPointF(192, 170)   # 宠物视角：咖啡在键盘左边
MUG_GRIP = QPointF(11, -2)  # 杯柄相对杯子中心的位置
SHOULDER_L, SHOULDER_R = QPointF(82, 140), QPointF(138, 140)
REST_L, REST_R = QPointF(90, 153), QPointF(130, 153)  # 空闲时手搭在桌边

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
MOUSE_HOME = MOUSE + QPointF(0, -7)


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def ease_out_back(x):
    return 1 + 2.7 * (x - 1) ** 3 + 1.7 * (x - 1) ** 2


def outlined(p, path_or_line, fill, width, outline=3.5):
    """画带描边的粗线条（手臂、尾巴、发箍）。"""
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
        self.mouse_t = -9.0
        self.keys_lit = {}  # 键位 -> 高亮截止时间
        self.lpaw, self.rpaw = Paw(REST_L), Paw(REST_R)  # 观众左边的爪子管鼠标，右边的管键盘
        self.buttons, self.scroll_t = set(), -9.0
        self.eye, self.tilt = QPointF(), 0.0
        self.next_blink, self.blink_t = now + 2, -9.0
        self.next_twitch, self.twitch_t, self.twitch_side = now + 5, -9.0, 1
        self.bounce_t, self.talk_until, self.talk_text = -9.0, 0.0, ""
        self.particles, self.popups, self.spawn_t = [], [], 0.0
        self.hover = self.near = self.sleeping = False
        self.phones, self.phones_shown, self.hp = False, False, 0.0  # hp: 耳机动画进度 0~1
        self.action, self.action_t, self.next_action, self.said = None, 0.0, now + 4, False
        self.pose, self.mug_angle = {}, 0.0
        self.show_chars = True

    @property
    def look(self):
        return SPECIES[self.species]

    # ---------- 输入 ----------
    def wake(self, now):
        if self.sleeping:
            self.particles.append(["!", HEAD.x() + 40, HEAD.y() - 50, now, 0])
        self.last_input = now

    def press_key(self, pos, label, now):
        rect = KEY_RECTS[pos]
        c = rect.center()
        self.keys_lit[pos] = now + 2
        paw = self.lpaw if c.x() < KB.center().x() else self.rpaw
        paw.target, paw.down_until, paw.busy_until = QPointF(c), now + 0.1, now + 0.5
        self.last_key_t, self.last_key_at = now, c
        if self.show_chars:
            self.popups = self.popups[-7:] + [[label, c.x(), rect.top(), now]]
        self.wake(now)

    def release_key(self, pos, now):
        self.keys_lit[pos] = min(self.keys_lit.get(pos, 0), now + 0.1)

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
        self.use_mouse(now)

    def poke(self, now):
        self.say(random.choice(self.look["sounds"]), now)
        self.bounce_t = now
        self.wake(now)

    def say(self, text, now, duration=1.2):
        self.talk_text, self.talk_until = text, now + duration

    # ---------- 空闲小动作 ----------
    def action_pose(self, u):
        """当前小动作在第 u 秒的姿势：l / r 爪子目标，mug 拿着杯子，squint 眯眼，yawn 张嘴，look 眼神，say 说话。"""
        a, hx, hy = self.action, HEAD.x(), HEAD.y()
        handle = MUG + MUG_GRIP
        if a == "sip":  # 喝咖啡：伸手 -> 端到嘴边 -> 喝 -> 放回去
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

    def update_action(self, now):
        idle = now - self.last_input > IDLE_AFTER and not self.sleeping and not self.hover
        if not idle:
            self.action, self.pose = None, {}
            self.next_action = max(self.next_action, now + 1)
            return
        if self.action is None:
            if now < self.next_action:
                return
            self.action, self.action_t, self.said = random.choice(["sip", "sip", "wave", "stretch", "look", "rub"]), now, False
        self.pose = self.action_pose(now - self.action_t)
        if self.pose.get("say") and not self.said:
            self.say(self.pose["say"], now, 0.9)
            self.said = True
        if self.pose.get("done"):
            self.action, self.pose, self.next_action = None, {}, now + random.uniform(5, 12)

    # ---------- 每帧更新 ----------
    def step(self, now, cursor):
        """cursor: 光标在场景坐标系中的位置"""
        dt = clamp(now - self.now, 0, 0.1)
        self.now = now
        dx, dy = cursor.x() - HEAD.x(), cursor.y() - HEAD.y()
        self.hover = (dx / 54) ** 2 + (dy / 44) ** 2 < 1
        self.near = math.hypot(dx, dy) < 150
        self.sleeping = now - self.last_input > SLEEP_AFTER and not self.hover
        self.update_action(now)
        pose = self.pose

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
        self.eye += (QPointF(lx * k * 5, ly * k * 4) - self.eye) * 0.3
        tilt = 4 if self.sleeping else 0 if typing else clamp(lx / 30, -1, 1) * 6
        self.tilt += (tilt - self.tilt) * 0.12

        if now > self.next_blink:
            self.blink_t, self.next_blink = now, now + random.uniform(2, 6)
        if now > self.next_twitch:
            self.twitch_t, self.twitch_side, self.next_twitch = now, random.choice((-1, 1)), now + random.uniform(4, 10)

        # 手：哪个设备在用就放在哪个设备上，都不用就空出来
        keys = now - self.last_key_t < HANDS_OFF
        mouse = bool(self.buttons) or now - self.mouse_t < HANDS_OFF
        home_l = MOUSE_HOME if mouse and self.mouse_t >= self.last_key_t else HOME_L if keys else pose.get("l", REST_L)
        home_r = HOME_R if keys else pose.get("r", REST_R)
        for paw, home in ((self.lpaw, home_l), (self.rpaw, home_r)):
            if now > paw.busy_until:
                paw.target = QPointF(home)
            paw.pos += (paw.target - paw.pos) * (0.45 if keys or mouse else 0.22)
        self.mug_angle += ((-28 if pose.get("sip") else 0) - self.mug_angle) * 0.15

        # 小粒子：摸头冒爱心，睡觉冒 z，戴耳机冒音符
        if now - self.spawn_t > 0.7:
            self.spawn_t = now
            if self.hover:
                self.particles.append(["♥", HEAD.x() + random.uniform(-30, 30), HEAD.y() - 45, now, random.uniform(-0.3, 0.3)])
            elif self.sleeping and random.random() < 0.6:
                self.particles.append(["z", HEAD.x() + 40, HEAD.y() - 40, now, 0.6])
            elif self.phones and random.random() < 0.3:
                self.particles.append(["♪", HEAD.x() + random.choice((-58, 58)), HEAD.y() - 10, now, random.uniform(-0.4, 0.4)])
        self.particles = [p for p in self.particles if now - p[3] < 1.6]
        self.popups = [p for p in self.popups if now - p[3] < 0.7]

    # ---------- 绘制 ----------
    def paint(self, p):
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
        on_mouse = (self.lpaw.pos - MOUSE_HOME).manhattanLength() < 6
        self.draw_arm(p, SHOULDER_L + QPointF(0, lift), self.lpaw, on_mouse and bool(self.buttons))
        self.draw_arm(p, SHOULDER_R + QPointF(0, lift), self.rpaw, False, holding)
        self.draw_effects(p)

    def draw_tail(self, p, t):
        speed, amp = (0.8, 3) if self.sleeping else (10, 10) if self.hover else (2, 8)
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
        squint = self.hover or wearing or self.pose.get("squint")
        mouth_open = now < self.talk_until or self.pose.get("yawn")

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

        if penguin:  # 红围巾的垂下来的一角，画在头后面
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

        if penguin:
            self.draw_beak(p, hx, hy, mouth_open)
            p.setPen(QPen(INK, 2.2))
            p.setBrush(look["scarf"])
            p.drawRoundedRect(QRectF(hx - 40, hy + 29, 80, 14), 7, 7)
        else:
            self.draw_snout(p, hx, hy, mouth_open)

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
            if dog and self.hover:  # 吐舌头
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
        """耳机：戴上时从头顶落下带一点回弹，摘下时往上飘走淡出。"""
        if self.hp <= 0:
            return
        e = ease_out_back(self.hp)
        p.save()
        p.setOpacity(min(1, self.hp * 2.5))
        p.translate(0, -(1 - e) * 46)
        spread = (1 - e) * 10
        band = QPainterPath()
        rect = QRectF(hx - 54 - spread, hy - 47, 108 + spread * 2, 96)
        band.arcMoveTo(rect, 168)
        band.arcTo(rect, 168, -156)
        outlined(p, band, PHONES, 3.5, 3.2)
        for side in (-1, 1):
            c = QPointF(hx + side * (53 + spread), hy + 3)
            p.setPen(QPen(INK, 2.2))
            p.setBrush(PHONES)
            p.drawEllipse(c, 8.5, 13)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 150))
            p.drawEllipse(c + QPointF(-2.5 * side, -5), 2, 3.5)
        p.restore()

    def draw_desk(self, p, t, holding):
        now = self.now
        p.setPen(QPen(INK, 2.2))
        p.setBrush(DESK)
        p.drawRoundedRect(QRectF(6, 146, 208, 48), 9, 9)
        p.setBrush(WHITE)
        p.drawRoundedRect(KB.adjusted(-3, -3, 3, 3), 4, 4)
        p.setPen(Qt.NoPen)
        for name, rect in KEY_RECTS.items():
            p.setBrush(ACCENT if self.keys_lit.get(name, 0) > now else KEY)
            p.drawRoundedRect(rect, 1.2, 1.2)

        # 鼠标：按键朝向观众这边，宠物的左键在观众右侧
        m = MOUSE
        body = QPainterPath()
        body.addEllipse(m, 10, 14)
        p.save()
        p.setClipPath(body)
        p.setBrush(WHITE)
        p.drawRect(body.boundingRect())
        p.setBrush(ACCENT)
        if "left" in self.buttons:
            p.drawRect(QRectF(m.x(), m.y() + 3, 10, 11))
        if "right" in self.buttons:
            p.drawRect(QRectF(m.x() - 10, m.y() + 3, 10, 11))
        p.restore()
        p.setPen(QPen(INK, 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(m.x() - 10, m.y() + 3), QPointF(m.x() + 10, m.y() + 3))
        p.drawLine(QPointF(m.x(), m.y() + 3), QPointF(m.x(), m.y() + 14))
        p.setPen(QPen(INK, 2.2))
        p.drawPath(body)
        p.setPen(Qt.NoPen)
        p.setBrush(ACCENT if now - self.scroll_t < 0.15 or "middle" in self.buttons else INK)
        p.drawRoundedRect(QRectF(m.x() - 1.6, m.y() + 5, 3.2, 6), 1.5, 1.5)

        if not holding:
            self.draw_mug(p, MUG, 0, t)

    def draw_mug(self, p, c, angle, t=None):
        """咖啡杯；t 不为空时画热气。"""
        if t is not None:
            x, y = c.x(), c.y()
            for i, dx in enumerate((-4, 4)):
                phase = (t * 0.5 + i * 0.5) % 1
                y0, w = y - 16 - phase * 10, math.sin(t * 3 + i * 2)
                steam = QPainterPath(QPointF(x + dx, y0))
                steam.cubicTo(x + dx + 5 * w, y0 - 5, x + dx - 5 * w, y0 - 11, x + dx, y0 - 16)
                p.setPen(QPen(QColor(INK.red(), INK.green(), INK.blue(), int(120 * math.sin(phase * math.pi))),
                              1.8, Qt.SolidLine, Qt.RoundCap))
                p.setBrush(Qt.NoBrush)
                p.drawPath(steam)
        p.save()
        p.translate(c)
        p.rotate(angle)
        p.setPen(QPen(INK, 2.2))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(5, -8, 11, 12), -90 * 16, 180 * 16)
        p.setBrush(CUP)
        p.drawRoundedRect(QRectF(-10, -12, 20, 22), 4, 4)
        p.setBrush(COFFEE)
        p.drawEllipse(QPointF(0, -12), 10, 3.5)
        p.restore()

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
            self.draw_mug(p, at - MUG_GRIP, self.mug_angle)
        p.setPen(QPen(INK, 2))
        p.setBrush(fur)
        p.drawEllipse(at, 7.5, 6.5 * (0.8 if down else 1))

    def draw_effects(self, p):
        now = self.now
        font = QFont()
        font.setBold(True)
        for text, x, y, born, vx in self.particles:
            age = now - born
            font.setPixelSize(int(12 + age * (8 if text == "z" else 3)))
            p.setFont(font)
            p.setOpacity(max(0, 1 - age / 1.6))
            p.setPen({"♥": PINK, "♪": PHONES.darker(130), "!": ACCENT}.get(text, INK))
            p.drawText(QPointF(x + vx * age * 20, y - age * 22), text)
        font.setPixelSize(11)
        p.setFont(font)
        for text, x, y, born in self.popups:
            age = now - born
            p.setOpacity(max(0, 1 - age / 0.7))
            box = QRectF(0, 0, max(14, p.fontMetrics().horizontalAdvance(text) + 8), 15)
            box.moveCenter(QPointF(x, y - 10 - age * 24))
            p.setPen(QPen(INK, 1.4))
            p.setBrush(WHITE)
            p.drawRoundedRect(box, 4, 4)
            p.setPen(INK)
            p.drawText(box, Qt.AlignCenter, text)
        p.setOpacity(1)
        if now < self.talk_until:
            font.setPixelSize(12)
            p.setFont(font)
            box = QRectF(8, 22, 56, 22)
            p.setPen(QPen(INK, 1.6))
            p.setBrush(WHITE)
            p.drawRoundedRect(box, 8, 8)
            p.drawText(box, Qt.AlignCenter, self.talk_text)
