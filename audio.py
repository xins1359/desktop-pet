"""耳机检测：Windows 读注册表音频端点，Linux 用 pactl。返回 True/False，检测不了返回 None。"""
import os
import subprocess
import sys

HEADPHONE_WORDS = ("headphone", "headset", "earphone", "earbud", "airpods", "buds", "耳机")


def _windows():
    import winreg
    base = r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render"
    form_factor = "{1da5d803-d492-4edd-8c23-e0c0ffee7f0e},0"  # 3=Headphones 5=Headset
    friendly = "{a45c254e-df1c-4efd-8020-67d146a850e0},2"
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as root:
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(root, i)
            except OSError:
                return False
            i += 1
            try:
                with winreg.OpenKey(root, sub) as dev:
                    if winreg.QueryValueEx(dev, "DeviceState")[0] & 0xF != 1:  # 1 = ACTIVE
                        continue
                    with winreg.OpenKey(dev, "Properties") as props:
                        try:
                            if winreg.QueryValueEx(props, form_factor)[0] in (3, 5):
                                return True
                        except OSError:
                            pass
                        name = str(winreg.QueryValueEx(props, friendly)[0]).lower()
                        if any(w in name for w in HEADPHONE_WORDS):
                            return True
            except OSError:
                continue


def _pactl(*args):
    env = dict(os.environ, LC_ALL="C")
    return subprocess.run(["pactl", *args], capture_output=True, text=True, env=env, timeout=3).stdout


def _linux():
    default = ""
    for line in _pactl("info").splitlines():
        if line.startswith("Default Sink:"):
            default = line.split(":", 1)[1].strip()
    sink = {}
    for line in _pactl("list", "sinks").splitlines():
        line = line.strip()
        if line.startswith("Name:"):
            if sink.get("name") == default:
                break
            sink = {"name": line.split(":", 1)[1].strip(), "text": ""}
        elif sink:
            sink["text"] += line.lower() + "\n"
    if sink.get("name") != default:
        return False
    if "bluez" in default:  # 蓝牙音频基本就是耳机
        return True
    active = [l for l in sink["text"].splitlines() if l.startswith("active port:")]
    return any(w in active[0] for w in HEADPHONE_WORDS) if active else False


def headphones_connected():
    try:
        if sys.platform.startswith("win"):
            return _windows()
        if sys.platform.startswith("linux"):
            return _linux()
    except Exception:
        pass
    return None


if __name__ == "__main__":
    print("headphones:", headphones_connected())
