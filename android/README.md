# Native Android sender

Framework Java UI, Android file picker, camera preview with ZXing Core for on-device QR decoding. No WebView. APK application ID: `io.github.ananduep93.dropbridge`. It works with Windows receiver v0.2.0.

To build on Linux, install a JDK and Android SDK platform 35 + Build Tools 35.0.1. Set `ANDROID_SDK_ROOT` and run `./build.sh`. The script downloads ZXing Core 3.5.3 from Maven Central and builds an aligned unsigned APK in `build/`. Use `apksigner` and your own key to install a signed build. Android requires the same signing key on subsequent updates; a differently signed build requires uninstalling the previous build.

The release APK is signed, but the private release signing key is never part of the published source or downloads.
