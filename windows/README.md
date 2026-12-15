# DropBridge (laptop side)

Receive files from a phone on the same Wi-Fi. The laptop shows a QR code; the phone scans it with its normal camera and sends files from its browser. The laptop saves them straight to disk.

## Run on Windows

1. Double-click **DropBridge.exe** (from Releases). No Python or install needed. If Windows says "Windows protected your PC", click **More info** then **Run anyway**. If Windows Firewall asks, allow only **Private networks**. Do not set up port forwarding.
   - With Python 3.9 or newer you can instead extract `DropBridge-Windows.zip` and double-click **Start-DropBridge.cmd**.
2. Connect the phone to the same **trusted private Wi-Fi**. Scan the QR code on the laptop page with the phone camera and open the link.
3. Pick files on the phone page and tap **Send to laptop**. You can also type the link shown under the QR code into the phone's browser.
4. Find the files under **DropBridge Inbox** in your Windows home folder, or on the laptop page. Close the DropBridge window (or press Ctrl+C) to stop.

A new link is made every time DropBridge starts. Anyone on the same network who has that link can send files, so it stops working after 15 minutes without a transfer and a new one appears on the laptop page. Use **Make a new link** if someone you don't trust saw it. Program and script files (such as `.exe`, `.bat`, `.cmd`, `.ps1`, `.lnk`) are saved with `.blocked` added so they can't run by accident; rename them yourself only if you trust them. Files can be up to 256 MB each. The receiver stops after 2 GB per session (change it with `--session-limit-mb`), keeps at least 1 GB of disk free, and stops transfers slower than 32 KB/s so one slow phone can't block others. The link does not let anyone see or download stored files. Transfers are local HTTP, **not encrypted**. Don't use public Wi-Fi or send sensitive files over an untrusted network. The receiver does not open files automatically.

The older DropBridge Android app still works with this receiver, but it isn't needed.

## If the phone cannot connect

- In a Windows terminal, run `ipconfig` and find **IPv4 Address** under your Wi-Fi adapter. If the laptop page shows a different IP (often due to a VPN or multiple adapters), start DropBridge from a terminal in its folder with your address:

  ```powershell
  .\DropBridge.exe --ip 192.168.1.42
  ```

- Check that the Windows Wi-Fi profile is private and both devices are on the same network. Guest Wi-Fi may keep devices from talking to each other. Try a trusted home Wi-Fi network instead.
- The receiver uses port 8765. If it's occupied, add `--port 8766` the same way. To change the save folder, add `--folder "D:\DropBridge Inbox"`.

## Scope and tests

Phone → laptop; several files per send, received one at a time; live progress on the phone and the laptop page, and a session history; no cloud, accounts, or browsing of stored files. Existing files with the same name get a numbered suffix.

Run the included tests with `py -3 -m unittest discover -s tests -v`. The test suite uses two loopback interfaces for the client and host. It does not check device-to-device Wi-Fi or Windows Firewall behavior.

Bundled dependency licenses are included inside their wheels in `vendor/`: qrcode (BSD 3-Clause) and colorama (BSD 3-Clause).

`DropBridge.exe` is built by GitHub Actions with PyInstaller from this folder, and Actions checks that it starts before it's attached to a release.

## Running from source

From this folder run `py -3 -m pip install --require-hashes --no-deps -r requirements.txt` once. The release ZIP already bundles those dependencies.
