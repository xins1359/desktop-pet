"""模式计时、每日统计和定时提醒。不依赖 Qt，数据存成 JSON。"""
import datetime
import json
import os

MODES = {"work": "工作", "play": "娱乐", "idle": "待机"}
AWAY_AFTER = 5 * 60  # 多久没操作算离开：这段时间计入待机
KEEP_DAYS = 30       # 统计数据只保留最近这么多天
FIELDS = ("work", "play", "idle", "keys", "clicks", "water", "breaks")

REMINDERS = {
    "sit": dict(name="久坐提醒", short="活动", action="stretch", default=45,
                text="已经坐了 {m} 分钟啦\n起来走走、伸个懒腰吧~"),
    "water": dict(name="喝水提醒", short="喝水", action="sip", default=60,
                  text="该喝水啦！\n喝完点我一下，帮你记一杯~"),
    "eyes": dict(name="护眼提醒", short="护眼", action="look", default=0,
                 text="看看 6 米外的地方\n让眼睛休息 20 秒吧~"),
}
INTERVALS = (0, 20, 30, 45, 60, 90)  # 分钟，0 = 关闭


def fmt_duration(seconds):
    m = int(seconds) // 60
    return "%d时%02d分" % (m // 60, m % 60) if m >= 60 else "%d分" % m


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


class Tracker:
    def __init__(self, path):
        self.path = path
        self.data = _read(path)
        self.prune()
        self.intervals = {k: v["default"] for k, v in REMINDERS.items()}
        self.elapsed = {k: 0.0 for k in REMINDERS}
        self.ringing = []  # 已经到点、还没处理的提醒，按到点顺序
        self.away = False

    def use_path(self, path):
        """换一个保存位置：那里已有数据就接着用，没有就把当前数据存过去。返回是否沿用了已有数据。"""
        existed = os.path.exists(path)
        self.path = path
        if existed:
            self.data = _read(path)
            self.prune()
        else:
            self.save()
        return existed

    def prune(self):
        """删掉 KEEP_DAYS 天以前的数据。"""
        cutoff = (datetime.date.today() - datetime.timedelta(days=KEEP_DAYS - 1)).isoformat()
        for key in [k for k in self.data if k < cutoff]:
            del self.data[key]

    # ---------- 每日统计 ----------
    def today(self):
        day = self.data.setdefault(datetime.date.today().isoformat(), {})
        for key in FIELDS:
            day.setdefault(key, 0)
        return day

    def day(self, date):
        """某一天的数据；那天没用过就返回 None。"""
        d = self.data.get(date.isoformat())
        return {key: d.get(key, 0) for key in FIELDS} if d else None

    def add(self, field, n=1):
        self.today()[field] += n

    def average(self, value, days=7):
        """今天之前 days 天里、有记录的那些天，value(day) 的平均值；一天都没有就返回 None。"""
        today = datetime.date.today()
        vals = [value(d) for d in (self.day(today - datetime.timedelta(days=i)) for i in range(1, days + 1)) if d]
        return sum(vals) / len(vals) if vals else None

    # ---------- 模式计时 + 提醒 ----------
    def tick(self, dt, mode, idle_for):
        """每秒调用一次。返回这次到点的提醒列表。提醒是独立的计时器，不受模式和离开的影响。"""
        away = mode == "idle" or idle_for > AWAY_AFTER
        if away and not self.away and mode != "idle":
            self.add("breaks")  # 离开座位休息了一次
            moved = min(AWAY_AFTER, self.today()[mode])  # 判定离开前的那几分钟其实也不在
            self.add(mode, -moved)
            self.add("idle", moved)
        self.away = away
        self.add("idle" if away else mode, dt)
        fired = []
        for kind, minutes in self.intervals.items():
            if not minutes or kind in self.ringing:  # 响着的提醒等你处理完再开始下一轮
                continue
            self.elapsed[kind] += dt
            if self.elapsed[kind] >= minutes * 60:
                self.elapsed[kind] = 0
                self.ringing.append(kind)
                fired.append(kind)
        return fired

    def queue(self):
        """提醒队列：[(类型, 剩余秒数, 总秒数, 是否在响)]，响着的在前，其余按剩余时间排序。"""
        items = [(kind, max(0, minutes * 60 - self.elapsed[kind]), minutes * 60, kind in self.ringing)
                 for kind, minutes in self.intervals.items() if minutes or kind in self.ringing]
        return sorted(items, key=lambda item: (not item[3], item[1]))

    def set_interval(self, kind, minutes):
        self.intervals[kind], self.elapsed[kind] = minutes, 0
        if not minutes and kind in self.ringing:
            self.ringing.remove(kind)

    def finish(self, kind, repeat):
        """处理一个到点的提醒：repeat=True 重新开始一轮，否则关闭这项提醒。"""
        if kind in self.ringing:
            self.ringing.remove(kind)
        self.elapsed[kind] = 0
        if not repeat:
            self.intervals[kind] = 0

    def reminder_text(self, kind):
        return REMINDERS[kind]["text"].format(m=self.intervals[kind])

    def save(self):
        self.prune()
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)
