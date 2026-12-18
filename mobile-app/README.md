# Android 端 · 调试版

Android 端用 WebView 加载同一套网页，并提供相机、文件选择等原生交互。先按[主说明](../README.md)启动 API 和 Vite。

1. 在 Android Studio 安装 Android SDK 34、JDK 17 和 API 24 以上的模拟器。项目使用 Android Gradle Plugin 8.5.2。此包仅含 wrapper 配置，可使用本机 Gradle 8.7 在本目录执行下方命令生成启动脚本。
2. 在 Android Studio 打开 mobile-app 并同步 Gradle，选择 app 和模拟器运行。
3. 首次启动填写 http://10.0.2.2:5173/ ，该地址从标准 Android 模拟器访问开发机。若 Vite 使用了其他端口，请一并调整。长按页面可重新设置地址。

```powershell
gradle wrapper --gradle-version 8.7
.\gradlew.bat :app:assembleDebug
```

调试包在 app/build/outputs/apk/debug/。HTTP 调试下摄像头可能受 WebView 限制，可选文件上传。实时拍摄请用受信任的 HTTPS 地址。仅在本机调试时使用 HTTP，勿加载来源不明的页面。此版本未附签名文件或预编译 APK。
