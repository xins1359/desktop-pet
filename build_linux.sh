#!/usr/bin/env bash
# 在 Linux 上打包 dist/vibe-pet（使用独立虚拟环境 .build-venv）
set -euo pipefail
cd "$(dirname "$0")"

[ -x .build-venv/bin/python ] || python3 -m venv .build-venv
PY=.build-venv/bin/python
$PY -m pip install -r requirements.txt pyinstaller
$PY make_icon.py
$PY -m PyInstaller --noconfirm --clean --onefile --windowed --name vibe-pet \
    --add-data "assets/icon.png:assets" \
    --hidden-import pynput.keyboard._xorg --hidden-import pynput.mouse._xorg \
    pet.py

# Linux 可执行文件本身不带图标，通过 .desktop 文件显示图标
cp assets/icon.png dist/vibe-pet.png
cat > dist/vibe-pet.desktop <<EOF
[Desktop Entry]
Type=Application
Name=Vibe Pet
Comment=Desktop pet that mirrors your keyboard and mouse
Exec=$PWD/dist/vibe-pet
Icon=$PWD/dist/vibe-pet.png
Terminal=false
Categories=Utility;
EOF
chmod +x dist/vibe-pet dist/vibe-pet.desktop

echo
echo "完成: dist/vibe-pet"
echo "安装到应用菜单: cp dist/vibe-pet.desktop ~/.local/share/applications/"
