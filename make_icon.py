"""生成应用图标 assets/icon.png 和 assets/icon.ico（戴耳机的小猫头像），复用 scene.py 的绘制代码。"""
import os
import struct
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # 打包机上可能没有显示器

from PySide6.QtCore import QBuffer, QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter

from scene import HEAD, Scene

SIZES = (16, 24, 32, 48, 64, 128, 256)


def render(size):
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 256, size / 256)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 214, 170))
    p.drawRoundedRect(QRectF(8, 8, 240, 240), 56, 56)
    scene = Scene("cat")
    scene.init_mode("play")  # 不戴工作模式的眼镜
    scene.hp, scene.eye = 1.0, QPointF(0, 1)
    p.translate(128, 140)
    p.scale(1.55, 1.55)
    p.translate(-HEAD)
    scene.draw_head(p, 0.0)
    p.end()
    return img


def png_bytes(img):
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QBuffer.WriteOnly)
    img.save(buf, "PNG")
    return bytes(data)


def main():
    QGuiApplication(sys.argv)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
    os.makedirs(out, exist_ok=True)
    render(256).save(os.path.join(out, "icon.png"))
    # ICO 文件：头部 + 目录项 + 内嵌 PNG
    blobs = [png_bytes(render(s)) for s in SIZES]
    offset = 6 + 16 * len(SIZES)
    head = struct.pack("<HHH", 0, 1, len(SIZES))
    for size, blob in zip(SIZES, blobs):
        head += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
    with open(os.path.join(out, "icon.ico"), "wb") as f:
        f.write(head + b"".join(blobs))
    print("icon ->", out)


if __name__ == "__main__":
    main()
