"""DropBridge: receive a file over a trusted private Wi-Fi network."""
import argparse
from collections import deque
from datetime import datetime
from functools import partial
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import IPv4Address, IPv4Network
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import sys
from tempfile import NamedTemporaryFile
import threading
import time
from urllib.parse import unquote_to_bytes, urlsplit
import webbrowser

# When packed into DropBridge.exe, PyInstaller unpacks the web files into sys._MEIPASS.
WEB = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "web"
FROZEN = getattr(sys, "frozen", False)
MAX = 256 * 1024 * 1024
PRIVATE = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
ASSETS = {
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/desk.js": ("desk.js", "text/javascript; charset=utf-8"),
    "/send.js": ("send.js", "text/javascript; charset=utf-8"),
}
# Pages served only to the laptop's own dashboard, or only to phones.
DESK_ONLY = {"/desk.js"}
PHONE_ONLY = {"/send.js"}
# The phone's browser page and the older Android app both send this header. Other websites
# can't add a custom header to a request here without the server's permission, which it never gives.
CLIENTS = ("web-v1", "android-v1")
# A pairing link stops working after this many seconds without a transfer.
LINK_IDLE = 15 * 60
# Keep at least this much free disk space after every received file.
RESERVE = 1024 * 1024 * 1024
# A transfer slower than this on average is stopped so it can't block other senders.
MIN_RATE = 32 * 1024
# Files with these types could run code when opened, so they are saved with ".blocked" added.
RISKY = frozenset("""
.exe .com .scr .pif .msi .msp .mst .bat .cmd .ps1 .psm1 .psd1 .vbs .vbe .js .jse .wsf .wsh .wsc
.hta .lnk .url .reg .cpl .inf .scf .jar .appref-ms .application .gadget .msc .chm .dll .sys .iso
.img .vhd .vhdx .xll .settingcontent-ms
""".split())
RESERVED = re.compile(r"^(CON|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³]|CONIN\$|CONOUT\$)$", re.I)


def private_ip(value):
    try:
        ip = IPv4Address(value)
        if any(ip in net for net in PRIVATE):
            return str(ip)
    except ValueError:
        pass
    raise ValueError("Use the Windows Wi-Fi IPv4 address, e.g. 192.168.1.42.")


def detect_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        # Route lookup only. No packet is sent and no internet service is contacted.
        s.connect(("1.1.1.1", 80))
        return private_ip(s.getsockname()[0])


def safe_name(encoded):
    if not encoded or len(encoded) > 4096:
        raise ValueError("Missing or invalid filename.")
    name = unquote_to_bytes(encoded).decode("utf-8", errors="strict")
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]', "_", name).strip(" .")
    if not name:
        name = "file"
    if RESERVED.fullmatch(name.split(".")[0].rstrip()):
        name = "_" + name
    path = Path(name)
    # Leave room for duplicate suffixes and keep names below typical OS byte limits.
    name = (path.stem[:48] + path.suffix[:20]).rstrip(" .") or "file"
    if Path(name).suffix.lower() in RISKY:
        name += ".blocked"
    return name


class State:
    def __init__(self, folder, session_limit=None, make_qr=None):
        self.folder = folder
        self.session_limit = session_limit
        self.make_qr = make_qr or (lambda text: b"")
        self.lock = threading.Lock()  # held while one file is being received
        self.meta = threading.Lock()  # guards the pairing link and counters below
        self.recent = deque(maxlen=8)
        self.received = 0
        self.current = None
        self.host = ""
        self.lan = ""
        self.qr = b""
        self.version = 0
        self.new_link()

    def new_link(self):
        with self.meta:
            self.token = secrets.token_urlsafe(24)
            self.last_used = time.monotonic()
            self.version += 1
            self.lan = f"http://{self.host}/#{self.token}" if self.host else ""
            self.qr = self.make_qr(self.lan) if self.lan else b""

    def expire_if_idle(self):
        """Replace the pairing link once it has gone unused for LINK_IDLE seconds."""
        with self.meta:
            idle = time.monotonic() - self.last_used
            busy = self.current is not None
        if idle >= LINK_IDLE and not busy:
            self.new_link()

    def check_token(self, auth):
        self.expire_if_idle()
        with self.meta:
            ok = compare_digest(auth.encode(), ("Bearer " + self.token).encode())
            if ok:
                self.last_used = time.monotonic()
            return ok

    def link_info(self):
        with self.meta:
            left = max(0, int(LINK_IDLE - (time.monotonic() - self.last_used)))
            return self.lan, self.version, left


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"

    def __init__(self, address, state, desktop=False):
        self.state, self.desktop = state, desktop
        super().__init__(address, Handler)
        self.host = f"{address[0]}:{self.server_port}"

    def get_request(self):
        conn, address = super().get_request()
        conn.settimeout(20)
        return conn, address


