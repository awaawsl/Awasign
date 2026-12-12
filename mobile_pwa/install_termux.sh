#!/data/data/com.termux/files/usr/bin/bash
set -e

echo "============================================"
echo "  ✨ AwaSign Mobile · Termux 一键安装"
echo "============================================"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[1/3] 正在安装 Python（零第三方依赖）..."
  pkg update -y && pkg install -y python
else
  echo "[1/3] 已检测到 Python3: $(python3 --version)"
fi

TARGET_DIR="$HOME/AwaSignMobile"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "[2/3] 正在部署到 $TARGET_DIR ..."
mkdir -p "$TARGET_DIR"
cp -f "$SCRIPT_DIR/auto_checkin.py" "$TARGET_DIR/"
cp -f "$SCRIPT_DIR/awa_sign_mobile.py" "$TARGET_DIR/"
[ -f "$SCRIPT_DIR/app_icon.png" ] && cp -f "$SCRIPT_DIR/app_icon.png" "$TARGET_DIR/"
[ -f "$SCRIPT_DIR/config.json" ] && [ ! -f "$TARGET_DIR/config.json" ] && cp "$SCRIPT_DIR/config.json" "$TARGET_DIR/"

echo "[3/3] 创建快捷命令 awasign ..."
mkdir -p "$PREFIX/bin"
cat > "$PREFIX/bin/awasign" << 'EOF'
#!/data/data/com.termux/files/usr/bin/bash
cd "$HOME/AwaSignMobile"
exec python3 awa_sign_mobile.py "$@"
EOF
chmod +x "$PREFIX/bin/awasign"

echo ""
echo "✅ 安装完成！以后在 Termux 中直接输入以下命令即可启动："
echo "   awasign"
echo ""
echo "启动后在手机浏览器打开 http://127.0.0.1:8765 ，"
echo "点击浏览器菜单「添加到主屏幕」即可像原生 App 一样全屏使用！"
