# DropBridge

Send files from your phone to your Windows laptop over the same Wi-Fi. Nothing to install on the phone: you scan a QR code with the phone camera and send from the phone's browser. No cloud service, no accounts.

## Start here

1. From **Releases**, download `DropBridge.exe` to the laptop.
2. Double-click `DropBridge.exe`. A black window opens and the browser shows a QR code.
   - If Windows says "Windows protected your PC", click **More info**, then **Run anyway**. (The app isn't code-signed, so Windows shows this once.)
   - If Windows Firewall asks, allow **Private networks** only.
3. Make sure the phone is on the same Wi-Fi. Open the phone camera, point it at the QR code and tap the link.
4. On the phone page, pick one or more files and tap **Send to laptop**. They appear in **DropBridge Inbox** in your Windows home folder.

Close the black window when you're done.

## Good to know

- Up to 256 MB per file and 2 GB per session. Keep the phone page open and the screen on until it says Sent.
- The QR link stops working after 15 minutes without a transfer. The laptop page then shows a new one. **Make a new link** on the laptop page cancels the old link straight away.
- Transfers stay on your Wi-Fi but are not encrypted. Use your own home Wi-Fi, not public or guest Wi-Fi.
- Program and script files (such as `.exe`, `.bat`, `.lnk`) are saved with `.blocked` added so they can't run by accident.
- If you already have Python 3.9 or newer, `DropBridge-Windows.zip` works too: extract it and double-click `Start-DropBridge.cmd`.

See `windows/README.md` if the phone can't connect.

## The old Android app

Earlier versions used a DropBridge Android app. It's no longer needed: the phone's browser does the same job. Its code stays in `android/` for now, and the app still works with this receiver if it's already installed.

## Making a release

On GitHub, open **Actions**, pick **Build and test**, tap **Run workflow**, keep the branch as `main`, type the new version (like `v0.3.1`) and tap **Run workflow**. When it finishes, the release appears under **Releases** with `DropBridge.exe` attached.
