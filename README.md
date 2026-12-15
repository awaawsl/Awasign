&lt;div align=&quot;center&quot;&gt;
  &lt;img src=&quot;desktop/app_icon.png&quot; width=&quot;96&quot; height=&quot;96&quot; alt=&quot;AwaSign Logo&quot; /&gt;
  &lt;h1&gt;AwaSign&lt;/h1&gt;
  &lt;p&gt;轻量、优雅的 &lt;strong&gt;米游社 &amp; 森空岛&lt;/strong&gt; 每日自动签到多端助手（Windows 原生桌面端 + Android 原生 App + 轻量移动端 PWA）&lt;/p&gt;
  &lt;p&gt;
    &lt;img src=&quot;https://img.shields.io/badge/Version-v1.3.7-8ab4f8?style=flat-square&quot; alt=&quot;Version&quot; /&gt;
    &lt;img src=&quot;https://img.shields.io/badge/Platform-Windows%20%7C%20Android%20%7C%20PWA-4285f4?style=flat-square&quot; alt=&quot;Platform&quot; /&gt;
    &lt;img src=&quot;https://img.shields.io/badge/Core-Python%20Stdlib%20%7C%20Kotlin-9b72cb?style=flat-square&quot; alt=&quot;Tech&quot; /&gt;
    &lt;img src=&quot;https://img.shields.io/badge/License-MIT-34d399?style=flat-square&quot; alt=&quot;License&quot; /&gt;
  &lt;/p&gt;
&lt;/div&gt;

---

## ✨ 支持范围

| 平台 | 游戏每日签到 | 社区 / 平台签到 | 鉴权与特性 |
| :--- | :--- | :--- | :--- |
| **米游社（国服）** | 原神 · 崩坏：星穹铁道 · 绝区零 · 崩坏3 · 未定事件簿 · 崩坏学园2 | **社区版区打卡（米游币）**：原神 · 星穹铁道 · 绝区零 · 崩坏3 · 未定事件簿 · 崩坏学园2 · **大别野** | 官方 Passport App 扫码一键获取 `stoken` · 新版 `ma-cn-session/app/exchange` 自动刷新 `cookie_token_v2` · 自动 DS / DS2 签名 · 多账号去重 |
| **森空岛（鹰角）** | 明日方舟 · 明日方舟：终末地 | **森空岛登岛检票（积分签到）**：明日方舟 · 明日方舟：终末地 | 内置鹰角通行证登录 · 自动 OAuth2 鉴权与 HMAC-SHA256 签名 · 支持独立开关 |

---

## 🚀 核心特性

- **Windows 独立原生桌面端 (`desktop/`)**
  - 基于 `pywebview` (WebView2) 构建，支持深浅色主题、四语切换（简体中文 / 繁體中文 / English / 日本語）、自定义欢迎称谓、窗口分辨率与缩放调节。
  - 支持米游社官方 Passport App 扫码登录与森空岛官方登录，内置 Windows 定时任务一键配置与启动自动签到。
- **Android 原生独立 App (`android/`)**
  - 纯 Kotlin + 原生 WebView 打造，零第三方网络/二维码依赖，无需安装 Python 或 Termux。
  - 内置**米游社扫码登录（含 `stoken`）**与单台手机「截屏 → 米游社相册扫码」引导，同时保留网页登录与原生系统文件选择器导入/导出配置。
- **零依赖 CLI & 移动端 PWA (`mobile_pwa/`)**
  - 核心签到引擎 100% 使用 Python 标准库，可在 Windows / Linux / Termux / Pydroid 3 / iOS a-Shell / 青龙面板 / GitHub Actions 中直接运行。
- **自动凭据续期与多端互通**
  - 签到时如检测到 `cookie_token_v2` 缺失或过期（`retcode=-100`），会自动使用本地 `stoken` 通过官方新接口刷新并重试，无需频繁重新登录。
  - Windows 与 Android 共用同一套 `config.json` 格式，支持一键导出、覆盖恢复与按账号去重合并。
- **多渠道结果推送（可选）**
  - 支持 Server酱、PushPlus、Bark 以及通用 Webhook（自动适配飞书、钉钉、企业微信、Discord）。

---

## 📦 下载与使用

