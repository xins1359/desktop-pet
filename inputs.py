"""键鼠输入源。

Windows 用 Raw Input：不受低级钩子超时、被游戏截获的影响，还能拿到游戏锁定光标时的鼠标位移。
Linux 用 pynput（X11）。

事件统一放进队列：
    ("key", pos, label, down)   pos 是迷你键盘上的键位，label 是显示文字
    ("button", name, down)      name: left / right / middle
    ("wheel",)
    ("move", dx, dy)            鼠标相对位移（像素）
"""
import os
import sys
import threading

from scene import KEY_RECTS, ROWS

SHIFTED = dict(zip('~!@#$%^&*()_+{}|:"<>?', "`1234567890-=[]\\;',./"))
SHIFT_OF = {v: k for k, v in SHIFTED.items()}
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


def key_info(name, char):
    """(按键名, 字符) -> (迷你键盘上的位置, 显示文字)"""
    if char:
        label, pos = char, SHIFTED.get(char, char.lower())
    else:
        label = LABELS.get(name, name.upper() if len(name) <= 3 else name.replace("_", " ").title())
        pos = name
        if name[0] == "f" and name[1:].isdigit():
            pos = ROWS[0][min(int(name[1:]), 13)][0]
    pos = ALIAS.get(pos, pos)
    return (pos if pos in KEY_RECTS else "space"), label


def start(put):
    """启动输入监听，put 是线程安全的回调（例如 queue.put）。"""
    if sys.platform.startswith("win"):
        threading.Thread(target=_RawInput(put).run, daemon=True).start()
    else:
        _start_pynput(put)


# ---------------- Linux: pynput ----------------
def _start_pynput(put):
    from pynput import keyboard, mouse

    def split(k):
        if isinstance(k, keyboard.Key):
            return k.name, None
        ch, vk = getattr(k, "char", None), getattr(k, "vk", None)
        if not (ch and ch.isprintable()):  # 按住 Ctrl 时 char 可能是控制字符，用 vk 还原
            ch = chr(vk).lower() if vk and (48 <= vk <= 57 or 65 <= vk <= 90 or 97 <= vk <= 122) else "?"
        return None, ch

    last = []

    def on_move(x, y):
        if last:
            put(("move", x - last[0], y - last[1]))
        last[:] = [x, y]

    listeners = [
        keyboard.Listener(on_press=lambda k: put(("key",) + key_info(*split(k)) + (True,)),
                          on_release=lambda k: put(("key",) + key_info(*split(k)) + (False,))),
        mouse.Listener(on_move=on_move,
                       on_click=lambda x, y, b, p: put(("button", b.name, p)),
                       on_scroll=lambda x, y, dx, dy: put(("wheel",))),
    ]
    for listener in listeners:
        listener.daemon = True
        listener.start()


# ---------------- Windows: Raw Input ----------------
VK_NAMES = {
    0x08: "backspace", 0x09: "tab", 0x0D: "enter", 0x14: "caps_lock", 0x1B: "esc", 0x20: "space",
    0x21: "page_up", 0x22: "page_down", 0x23: "end", 0x24: "home", 0x25: "left", 0x26: "up",
    0x27: "right", 0x28: "down", 0x2C: "print_screen", 0x2D: "insert", 0x2E: "delete",
    0x5B: "cmd", 0x5C: "cmd_r", 0x5D: "menu",
}
VK_CHARS = {0xBA: ";", 0xBB: "=", 0xBC: ",", 0xBD: "-", 0xBE: ".", 0xBF: "/", 0xC0: "`",
            0xDB: "[", 0xDC: "\\", 0xDD: "]", 0xDE: "'"}
NUMPAD = {0x6A: "*", 0x6B: "+", 0x6D: "-", 0x6E: ".", 0x6F: "/"}
MOUSE_BITS = ((0x01, "left", True), (0x02, "left", False), (0x04, "right", True), (0x08, "right", False),
              (0x10, "middle", True), (0x20, "middle", False))


