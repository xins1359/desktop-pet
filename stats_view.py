"""统计窗口：今天的数据与过去 7 天平均对比，以及最近 8 天的柱状图（可切换指标，悬停看明细）。"""
import datetime
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QDialog

from tracker import KEEP_DAYS, fmt_duration

SURFACE = QColor("#ffffff")
TEXT = QColor("#191919")
TEXT2 = QColor("#666666")
TEXT3 = QColor("#a8a8b0")
TILE = QColor("#f5f5f7")
GRID = QColor("#ececf0")
BASE = QColor("#cfcfd6")
BLUE = QColor("#257de0")    # 分类色 1：工作 / 单一指标
ORANGE = QColor("#f47230")  # 分类色 2：娱乐
GOOD = QColor("#008a17")
WARN = QColor("#c2410c")
WEEKDAYS = "一二三四五六日"


def fmt_count(v):
    v = int(round(v))
    return "%.1f万" % (v / 10000) if v >= 10000 else "{:,}".format(v)


def fmt_cups(v):
    return "%d 杯" % round(v) if v == int(v) else "%.1f 杯" % v


METRICS = {  # 指标 -> 名称、堆叠的部分、数值格式
    "time": dict(name="时长", parts=[("work", "工作", BLUE), ("play", "娱乐", ORANGE)], fmt=fmt_duration),
    "keys": dict(name="按键", parts=[("keys", "按键", BLUE)], fmt=fmt_count),
    "clicks": dict(name="点击", parts=[("clicks", "点击", BLUE)], fmt=fmt_count),
    "water": dict(name="喝水", parts=[("water", "喝水", BLUE)], fmt=fmt_cups),
}
TILES = [  # 字段、名称、格式、图例色、多了是不是好事（None = 中性）
    ("work", "工作", fmt_duration, BLUE, None), ("play", "娱乐", fmt_duration, ORANGE, None),
    ("keys", "按键", fmt_count, None, None), ("clicks", "点击", fmt_count, None, None),
    ("water", "喝水", fmt_cups, None, True),
]


def font(px, bold=False):
    f = QFont()
    f.setPixelSize(px)
    f.setBold(bold)
    return f


def nice_axis(maxv, time_axis):
    """坐标轴：步长取好读的整数（时长取 5 分钟 / 半小时 / 整小时），最多 4 格。返回 (步长, 格数)。"""
    if time_axis:
        steps = [300, 600, 900, 1800, 3600, 7200, 10800, 14400, 21600, 28800]
    else:
        steps = [m * 10 ** k for k in range(7) for m in (1, 2, 5)]
    maxv = max(maxv, 1e-9)
    for step in steps:
        n = math.ceil(maxv / step)
        if n <= 4:
            return step, max(n, 1)
    return steps[-1], math.ceil(maxv / steps[-1])


def fmt_axis(v, time_axis):
    if not time_axis:
        return fmt_count(v)
    return "%d分" % round(v / 60) if v < 3600 else "%g时" % round(v / 3600, 1)


def bar_path(rect, radius):
    """顶端圆角、底端（贴着基线）方角的柱子。"""
    r = min(radius, rect.height(), rect.width() / 2)
    path = QPainterPath(QPointF(rect.left(), rect.bottom()))
    path.lineTo(rect.left(), rect.top() + r)
    path.quadTo(rect.left(), rect.top(), rect.left() + r, rect.top())
    path.lineTo(rect.right() - r, rect.top())
    path.quadTo(rect.right(), rect.top(), rect.right(), rect.top() + r)
    path.lineTo(rect.right(), rect.bottom())
    path.closeSubpath()
    return path