### 1. 直接下载安装包（推荐）
前往本仓库右侧 **[Releases](https://www.google.com/search?q=..%2F..%2Freleases)** 页面下载最新版本：
- **Windows**：下载 `AwaSign_Setup.exe` 双击安装即可使用。
- **Android**：下载 `AwaSign-Android.apk` 安装到手机即可使用。

### 2. 登录方式说明（米游社）

| 登录方式 | 游戏每日签到 | 社区版区打卡（米游币） | 说明 |
| :--- | :---: | :---: | :--- |
| **扫码登录（推荐）** | ✅ | ✅ | 调用米游社 Passport App 扫码接口，一步获取 `stoken`、`mid` 与 `cookie_token_v2`；Android 单台手机可先截屏二维码，再在米游社 App「扫一扫 → 相册」中识别确认。 |
| **网页登录** | ✅ | ⏭️ 自动跳过 | 仅获取网页端 `cookie_token_v2`（不含 `stoken`），版区打卡将自动跳过且不影响游戏每日签到。 |

> 同一账号若此前已通过网页登录添加，再次使用扫码登录时会自动原地合并升级补齐 `stoken`，不会产生重复账号。

### 3. 命令行 / 源码运行

#### Windows 桌面端
进入 `desktop/` 目录：
- 双击 `run_gui.bat` 启动图形界面；
- 双击 `build_installer.bat` 构建独立安装程序（需已安装 Python、PyInstaller 与 Inno Setup）。

#### 纯命令行模式（无 GUI / 服务器 / 定时任务）
```bash
cd desktop
python3 auto_checkin.py --init             # 生成 config.json 配置模板
python3 auto_checkin.py                    # 执行全部已启用平台签到
python3 auto_checkin.py --only mys         # 仅执行米游社签到（含版区打卡）
python3 auto_checkin.py --only skland      # 仅执行森空岛签到（含登岛检票）
```

同时支持通过环境变量 `MYS_COOKIES`、`SKLAND_TOKENS`、`SERVERCHAN_KEY`、`PUSHPLUS_TOKEN`、`BARK_URL`、`WEBHOOK_URL` 注入配置。

#### Android 源码构建
使用 Android Studio 打开 `android/` 目录（确保本地路径不含中文），等待 Gradle Sync 完成后点击 **Build → Build APK(s)**。

#### GitHub Actions 自动发版
推送带 `v` 前缀的 Git 标签即可触发云端自动编译 `AwaSign_Setup.exe` 与 `AwaSign-Android.apk` 并发布到 GitHub Releases：
```bash
git tag -a v1.3.7 -m "v1.3.7 release"
git push origin v1.3.7
```

---

## ⚙️ 配置文件说明

参考根目录 [config.example.json](https://www.google.com/search?q=config.example.json)，主要新增与常用开关如下：

```json
{
  "mihoyo": {
    "enabled": true,
    "games": ["genshin", "starrail", "zzz", "bh3", "nxx"],
    "bbs_signin_enabled": true,
    "bbs_forums": ["genshin", "starrail", "zzz", "bh3", "nxx", "dby"],
    "accounts": []
  },
  "skland": {
    "enabled": true,
    "games": ["arknights", "endfield"],
    "score_checkin_enabled": true,
    "accounts": []
  }
}
```

---

## 📂 仓库结构

```text
AwaSign/
├── desktop/                  # Windows 原生桌面端 + 零依赖 CLI + Inno Setup 打包脚本
├── android/                  # Android 原生 Kotlin App 工程（含内置扫码登录模块）
├── mobile_pwa/               # 移动端零依赖 PWA 服务（Termux / a-Shell / 局域网）
├── docs/screenshots/         # 界面展示截图目录
├── .github/workflows/        # GitHub Actions 双端自动编译与 Release 发布
├── config.example.json       # 配置文件结构示例（不含真实凭据）
├── .gitignore                # 防止 config.json 与构建产物误提交
└── LICENSE                   # MIT 开源协议
```

---

## 🔒 隐私与免责声明

- **本地隐私**：所有账号 Cookie、`stoken`、Token 与个性化设置均仅存储在本地 `config.json` 中，除官方签到/鉴权与用户自填的推送通知接口外，程序不会向任何第三方服务器发送数据。
- **免责声明**：本项目仅供个人学习与自动化工具研究，与米哈游（miHoYo / HoYoverse）、鹰角网络（Hypergryph）无任何关联；请合理使用并遵守各平台服务条款。