class _RawInput:
    def __init__(self, put):
        self.put = put
        self.shift = set()
        self.caps = False
        self.abs_last = None

    def vk_key(self, vk, make, e0):
        """虚拟键码 -> (按键名, 字符)；不认识的键返回 None。"""
        if vk == 0x10:
            return ("shift_r" if make == 0x36 else "shift"), None
        if vk == 0x11:
            return ("ctrl_r" if e0 else "ctrl_l"), None
        if vk == 0x12:
            return ("alt_r" if e0 else "alt_l"), None
        if vk in VK_NAMES:
            return VK_NAMES[vk], None
        if 0x70 <= vk <= 0x87:
            return "f%d" % (vk - 0x6F), None
        if 0x41 <= vk <= 0x5A:
            c = chr(vk)
            return None, c if bool(self.shift) != self.caps else c.lower()
        if 0x60 <= vk <= 0x69:
            return None, str(vk - 0x60)
        if vk in NUMPAD:
            return None, NUMPAD[vk]
        if 0x30 <= vk <= 0x39 or vk in VK_CHARS:
            c = VK_CHARS.get(vk) or chr(vk)
            return None, SHIFT_OF.get(c, c) if self.shift else c
        return None

    def run(self):
        import ctypes
        from ctypes import wintypes as wt

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                        ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
                        ("lpszClassName", wt.LPCWSTR)]

        class RAWINPUTDEVICE(ctypes.Structure):
            _fields_ = [("usUsagePage", wt.USHORT), ("usUsage", wt.USHORT), ("dwFlags", wt.DWORD),
                        ("hwndTarget", wt.HWND)]

        class RAWINPUTHEADER(ctypes.Structure):
            _fields_ = [("dwType", wt.DWORD), ("dwSize", wt.DWORD), ("hDevice", wt.HANDLE), ("wParam", wt.WPARAM)]

        class RAWMOUSE(ctypes.Structure):
            _fields_ = [("usFlags", wt.USHORT), ("_pad", wt.USHORT), ("usButtonFlags", wt.USHORT),
                        ("usButtonData", ctypes.c_short), ("ulRawButtons", wt.ULONG), ("lLastX", wt.LONG),
                        ("lLastY", wt.LONG), ("ulExtraInformation", wt.ULONG)]

        class RAWKEYBOARD(ctypes.Structure):
            _fields_ = [("MakeCode", wt.USHORT), ("Flags", wt.USHORT), ("Reserved", wt.USHORT),
                        ("VKey", wt.USHORT), ("Message", wt.UINT), ("ExtraInformation", wt.ULONG)]

        class RAWDATA(ctypes.Union):
            _fields_ = [("mouse", RAWMOUSE), ("keyboard", RAWKEYBOARD)]

        class RAWINPUT(ctypes.Structure):
            _fields_ = [("header", RAWINPUTHEADER), ("data", RAWDATA)]

        user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        user32.DefWindowProcW.restype = LRESULT
        user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
        user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                           ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
        user32.CreateWindowExW.restype = wt.HWND
        user32.RegisterRawInputDevices.argtypes = [ctypes.POINTER(RAWINPUTDEVICE), wt.UINT, wt.UINT]
        user32.GetRawInputData.argtypes = [wt.HANDLE, wt.UINT, wt.LPVOID, ctypes.POINTER(wt.UINT), wt.UINT]
        user32.GetRawInputData.restype = wt.UINT
        user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
        user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
        kernel32.GetModuleHandleW.restype = wt.HMODULE

        WM_INPUT, RID_INPUT, RIM_TYPEMOUSE = 0x00FF, 0x10000003, 0
        RIDEV_INPUTSINK = 0x00000100  # 窗口不在前台也接收输入
        buf = RAWINPUT()
        header_size = ctypes.sizeof(RAWINPUTHEADER)
        screen_w = user32.GetSystemMetrics(78) or 1920  # SM_CXVIRTUALSCREEN
        screen_h = user32.GetSystemMetrics(79) or 1080
        self.caps = bool(user32.GetKeyState(0x14) & 1)

        def wndproc(hwnd, msg, wparam, lparam):
            if msg == WM_INPUT:
                size = wt.UINT(ctypes.sizeof(buf))
                if user32.GetRawInputData(lparam, RID_INPUT, ctypes.byref(buf), ctypes.byref(size), header_size) != 0xFFFFFFFF:
                    try:
                        if buf.header.dwType == RIM_TYPEMOUSE:
                            self.on_mouse(buf.data.mouse, screen_w, screen_h)
                        else:
                            self.on_keyboard(buf.data.keyboard)
                    except Exception:
                        pass
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._proc = WNDPROC(wndproc)  # 保持引用，防止被回收
        hinst = kernel32.GetModuleHandleW(None)
        wc = WNDCLASSW(lpfnWndProc=self._proc, hInstance=hinst, lpszClassName="VibePetRawInput")
        user32.RegisterClassW(ctypes.byref(wc))
        hwnd = user32.CreateWindowExW(0, "VibePetRawInput", "", 0, 0, 0, 0, 0, wt.HWND(-3), None, hinst, None)  # HWND_MESSAGE
        devices = (RAWINPUTDEVICE * 2)(RAWINPUTDEVICE(1, 6, RIDEV_INPUTSINK, hwnd),   # 键盘
                                       RAWINPUTDEVICE(1, 2, RIDEV_INPUTSINK, hwnd))   # 鼠标
        if not user32.RegisterRawInputDevices(devices, 2, ctypes.sizeof(RAWINPUTDEVICE)):
            print("RegisterRawInputDevices failed:", ctypes.get_last_error(), file=sys.stderr)
            return
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.DispatchMessageW(ctypes.byref(msg))

    def on_keyboard(self, kb):
        vk, down, e0 = kb.VKey, not (kb.Flags & 1), bool(kb.Flags & 2)
        if vk == 0xFF:  # 扩展键序列里的假按键
            return
        if vk == 0x10:
            (self.shift.add if down else self.shift.discard)(kb.MakeCode)
        elif vk == 0x14 and down:
            self.caps = not self.caps
        key = self.vk_key(vk, kb.MakeCode, e0)
        if key:
            self.put(("key",) + key_info(*key) + (down,))

    def on_mouse(self, m, screen_w, screen_h):
        if m.usFlags & 1:  # 绝对坐标（远程桌面、虚拟机、数位板）
            x, y = m.lLastX, m.lLastY
            dx = dy = 0
            if self.abs_last:
                dx = (x - self.abs_last[0]) * screen_w / 65535
                dy = (y - self.abs_last[1]) * screen_h / 65535
            self.abs_last = (x, y)
        else:
            dx, dy = m.lLastX, m.lLastY
        if dx or dy:
            self.put(("move", dx, dy))
        flags = m.usButtonFlags
        for bit, name, down in MOUSE_BITS:
            if flags & bit:
                self.put(("button", name, down))
        if flags & 0x400:
            self.put(("wheel",))