class Handler(BaseHTTPRequestHandler):
    server_version = "DropBridge"
    sys_version = ""

    def log_message(self, *_):
        pass

    def respond(self, status, body, mime):
        self.close_connection = True
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self'; "
                         "img-src 'self'; connect-src 'self'; frame-ancestors 'none'; "
                         "base-uri 'none'; form-action 'none'")
        self.end_headers()
        try:
            self.wfile.write(body)
        except OSError:
            pass

    def reply(self, status, **data):
        return self.respond(status, json.dumps(data).encode(), "application/json; charset=utf-8")

    def check_host(self):
        if self.headers.get_all("Host") != [self.server.host]:
            self.reply(421, error="Open DropBridge using the address shown on the laptop.")
            return False
        if not self.server.desktop:
            try:
                private_ip(self.client_address[0])
            except ValueError:
                self.reply(403, error="Connect to the same private Wi-Fi as the laptop.")
                return False
        return True

    def do_GET(self):
        if not self.check_host():
            return
        route = urlsplit(self.path).path
        state = self.server.state
        if route == "/" and self.server.desktop:
            asset = ("desk.html", "text/html; charset=utf-8")
        elif route == "/" and not self.server.desktop:
            asset = ("send.html", "text/html; charset=utf-8")
        elif route == "/status" and self.server.desktop:
            state.expire_if_idle()
            url, version, left = state.link_info()
            with state.meta:
                current = dict(state.current) if state.current else None
                received = state.received
            return self.reply(200, url=url, version=version, expires_in=left,
                              folder=str(state.folder), recent=list(state.recent.copy()),
                              current=current, received=received, limit=state.session_limit)
        elif route == "/pair.svg" and self.server.desktop:
            with state.meta:
                qr = state.qr
            return self.respond(200, qr, "image/svg+xml")
        elif route in ASSETS and route not in (PHONE_ONLY if self.server.desktop else DESK_ONLY):
            asset = ASSETS[route]
        else:
            return self.reply(404, error="Page not found.")
        filename, mime = asset
        return self.respond(200, (WEB / filename).read_bytes(), mime)

    def do_POST(self):
        if not self.check_host():
            return
        if self.server.desktop:
            return self.desk_post()
        if self.path != "/upload":
            return self.reply(404, error="Page not found.")
        origins = self.headers.get_all("Origin")
        if origins is not None and origins != ["http://" + self.server.host]:
            return self.reply(403, error="Scan the QR code on the laptop again.")
        clients = self.headers.get_all("X-DropBridge-Client") or []
        if len(clients) != 1 or clients[0] not in CLIENTS:
            return self.reply(403, error="Open the link from the laptop's QR code to send a file.")
        state = self.server.state
        auth = self.headers.get("Authorization", "")
        if not state.check_token(auth):
            return self.reply(401, error="Pairing link expired or missing. Scan the laptop QR again.")
        sizes = self.headers.get_all("Content-Length") or []
        if self.headers.get("Transfer-Encoding") or len(sizes) != 1 or not re.fullmatch(r"[0-9]{1,10}", sizes[0]):
            return self.reply(411, error="A single file with a known size is required.")
        length = int(sizes[0])
        if length > MAX:
            return self.reply(413, error="This version supports files up to 256 MB.")
        try:
            name = safe_name(self.headers.get("X-File-Name"))
        except ValueError:
            return self.reply(400, error="Invalid filename.")
        if not state.lock.acquire(blocking=False):
            return self.reply(409, error="Another file is being received. Try again shortly.")
        temp = None
        started = time.monotonic()
        try:
            # Checked while holding the upload lock, so two phones can't both pass the limits.
            with state.meta:
                received = state.received
            if state.session_limit is not None and received + length > state.session_limit:
                return self.reply(413, error="The laptop's limit for this session is reached. "
                                             "Restart DropBridge on the laptop to send more.")
            try:
                free = shutil.disk_usage(state.folder).free
            except OSError:
                free = 0
            if free < length + RESERVE:
                return self.reply(507, error="The laptop is low on disk space.")
            with state.meta:
                state.current = {"name": name, "done": 0, "total": length}
            with NamedTemporaryFile(mode="wb", prefix=".receiving-", dir=state.folder, delete=False) as handle:
                temp = Path(handle.name)
                remaining = length
                while remaining:
                    # read1 returns whatever has arrived, so a slow sender is checked often.
                    # After a 30 second grace period, the sender must keep an average of MIN_RATE.
                    elapsed = time.monotonic() - started
                    if elapsed > 30 and length - remaining < (elapsed - 30) * MIN_RATE:
                        return self.reply(408, error="The connection is too slow. Move closer to the router and try again.")
                    chunk = self.rfile.read1(min(65536, remaining))
                    if not chunk:
                        return self.reply(400, error="Upload ended before the whole file arrived.")
                    handle.write(chunk)
                    remaining -= len(chunk)
                    with state.meta:
                        state.current["done"] = length - remaining
            path = state.folder / name
            i = 2
            while path.exists() or path.is_symlink():
                base = Path(name)
                path = state.folder / f"{base.stem} ({i}){base.suffix}"
                i += 1
            # A same-directory move avoids showing incomplete incoming files as complete.
            os.rename(temp, path)
            temp = None
            entry = {"name": path.name, "bytes": length, "time": datetime.now().strftime("%H:%M"),
                     "blocked": path.name.endswith(".blocked")}
            with state.meta:
                state.received += length
                state.last_used = time.monotonic()
            state.recent.appendleft(entry)
            return self.reply(201, **entry)
        except (TimeoutError, socket.timeout):
            return self.reply(408, error="Transfer timed out. Reconnect to Wi-Fi and try again.")
        except OSError:
            return self.reply(500, error="Could not save the file. Check the laptop's folder and free space.")
        finally:
            with state.meta:
                state.current = None
            if temp:
                try:
                    temp.unlink(missing_ok=True)
                except OSError:
                    pass
            state.lock.release()

    def desk_post(self):
        # Only the dashboard page on this laptop may ask for a new link. A custom header and an
        # exact Origin stop other websites from sending this request.
        if (self.path != "/new-link"
                or self.headers.get_all("Origin") != ["http://" + self.server.host]
                or self.headers.get_all("X-DropBridge-Desk") != ["1"]):
            return self.reply(404, error="Page not found.")
        self.server.state.new_link()
        return self.reply(200, ok=True)


