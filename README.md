<div align="center">
  <img src="desktop/app_icon.png" width="96" height="96" alt="AwaSign Logo" />
  <h1>AwaSign</h1>
  <p>轻量、优雅的 <strong>米游社 & 森空岛</strong> 每日自动签到多端助手（Windows 原生桌面端 + Android 原生 App + 轻量移动端 PWA）</p>
  <p>
    <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20Android%20%7C%20PWA-4285f4?style=flat-square" alt="Platform" />
    <img src="https://img.shields.io/badge/License-MIT-34d399?style=flat-square" alt="License" />
    <img src="https://img.shields.io/badge/Core-Python%20Stdlib%20%7C%20Kotlin-9b72cb?style=flat-square" alt="Tech" />
  </p>
</div>

---

## ✨ 支持游戏

| 平台 | 支持游戏 | 鉴权与特性 |
| :--- | :--- | :--- |
| **米游社（国服）** | 原神 · 崩坏：星穹铁道 · 绝区零 · 崩坏3 · 未定事件簿 · 崩坏学园2 | 内置官方直登提取 Cookie · 自动 DS 签名 · 多账号去重 |
| **森空岛（鹰角）** | 明日方舟 · 明日方舟：终末地 | 内置鹰角通行证直登 · 自动 OAuth2 鉴权与 HMAC 签名 |

## 🚀 核心特性

- **Windows 独立原生桌面端 (`desktop/`)**：基于 `pywebview` (WebView2) 与独立任务栏标识，支持深浅色主题、四语切换（简中/繁中/English/日本語）、自定义欢迎称谓、分辨率与缩放调节、开机/每日 Windows 定时任务。
- **Android 原生独立 App (`android/`)**：纯 Kotlin + 原生 WebView 打造，无需 Python 或 Termux，内置桌面端模式官方直登、自动提取凭据、原生系统文件选择器导入/导出配置。
- **零依赖移动端 PWA (`mobile_pwa/`)**：100% Python 标准库，支持在 Termux / Pydroid 3 / iOS a-Shell 或局域网运行并「添加到主屏幕」。
- **双端配置 100% 互通**：支持一键导出 `config.json`、覆盖恢复或按 UID/Token 自动去重合并账号。
- **多渠道签到推送**：可选 Server酱、PushPlus、Bark、通用 Webhook。

## 📂 仓库结构

```text
AwaSign/
├── desktop/                  # Windows 独立桌面端 + 零依赖 CLI + Inno Setup 打包脚本
├── android/                  # Android 原生 Kotlin App 工程（支持直接生成 APK）
├── mobile_pwa/               # 手机端零依赖 PWA 服务（Termux / a-Shell / 局域网）
├── docs/screenshots/         # 放置 README 界面展示截图
├── .github/workflows/        # GitHub Actions 双端自动编译与 Release 发布
├── config.example.json       # 配置文件结构示例（不含真实凭据）
├── .gitignore                # 防止 config.json 与构建缓存误提交
└── LICENSE                   # MIT 开源协议
```

## 📦 下载与使用

### 1. 直接下载安装包（推荐）
前往本仓库右侧 **[Releases](../../releases)** 页面直接下载：
- **Windows**：下载 `AwaSign_Setup.exe` 双击安装即可使用。
- **Android**：下载 `AwaSign-Android.apk` 传到手机点击安装即可使用。

### 2. 从源码运行 / 构建
- **Windows 桌面端**：进入 `desktop/`，双击 `run_gui.bat` 直接运行，或双击 `build_installer.bat` 构建独立安装程序。
- **Android App**：用 Android Studio 打开 `android/`（请确保路径不含中文），等待 Gradle Sync 完成后点击 **Build → Build APK(s)**。
- **自动发版**：推送带 `v` 前缀的标签（例如 `git tag v1.3.6 && git push origin v1.3.6`），GitHub Actions 将自动编译 Windows 与 Android 安装包并发布到 Releases。

## 🔒 隐私与免责声明

- **本地隐私**：所有账号 Cookie、Token 与个性化设置均仅保存在你本机的 `config.json` 中，程序不会向任何第三方服务器上传用户数据。
- **免责声明**：本项目仅供个人学习与自动化工具研究，与米哈游（miHoYo / HoYoverse）、鹰角网络（Hypergryph）无任何关联；请合理使用并遵守相关平台服务条款。
