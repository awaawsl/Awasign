# AwaSign Android 原生安装包工程（直接安装即用 APK）

本工程是 **纯原生 Kotlin + Android WebView** 实现的 **AwaSign Android App**（无需 Python / Termux / 电脑服务端，安装生成的 `AwaSign-Android.apk` 后即可在手机上直接打开使用）。

## 内置功能
- 完整图形化移动端界面（Obsidian 深色/浅色主题、启动动画、底部四栏导航、四语切换、自定义称谓、关于页面）
- 原生 Kotlin 签到内核：支持米游社（原神、星穹铁道、绝区零、崩坏3、未定事件簿、崩坏学园2）与森空岛（明日方舟、明日方舟：终末地）
- 内置官方登录弹窗（自动捕获登录态 Cookie / Token）
- 调用 Android 原生文件选择器导出/覆盖导入/合并导入 `config.json`（与 Windows 桌面版 100% 互通）

## 如何获得可直接安装的 `AwaSign-Android.apk`

### 方式一：GitHub Actions 云端一键构建（推荐，无需安装 Android Studio）
1. 在 GitHub 新建一个私有或公开仓库，将本压缩包解压后的全部文件（包含 `.github/workflows/build_apk.yml`）上传到仓库根目录。
2. 打开仓库顶部的 **Actions** 页面 → 选择 **Build AwaSign Android APK** → 点击 **Run workflow**。
3. 等待约 2 分钟构建完成后，在页面底部 **Artifacts** 下载 **`AwaSign-Android-APK`**，解压出 `AwaSign-Android.apk` 传到 Android 手机点击安装即可！

### 方式二：本机 Android Studio 构建
1. 用 **Android Studio** 打开本解压目录。
2. 菜单栏点击 **Build → Build Bundle(s) / APK(s) → Build APK(s)**，生成的 APK 位于 `app/build/outputs/apk/debug/app-debug.apk`。