def remove_leftovers(folder):
    """Delete half-received files left behind when DropBridge was closed mid-transfer."""
    for path in folder.glob(".receiving-*"):
        try:
            if path.is_file() and not path.is_symlink():
                path.unlink()
        except OSError:
            pass


def serve(ip, port, folder, session_limit=None):
    from io import BytesIO
    sys.path[:0] = [str(w) for w in sorted(Path(__file__).with_name("vendor").glob("*.whl")) if str(w) not in sys.path]
    import qrcode
    from qrcode.image.svg import SvgPathFillImage

    def make_qr(text):
        output = BytesIO()
        qrcode.make(text, image_factory=SvgPathFillImage).save(output)
        return output.getvalue()

    folder.mkdir(parents=True, exist_ok=True)
    remove_leftovers(folder)
    state = State(folder, session_limit, make_qr)
    lan = Server((ip, port), state)
    try:
        desk = Server(("127.0.0.1", lan.server_port), state, desktop=True)
        state.host = lan.host
        state.new_link()
    except BaseException:
        lan.server_close()
        if "desk" in locals():
            desk.server_close()
        raise
    return lan, desk


def stop(message):
    """Print an error and exit. A double-clicked DropBridge.exe waits first so the message can be read."""
    print(message, file=sys.stderr, flush=True)
    if FROZEN:
        try:
            input("Press Enter to close.")
        except (EOFError, KeyboardInterrupt):
            pass
    sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ip", help="Override the computer's Wi-Fi IPv4 address")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--folder", type=Path, default=Path.home() / "DropBridge Inbox")
    parser.add_argument("--session-limit-mb", type=int, default=2048,
                        help="Stop accepting files after this many MB in one session (0 = no limit)")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    limit = args.session_limit_mb * 1024 * 1024 if args.session_limit_mb > 0 else None
    try:
        ip = private_ip(args.ip) if args.ip else detect_ip()
        lan, desk = serve(ip, args.port, args.folder.expanduser().resolve(), limit)
    except ImportError:
        stop("Missing bundled QR dependency. Extract the full ZIP before running DropBridge.")
    except (ValueError, OSError) as err:
        stop(f"Could not start DropBridge: {err}\n"
             "Is the laptop connected to Wi-Fi? Check its IPv4 address (ipconfig), or close "
             "another DropBridge window that may already be running.")
    worker = threading.Thread(target=lan.serve_forever, daemon=True)
    worker.start()
    dashboard = f"http://{desk.host}/"
    print(f"DropBridge is running.\nDashboard with the QR code: {dashboard}\n"
          f"Files are saved to: {lan.state.folder}\n"
          "Keep this window open while sending. Close it (or press Ctrl+C) to stop.", flush=True)
    if not args.no_browser:
        threading.Thread(target=partial(webbrowser.open, dashboard), daemon=True).start()
    try:
        desk.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        lan.shutdown()
        lan.server_close()
        desk.server_close()


if __name__ == "__main__":
    main()
