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
import socket
import sys
from tempfile import NamedTemporaryFile
import threading
from urllib.parse import unquote_to_bytes, urlsplit
import webbrowser

WEB = Path(__file__).with_name("web")
MAX = 256 * 1024 * 1024
PRIVATE = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
ASSETS = {
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/desk.js": ("desk.js", "text/javascript; charset=utf-8"),
}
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
    return (path.stem[:48] + path.suffix[:12]).rstrip(" .") or "file"


class State:
    def __init__(self, folder):
        self.folder = folder
        self.token = secrets.token_urlsafe(24)
        self.lock = threading.Lock()
        self.recent = deque(maxlen=8)
        self.lan = ""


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
            return self.reply(200, url=state.lan, folder=str(state.folder),
                              recent=list(state.recent.copy()))
        elif route == "/pair.svg" and self.server.desktop:
            return self.respond(200, state.qr, "image/svg+xml")
        elif route in ASSETS and (route != "/desk.js" or self.server.desktop):
            asset = ASSETS[route]
        else:
            return self.reply(404, error="Page not found.")
        filename, mime = asset
        return self.respond(200, (WEB / filename).read_bytes(), mime)

    def do_POST(self):
        if not self.check_host():
            return
        if self.server.desktop or self.path != "/upload":
            return self.reply(404, error="Page not found.")
        origins = self.headers.get_all("Origin")
        if origins is not None and origins != ["http://" + self.server.host]:
            return self.reply(403, error="Open the laptop QR in the DropBridge Android app.")
        if self.headers.get_all("X-DropBridge-Client") != ["android-v1"]:
            return self.reply(403, error="Use the DropBridge Android app to send a file.")
        state = self.server.state
        auth = self.headers.get("Authorization", "")
        if not compare_digest(auth.encode(), ("Bearer " + state.token).encode()):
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
        try:
            with NamedTemporaryFile(mode="wb", prefix=".receiving-", dir=state.folder, delete=False) as handle:
                temp = Path(handle.name)
                remaining = length
                while remaining:
                    chunk = self.rfile.read(min(65536, remaining))
                    if not chunk:
                        return self.reply(400, error="Upload ended before the whole file arrived.")
                    handle.write(chunk)
                    remaining -= len(chunk)
            path = state.folder / name
            i = 2
            while path.exists() or path.is_symlink():
                base = Path(name)
                path = state.folder / f"{base.stem} ({i}){base.suffix}"
                i += 1
            # A same-directory move avoids showing incomplete incoming files as complete.
            os.rename(temp, path)
            temp = None
            entry = {"name": path.name, "bytes": length, "time": datetime.now().strftime("%H:%M")}
            state.recent.appendleft(entry)
            return self.reply(201, **entry)
        except TimeoutError:
            return self.reply(408, error="Transfer timed out. Reconnect to Wi-Fi and try again.")
        except OSError:
            return self.reply(500, error="Could not save the file. Check the laptop's folder and free space.")
        finally:
            if temp:
                try:
                    temp.unlink(missing_ok=True)
                except OSError:
                    pass
            state.lock.release()


def serve(ip, port, folder):
    from io import BytesIO
    sys.path[:0] = [str(w) for w in sorted(Path(__file__).with_name("vendor").glob("*.whl")) if str(w) not in sys.path]
    import qrcode
    from qrcode.image.svg import SvgPathFillImage
    folder.mkdir(parents=True, exist_ok=True)
    state = State(folder)
    lan = Server((ip, port), state)
    try:
        desk = Server(("127.0.0.1", lan.server_port), state, desktop=True)
        state.lan = f"http://{lan.host}/#{state.token}"
        qr_output = BytesIO()
        qrcode.make(state.lan, image_factory=SvgPathFillImage).save(qr_output)
        state.qr = qr_output.getvalue()
    except BaseException:
        lan.server_close()
        if "desk" in locals():
            desk.server_close()
        raise
    return lan, desk


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ip", help="Override the computer's Wi-Fi IPv4 address")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--folder", type=Path, default=Path.home() / "DropBridge Inbox")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    try:
        ip = private_ip(args.ip) if args.ip else detect_ip()
        lan, desk = serve(ip, args.port, args.folder.expanduser().resolve())
    except ImportError:
        parser.exit(1, "Missing bundled QR dependency. Extract the full ZIP before running DropBridge.\n")
    except (ValueError, OSError) as err:
        parser.exit(1, f"Could not start DropBridge: {err}\n"
                       "Check the Wi-Fi IPv4 address (ipconfig) or try a different --port.\n")
    worker = threading.Thread(target=lan.serve_forever, daemon=True)
    worker.start()
    dashboard = f"http://{desk.host}/"
    print(f"DropBridge | {dashboard}\nInbox: {lan.state.folder}\n"
          "Keep this window open while transferring. Press Ctrl+C to stop.", flush=True)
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