class StatsDialog(QDialog):
    W, H, P = 620, 470, 24

    def __init__(self, tracker, parent=None):
        super().__init__(parent)
        self.setWindowTitle("统计")
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        self.setFixedSize(self.W, self.H)
        self.setMouseTracking(True)
        self.tracker = tracker
        self.metric_key, self.hover = "time", None
        self.chips, self.plot = {}, QRectF()
        tracker.today()
        today = datetime.date.today()
        self.days = [today - datetime.timedelta(days=i) for i in range(7, -1, -1)]  # 过去 7 天 + 今天

    def day_data(self, date):
        return self.tracker.today() if date == datetime.date.today() else self.tracker.day(date)

    # ---------- 交互 ----------
    def mouseMoveEvent(self, e):
        pos, plot, old = e.position(), self.plot, self.hover
        self.hover = None
        if plot.left() <= pos.x() <= plot.right() and plot.top() - 20 <= pos.y() <= plot.bottom() + 26:
            self.hover = min(7, int((pos.x() - plot.left()) / (plot.width() / 8)))
        over_chip = any(r.contains(pos) for r in self.chips.values())
        self.setCursor(Qt.PointingHandCursor if over_chip else Qt.ArrowCursor)
        if self.hover != old:
            self.update()

    def leaveEvent(self, _):
        self.hover = None
        self.update()

    def mousePressEvent(self, e):
        for key, rect in self.chips.items():
            if rect.contains(e.position()):
                self.metric_key = key
                self.update()

    # ---------- 绘制 ----------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), SURFACE)
        today = datetime.date.today()
        P = self.P

        p.setFont(font(18, True))
        p.setPen(TEXT)
        p.drawText(QPointF(P, 44), "今日统计")
        x = P + p.fontMetrics().horizontalAdvance("今日统计") + 10
        p.setFont(font(12))
        p.setPen(TEXT2)
        p.drawText(QPointF(x, 44), "%d月%d日 周%s" % (today.month, today.day, WEEKDAYS[today.weekday()]))
        p.setFont(font(11))
        p.drawText(QRectF(P, 30, self.W - 2 * P, 18), Qt.AlignRight | Qt.AlignVCenter, "与过去 7 天的平均值对比")

        self.draw_tiles(p, 62)
        self.draw_chart(p, 182)

        p.setFont(font(11))
        p.setPen(TEXT2)
        p.drawText(QRectF(P, self.H - 30, self.W - 2 * P, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   "今天离开座位休息了 %d 次" % self.tracker.today()["breaks"])
        p.drawText(QRectF(P, self.H - 30, self.W - 2 * P, 18), Qt.AlignRight | Qt.AlignVCenter,
                   "统计数据保留最近 %d 天" % KEEP_DAYS)
        p.end()

    def draw_tiles(self, p, y):
        P, gap, h = self.P, 10, 98
        w = (self.W - 2 * P - gap * (len(TILES) - 1)) / len(TILES)
        today = self.tracker.today()
        for i, (field, name, fmt, color, up_good) in enumerate(TILES):
            r = QRectF(P + i * (w + gap), y, w, h)
            p.setPen(Qt.NoPen)
            p.setBrush(TILE)
            p.drawRoundedRect(r, 10, 10)
            lx = r.left() + 12
            if color:  # 和下面图表的颜色对应
                p.setBrush(color)
                p.drawRoundedRect(QRectF(lx, r.top() + 15, 8, 8), 2, 2)
                lx += 13
            p.setFont(font(12))
            p.setPen(TEXT2)
            p.drawText(QPointF(lx, r.top() + 23), name)
            p.setFont(font(20, True))
            p.setPen(TEXT)
            p.drawText(QPointF(r.left() + 12, r.top() + 52), fmt(today[field]))

            avg = self.tracker.average(lambda d, f=field: d[f])
            value = today[field]
            if avg is None:
                text, col = "暂无对比", TEXT3
            elif avg == 0:
                text, col = ("▲ 高于平均", TEXT2) if value > 0 else ("持平", TEXT2)
            else:
                pct = (value - avg) / avg * 100
                if abs(pct) < 1:
                    text, col = "持平", TEXT2
                else:
                    text = "%s %d%%" % ("▲" if pct > 0 else "▼", min(999, round(abs(pct))))
                    col = TEXT2 if up_good is None else (GOOD if (pct > 0) == up_good else WARN)
            p.setFont(font(11, True))
            p.setPen(col)
            p.drawText(QPointF(r.left() + 12, r.top() + 72), text)
            p.setFont(font(10))
            p.setPen(TEXT3)
            p.drawText(QPointF(r.left() + 12, r.top() + 88), "平均 " + fmt(avg) if avg is not None else "还没有历史记录")

    def draw_chart(self, p, y):
        P, W = self.P, self.W
        metric = METRICS[self.metric_key]
        parts, fmt = metric["parts"], metric["fmt"]
        time_axis = self.metric_key == "time"

        p.setFont(font(14, True))
        p.setPen(TEXT)
        p.drawText(QPointF(P, y + 17), "最近 8 天")
        # 切换指标的分段按钮
        p.setFont(font(12))
        x = W - P
        self.chips = {}
        for key in reversed(list(METRICS)):
            label = METRICS[key]["name"]
            cw = p.fontMetrics().horizontalAdvance(label) + 24
            x -= cw
            r = QRectF(x, y, cw, 26)
            self.chips[key] = r
            on = key == self.metric_key
            p.setPen(Qt.NoPen)
            p.setBrush(TEXT if on else TILE)
            p.drawRoundedRect(r, 13, 13)
            p.setPen(SURFACE if on else TEXT)
            p.drawText(r, Qt.AlignCenter, label)
            x -= 6
        if len(parts) > 1:  # 图例：两个及以上系列才需要
            p.setFont(font(11))
            lx = P
            for _, name, color in parts:
                p.setPen(Qt.NoPen)
                p.setBrush(color)
                p.drawRoundedRect(QRectF(lx, y + 38, 9, 9), 2, 2)
                p.setPen(TEXT2)
                p.drawText(QPointF(lx + 14, y + 47), name)
                lx += 14 + p.fontMetrics().horizontalAdvance(name) + 16

        plot = QRectF(P + 46, y + 66, W - 2 * P - 46 - 66, 150)
        self.plot = plot
        values = []
        for date in self.days:
            d = self.day_data(date)
            values.append([d[f] if d else 0 for f, _, _ in parts] if d else None)
        totals = [sum(v) if v else 0 for v in values]
        avg = self.tracker.average(lambda d: sum(d[f] for f, _, _ in parts))
        step, ticks = nice_axis(max(totals + [avg or 0]), time_axis)
        ymax = step * ticks
        to_y = lambda v: plot.bottom() - plot.height() * v / ymax

        slot = plot.width() / 8
        if self.hover is not None:  # 悬停的那一天加个浅底
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#f3f3f6"))
            p.drawRoundedRect(QRectF(plot.left() + slot * self.hover + 4, plot.top() - 8, slot - 8, plot.height() + 34), 8, 8)

        p.setFont(font(10))
        for k in range(ticks + 1):  # 网格线和刻度
            gy = to_y(step * k)
            p.setPen(QPen(BASE if k == 0 else GRID, 1))
            p.drawLine(QPointF(plot.left(), gy), QPointF(plot.right(), gy))
            p.setPen(TEXT2)
            p.drawText(QRectF(P, gy - 8, 40, 16), Qt.AlignRight | Qt.AlignVCenter, fmt_axis(step * k, time_axis))

        bw = min(24, slot * 0.45)
        for i, (date, vals) in enumerate(zip(self.days, values)):
            cx = plot.left() + slot * (i + 0.5)
            if vals:
                base = plot.bottom()
                visible = [j for j, v in enumerate(vals) if v > 0]
                for j in visible:  # 从下往上堆，段与段之间留 2px 空隙，最上面一段顶端圆角
                    top = to_y(sum(vals[:j + 1]))
                    seg_bottom = base if j == visible[0] else base - 2
                    if seg_bottom - top < 0.5:
                        continue
                    rect = QRectF(cx - bw / 2, top, bw, seg_bottom - top)
                    p.setPen(Qt.NoPen)
                    p.setBrush(parts[j][2])
                    p.drawPath(bar_path(rect, 4 if j == visible[-1] else 0))
                    base = top
            is_today = date == datetime.date.today()
            p.setFont(font(11, is_today))
            p.setPen(TEXT if is_today else TEXT2 if vals else TEXT3)
            p.drawText(QRectF(cx - slot / 2, plot.bottom() + 6, slot, 16), Qt.AlignCenter,
                       "今天" if is_today else "周" + WEEKDAYS[date.weekday()])

        if avg is not None:  # 过去 7 天平均：虚线横穿整个图，末端标名称和数值
            ay = to_y(avg)
            pen = QPen(TEXT2, 1.5)
            pen.setDashPattern([4, 2.7])
            p.setPen(pen)
            p.drawLine(QPointF(plot.left(), ay), QPointF(plot.right(), ay))
            p.setPen(TEXT2)
            p.setFont(font(10))
            p.drawText(QRectF(plot.right() + 6, ay - 15, 64, 14), Qt.AlignLeft | Qt.AlignVCenter, "7 天平均")
            p.setFont(font(10, True))
            p.drawText(QRectF(plot.right() + 6, ay - 1, 64, 14), Qt.AlignLeft | Qt.AlignVCenter, fmt(avg))

        if self.hover is not None:
            self.draw_tooltip(p, self.hover, values[self.hover], plot, slot, to_y, parts, fmt)

    def draw_tooltip(self, p, i, vals, plot, slot, to_y, parts, fmt):
        date = self.days[i]
        title = ("今天 " if date == datetime.date.today() else "") + "%d月%d日 周%s" % (date.month, date.day, WEEKDAYS[date.weekday()])
        rows = []
        if not vals:
            rows.append((None, "没有记录", ""))
        else:
            rows += [(color, name, fmt(v)) for v, (_, name, color) in zip(vals, parts)]
            if len(parts) > 1:
                rows.append((None, "合计", fmt(sum(vals))))
        w, h = 156, 34 + 19 * len(rows)
        cx = plot.left() + slot * (i + 0.5)
        x = cx + slot / 2 if cx + slot / 2 + w < self.W - 8 else cx - slot / 2 - w
        top = to_y(sum(vals)) if vals else plot.bottom()
        y = min(max(plot.top() - 10, top - h / 2), plot.bottom() - h + 20)
        box = QRectF(x, y, w, h)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 22))
        p.drawRoundedRect(box.translated(0, 2), 8, 8)
        p.setPen(QPen(QColor("#e2e2e8"), 1))
        p.setBrush(SURFACE)
        p.drawRoundedRect(box, 8, 8)
        p.setFont(font(12, True))
        p.setPen(TEXT)
        p.drawText(QRectF(x + 12, y + 8, w - 24, 18), Qt.AlignLeft | Qt.AlignVCenter, title)
        for k, (color, name, value) in enumerate(rows):
            ry = y + 30 + k * 19
            tx = x + 12
            if color:
                p.setPen(Qt.NoPen)
                p.setBrush(color)
                p.drawRoundedRect(QRectF(tx, ry + 5, 8, 8), 2, 2)
                tx += 13
            p.setFont(font(12))
            p.setPen(TEXT2)
            p.drawText(QRectF(tx, ry, 80, 18), Qt.AlignLeft | Qt.AlignVCenter, name)
            p.setFont(font(12, True))
            p.setPen(TEXT)
            p.drawText(QRectF(x + 12, ry, w - 24, 18), Qt.AlignRight | Qt.AlignVCenter, value)
