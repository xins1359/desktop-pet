# -*- mode: python -*-
# PyInstaller 打包配置，build_windows.bat / build_linux.sh 会调用它。
# PySide6 默认会带上很多用不到的东西（软件 OpenGL 渲染器、QML、PDF、网络、SSL、翻译文件……），
# 这里把它们剔除，只保留 QtCore / QtGui / QtWidgets 和窗口平台插件。
import sys

WIN = sys.platform.startswith("win")

EXCLUDES = [
    "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf", "PySide6.QtOpenGL", "PySide6.QtSvg",
    "tkinter", "unittest", "pydoc", "doctest", "email", "http", "xmlrpc", "sqlite3",
    "ssl", "_ssl", "_hashlib", "bz2", "_bz2", "lzma", "_lzma",
    # 运行时用不到的标准库（被其他模块顺带引用进来的）
    "tarfile", "gzip", "pickle", "_compat_pickle", "configparser", "csv", "pprint", "calendar", "_strptime",
    "importlib.metadata", "tracemalloc", "py_compile", "getopt", "quopri", "stringprep",
]
if WIN:
    EXCLUDES += ["pynput", "unicodedata", "select", "selectors"]  # Windows 用 Raw Input，不需要 pynput

DROP = [
    "Qt6Network", "Qt6Qml", "Qt6Quick", "Qt6Pdf", "Qt6Svg", "Qt6VirtualKeyboard", "libcrypto", "libssl",
    "/translations/", "/imageformats/", "/iconengines/", "/tls/", "/generic/", "/networkinformation/",
    "/platforminputcontexts/", "qminimal", "qoffscreen", "qdirect2d",
    "wayland", "eglfs", "linuxfb", "vnc", "vkkhrdisplay",
]
if WIN:
    DROP += [
        "opengl32sw", "Qt6OpenGL",  # 20MB 的软件 OpenGL，只画 2D 用不到
        "api-ms-win-", "ucrtbase",  # 通用 C 运行库：Windows 10 起系统自带（Qt 6 本身就要求 Windows 10+）
    ]
    # VC++ 运行库在 PySide6 / shiboken6 / 根目录各带了一份，同名 DLL 进程里只会加载一次。
    # 只保留实际被加载的那份：python38.dll 加载根目录的 VCRUNTIME140，shiboken6 先于 Qt 加载 MSVCP140 和 VCRUNTIME140_1。
    DUPLICATES = {"vcruntime140_1.dll", "pyside6/vcruntime140.dll", "pyside6/vcruntime140_1.dll",
                  "pyside6/msvcp140.dll", "shiboken6/vcruntime140.dll"}
else:
    DUPLICATES = set()


def keep(entry):
    name = entry[0].replace("\\", "/")
    return not any(d in name for d in DROP) and name.lower() not in DUPLICATES


a = Analysis(
    ["pet.py"],
    datas=[("assets/icon.png", "assets")],
    hiddenimports=[] if WIN else ["pynput.keyboard._xorg", "pynput.mouse._xorg"],
    excludes=EXCLUDES,
    optimize=2,  # 去掉 docstring 和 assert，Python 代码更小
)
a.binaries = [b for b in a.binaries if keep(b)]
a.datas = [d for d in a.datas if keep(d)]

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="vibe-pet",
    console=False,
    upx=False,  # UPX 压缩的 DLL 很容易被杀毒软件误报，不用
    icon="assets/icon.ico" if WIN else None,
)
