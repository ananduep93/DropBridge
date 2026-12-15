# DropBridge

Send a file from Android to Windows on trusted Wi-Fi. Scan the laptop's QR code from the native Android app, select one file, and send it to the Windows inbox. No cloud service, accounts, or phone browser.

## Start here

Version 0.3.0 is signed with a new key, so remove v0.2.0 from your phone before installing it. From 0.3.0 on, the Android app updates itself from the GitHub releases page (see `android/README.md`).


1. Download `DropBridge-Android.apk` and `DropBridge-Windows.zip` from Releases.
2. Extract the Windows ZIP. With Python 3.9 or newer installed, open `Start-DropBridge.cmd`.
3. Install the provided APK (Android 6 or later), open DropBridge, and use **Scan laptop QR**. Both devices must be on the same trusted private Wi-Fi.
4. Select a file up to 256 MB. It appears in **DropBridge Inbox** in your Windows home folder.

Transfers stay on the LAN but are not encrypted. Do not use public Wi-Fi or send sensitive material. Stop the receiver when finished. The pairing link stops working after 15 minutes without a transfer, and the laptop dashboard can make a new one at any time. Program and script files (such as `.exe`, `.bat`, `.lnk`) are saved with `.blocked` added so they can't run by accident. Android camera permission is used only when you scan a QR; pasting the link works without it. The app uses the system file picker rather than asking for broad storage access.

See `windows/README.md` for Windows Firewall and local network troubleshooting. The browser receiver dashboard stays on Windows; Android sends natively.
