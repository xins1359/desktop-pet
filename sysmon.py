"""CPU 和内存占用率。Windows 用 GetSystemTimes / GlobalMemoryStatusEx，Linux 读 /proc，不需要额外依赖。"""
import sys


class SysMon:
    def __init__(self):
        self.last = None  # 上一次的 (空闲时间, 总时间)
        self.sample()     # 先记一次，第一次真正读数时 CPU 就有对比数据，不会显示成 0

    def sample(self):
        """返回 (CPU%, 内存%)；还没有对比数据时 CPU 返回 0。读取失败返回 None。"""
        try:
            idle, total = _cpu_times()
            mem = _mem_percent()
        except Exception:
            return None
        cpu = 0.0
        if self.last and total > self.last[1]:
            cpu = 100.0 * (1 - (idle - self.last[0]) / (total - self.last[1]))
        self.last = (idle, total)
        return max(0.0, min(100.0, cpu)), mem


if sys.platform.startswith("win"):
    import ctypes
    from ctypes import wintypes as wt

    class _FILETIME(ctypes.Structure):
        _fields_ = [("lo", wt.DWORD), ("hi", wt.DWORD)]

    class _MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [("dwLength", wt.DWORD), ("dwMemoryLoad", wt.DWORD)] + \
                   [(name, ctypes.c_ulonglong) for name in ("total", "avail", "total_page", "avail_page",
                                                            "total_virtual", "avail_virtual", "avail_ext")]

    def _cpu_times():
        idle, kernel, user = _FILETIME(), _FILETIME(), _FILETIME()
        ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user))
        value = lambda f: f.hi << 32 | f.lo
        return value(idle), value(kernel) + value(user)  # kernel 时间里已经包含了空闲时间

    def _mem_percent():
        st = _MEMORYSTATUSEX(dwLength=ctypes.sizeof(_MEMORYSTATUSEX))
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
        return 100.0 * (1 - st.avail / st.total)
else:
    def _cpu_times():
        with open("/proc/stat") as f:
            fields = [int(v) for v in f.readline().split()[1:9]]
        return fields[3] + fields[4], sum(fields)  # idle + iowait

    def _mem_percent():
        info = {}
        with open("/proc/meminfo") as f:
            for line in f:
                key, value = line.split(":", 1)
                info[key] = int(value.split()[0])
        return 100.0 * (1 - info["MemAvailable"] / info["MemTotal"])