# ---------------- Windows: 管理员权限 ----------------
def is_admin():
    if not sys.platform.startswith("win"):
        return True
    import ctypes
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def restart_as_admin():
    """以管理员身份重新启动自己，成功返回 True（调用方随后退出）。"""
    import ctypes
    import subprocess
    if getattr(sys, "frozen", False):
        args = sys.argv[1:]
    else:
        args = [os.path.abspath(sys.argv[0])] + sys.argv[1:]
    exe = sys.executable.replace("python.exe", "pythonw.exe") if not getattr(sys, "frozen", False) else sys.executable
    if not os.path.exists(exe):
        exe = sys.executable
    return ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, subprocess.list2cmdline(args), None, 1) > 32


_win = None


def _api():
    """Windows API 的函数声明只做一次（这些函数每秒都要调用）。"""
    global _win
    if _win is None:
        import ctypes
        from ctypes import wintypes as wt

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]

        user32 = ctypes.windll.user32
        user32.GetForegroundWindow.restype = wt.HWND
        user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
        user32.MonitorFromWindow.restype = wt.HANDLE
        ctypes.windll.kernel32.OpenProcess.restype = wt.HANDLE
        _win = dict(ctypes=ctypes, wt=wt, MONITORINFO=MONITORINFO, user32=user32)
    return _win


def _foreground():
    return _api()["user32"].GetForegroundWindow()


def foreground_fullscreen():
    """前台窗口是否铺满了整个屏幕（游戏、全屏视频），用于自动切到娱乐模式。仅 Windows。"""
    if not sys.platform.startswith("win"):
        return False
    api = _api()
    ctypes, wt, user32, MONITORINFO = api["ctypes"], api["wt"], api["user32"], api["MONITORINFO"]
    hwnd = _foreground()
    if not hwnd:
        return False
    cls = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, cls, 64)
    if cls.value in ("Progman", "WorkerW", "Shell_TrayWnd"):  # 桌面和任务栏
        return False
    rect = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    if not user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(info)):
        return False
    m = info.rcMonitor
    return rect.left <= m.left and rect.top <= m.top and rect.right >= m.right and rect.bottom >= m.bottom


def foreground_elevated():
    """前台窗口所属进程的权限比当前进程高时返回它的 pid，否则返回 None。
    权限高的窗口（多数游戏、任务管理器）在前台时，普通权限的程序收不到键鼠输入。"""
    api = _api()
    ctypes, wt = api["ctypes"], api["wt"]
    user32, kernel32, advapi32 = api["user32"], ctypes.windll.kernel32, ctypes.windll.advapi32
    hwnd = _foreground()
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not hwnd or not pid.value or pid.value == os.getpid():
        return None
    proc = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not proc:
        return pid.value  # 连查询都不让，多半是高权限或受保护的进程
    try:
        token = wt.HANDLE()
        if not advapi32.OpenProcessToken(proc, 0x0008, ctypes.byref(token)):  # TOKEN_QUERY
            return pid.value
        try:
            elevated, size = wt.DWORD(), wt.DWORD()
            advapi32.GetTokenInformation(token, 20, ctypes.byref(elevated), 4, ctypes.byref(size))  # TokenElevation
            return pid.value if elevated.value else None
        finally:
            kernel32.CloseHandle(token)
    finally:
        kernel32.CloseHandle(proc)
