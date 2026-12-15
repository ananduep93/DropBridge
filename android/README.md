# Native Android sender

Framework Java UI, Android file picker, camera preview with ZXing Core for on-device QR decoding. No WebView. APK application ID: `io.github.ananduep93.dropbridge`. It works with Windows receiver v0.3.0.

To build on Linux, install a JDK and Android SDK platform 35 + Build Tools 35.0.1. Set `ANDROID_SDK_ROOT` and run `./build.sh`. The script downloads ZXing Core 3.5.3 from Maven Central, checks its SHA-256, and builds an aligned unsigned APK in `build/`. Use `apksigner` and your own key to install a signed build. Android requires the same signing key on subsequent updates; a differently signed build requires uninstalling the previous build.

GitHub Actions builds the APK on every push and pull request, and signs it with your own key when you push a version tag.

## Set up your signing key (once)

Android only installs an update when it is signed with the same key as the installed app, so keep this key safe and backed up. Never commit it: `.gitignore` already skips `*.jks`.

1. Make the key. `keytool` comes with any JDK or Android Studio. Pick a strong password and remember it:

   ```
   keytool -genkeypair -v -keystore dropbridge-release.jks -alias dropbridge -keyalg RSA -keysize 3072 -validity 10000
   ```

2. Copy the key file as text. In PowerShell, in the folder with the file:

   ```
   [Convert]::ToBase64String([IO.File]::ReadAllBytes("dropbridge-release.jks")) | Set-Clipboard
   ```

3. On GitHub, open the repository's **Settings → Secrets and variables → Actions → New repository secret** and add:
   - `ANDROID_KEYSTORE_BASE64`: paste the text from step 2
   - `ANDROID_KEYSTORE_PASSWORD`: the password from step 1
   - `ANDROID_KEY_ALIAS`: `dropbridge`
   - `ANDROID_KEY_PASSWORD`: the same password (keytool uses one password for both)

4. To release, push a tag such as `git tag v0.3.0` then `git push origin v0.3.0`. Actions builds and signs the APK, builds the Windows ZIP, and makes a **draft** release. Check it, then publish it on GitHub.

v0.2.0 was signed with a key that isn't in this repository, so phones with v0.2.0 must uninstall it once before installing a build signed with your key.
