# AwaSign Mobile · 手机端使用指南

**AwaSign Mobile** 是为手机触屏设计的独立轻量 PWA 版本，采用 **100% Python 标准库（零第三方依赖）**，与 Windows 桌面版 **AwaSign** 100% 共用 `config.json` 配置格式。

## 方式一：Android 手机本地独立运行（推荐，无需电脑）

### 方法 A：使用 Termux（免费开源）
1. 在手机上安装 **Termux**（推荐从 F-Droid 或 GitHub 下载）。
2. 将 `AwaSign_Mobile.zip` 解压到手机目录（例如 `/sdcard/Download/AwaSign_Mobile`）。
3. 打开 Termux，依次执行：
   ```bash
   termux-setup-storage
   cd /sdcard/Download/AwaSign_Mobile
   bash install_termux.sh
   ```
4. 安装完成后，随时输入 `awasign` 启动服务，并在手机浏览器打开 `http://127.0.0.1:8765`。
5. 点击浏览器右上角菜单 → **「添加到主屏幕」**，桌面就会出现 **AwaSign** 图标，点开即全屏手机 App 体验！

### 方法 B：使用 Pydroid 3
1. 解压后用 **Pydroid 3** 打开 `awa_sign_mobile.py` 直接点击运行。
2. 手机浏览器打开 `http://127.0.0.1:8765` 并添加到主屏幕即可。

---

## 方式二：iPhone / iPad（iOS）

- **本地运行（无需电脑）**：安装免费开源终端 **a-Shell**，将解压目录放入 a-Shell，运行 `python3 awa_sign_mobile.py`，Safari 打开 `http://127.0.0.1:8765` → 点击底部分享按钮 → **「添加到主屏幕」**。
- **局域网直连（零安装）**：在同 Wi-Fi 的电脑上双击 `run_mobile_lan.bat`，用 iPhone Safari 打开终端显示的 `http://<电脑IP>:8765` → **「添加到主屏幕」**。

---

## 快速同步电脑版账号

1. 在 Windows 桌面版 AwaSign → **「设置与定时」** → 点击 **「📤 导出配置文件」**，把 `AwaSign_config_YYYYMMDD.json` 传到手机。
2. 打开手机端 AwaSign → **「账号」** 或 **「设置」** → 点击 **「📥 导入电脑版配置 / 覆盖导入 / 合并账号」** 选择该文件即可 1 秒完成全部账号迁移。
