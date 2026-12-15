# DropBridge

Send one file from an Android phone to a Windows laptop on the same Wi-Fi. The laptop hosts the page and saves the file directly to disk. The phone uses the native DropBridge Android APK. A browser is only used for the Windows dashboard.

## Run on Windows

1. Extract the whole ZIP. Install Python 3.9 or newer if it isn't already installed. No pip install is needed: the QR dependencies are included.
2. Connect both devices to the same **trusted private Wi-Fi**. Double-click **Start-DropBridge.cmd**. If Windows asks about firewall access, allow only **Private networks**. Do not set up port forwarding.
3. Install and open the DropBridge Android APK. Tap **Scan laptop QR**, scan the dashboard code, choose one file (up to 256 MB), and tap **Send file**. You can also use **Paste pairing link**.
4. Look for the file under **DropBridge Inbox** in your Windows home folder, or check the dashboard. When finished, press Ctrl+C in the command window to stop receiving.

A new pairing link is generated every time the receiver starts. Anyone on the same network who has that link can send files until you stop the app. The link does not grant access to stored files. Transfers are local HTTP, **not encrypted**. Don't use public Wi-Fi or send sensitive files over an untrusted network. The receiver does not open files automatically.

## If the phone cannot connect

- In a Windows terminal, run `ipconfig` and find **IPv4 Address** under your Wi-Fi adapter. If the dashboard shows a different IP (often due to a VPN or multiple adapters), rerun from the project folder, substituting your address:

  ```powershell
  py -3 dropbridge.py --ip 192.168.1.42
  ```

- Check that the Windows Wi-Fi profile is private and both devices are on the same network. Guest Wi-Fi may keep devices from talking to each other. Try a trusted home Wi-Fi network instead.
- The receiver defaults to port 8765. If it's occupied, use `--port 8766`. To change the save folder, add `--folder "D:\DropBridge Inbox"`.

## Scope and tests

Version 0.2.0: phone → laptop; one file at a time; live progress and a session history; no cloud, accounts, or browsing of stored files. Existing files with the same name get a numbered suffix.

Run the included tests with `py -3 -m unittest discover -s tests -v`. The test suite uses two loopback interfaces for the client and host. It does not check device-to-device Wi-Fi or Windows Firewall behavior.

Bundled dependency licenses are included inside their wheels in `vendor/`: qrcode (BSD 3-Clause) and colorama (BSD 3-Clause).

## Running from source

From this folder run `py -3 -m pip install -r requirements.txt` once. The release ZIP already bundles those dependencies.
