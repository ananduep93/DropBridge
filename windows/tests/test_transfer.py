import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import ProxyHandler, Request, build_opener

import dropbridge as db


class Transfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.folder = Path(cls.tmp.name)
        cls.lan, cls.desk = db.serve("127.0.0.2", 0, cls.folder)
        for server in (cls.lan, cls.desk):
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            def close(s=server, worker=t):
                s.shutdown()
                s.server_close()
                worker.join()
            cls.addClassCleanup(close)
        allow_loopback_for_test = patch.object(db, "private_ip", lambda value: value)
        allow_loopback_for_test.start()
        cls.addClassCleanup(allow_loopback_for_test.stop)
        cls.open = build_opener(ProxyHandler({})).open

    def setUp(self):
        for path in self.folder.iterdir():
            path.unlink()
        state = self.lan.state
        state.recent.clear()
        state.received = 0
        state.session_limit = None
        state.last_used = db.time.monotonic()

    def upload(self, body=b"hello\x00world", name="report.pdf", token=None, client="android-v1", extra=None):
        url = "http://" + self.lan.host
        r = Request(url + "/upload", data=body, headers={
            "X-DropBridge-Client": client,
            **(extra or {}),
            "Authorization": "Bearer " + (token if token is not None else self.lan.state.token),
            "X-File-Name": quote(name),
            "Content-Type": "application/octet-stream",
        })
        with self.open(r, timeout=3) as response:
            return response.status, json.load(response)

    def test_binary_round_trip_and_desktop_status(self):
        body = bytes(range(256)) * 800
        code, info = self.upload(body, name="résumé.pdf")
        self.assertEqual(code, 201)
        self.assertEqual((self.folder / "résumé.pdf").read_bytes(), body)
        self.assertEqual(info["bytes"], len(body))
        with self.open("http://" + self.desk.host + "/status") as response:
            self.assertEqual(json.load(response)["recent"][0]["name"], "résumé.pdf")

    def test_duplicate_does_not_replace(self):
        self.upload(b"first")
        self.upload(b"second")
        self.assertEqual((self.folder / "report.pdf").read_bytes(), b"first")
        self.assertEqual((self.folder / "report (2).pdf").read_bytes(), b"second")

    def test_pairing_is_required(self):
        with self.assertRaises(HTTPError) as seen:
            self.upload(token="outdated")
        self.assertEqual(seen.exception.code, 401)
        self.assertFalse(list(self.folder.iterdir()))

    def test_dashboard_is_not_available_at_sender_address(self):
        for endpoint in ("/pair.svg", "/status"):
            with self.assertRaises(HTTPError) as seen:
                self.open("http://" + self.lan.host + endpoint)
            self.assertEqual(seen.exception.code, 404)
        with self.open("http://" + self.desk.host + "/pair.svg") as response:
            self.assertEqual(response.headers.get_content_type(), "image/svg+xml")
            self.assertIn(b"<svg", response.read())

    def test_name_cleanup(self):
        self.assertEqual(db.safe_name(quote("COM1.txt")), "_COM1.txt")
        self.assertEqual(db.safe_name(quote("../photo.png")), "_photo.png")
        self.assertEqual(db.safe_name(quote("..")), "file")
        self.assertEqual(db.safe_name(quote("invoice.pdf\u202e.exe")), "invoice.pdf_.exe.blocked")

    def test_risky_files_are_renamed(self):
        for name in ("report.pdf.exe", "setup.MSI", "run.bat", "link.lnk"):
            code, info = self.upload(b"MZ", name=name)
            self.assertEqual(code, 201)
            self.assertTrue(info["name"].endswith(".blocked"), info)
            self.assertTrue(info["blocked"])
        code, info = self.upload(b"ok", name="photo.jpg")
        self.assertEqual(info["name"], "photo.jpg")
        self.assertFalse(info["blocked"])

    def test_link_expires_when_idle(self):
        state = self.lan.state
        old = state.token
        state.last_used -= db.LINK_IDLE + 1
        with self.assertRaises(HTTPError) as seen:
            self.upload(token=old)
        self.assertEqual(seen.exception.code, 401)
        self.assertNotEqual(state.token, old)
        self.assertIn(state.token, state.lan)
        self.assertEqual(self.upload()[0], 201)

    def test_new_link_only_from_dashboard(self):
        state = self.lan.state
        old = state.token
        desk = "http://" + self.desk.host
        for headers in ({}, {"X-DropBridge-Desk": "1", "Origin": "http://evil.example"},
                        {"Origin": desk}):
            with self.assertRaises(HTTPError) as seen:
                self.open(Request(desk + "/new-link", data=b"", headers=headers))
            self.assertEqual(seen.exception.code, 404)
        self.assertEqual(state.token, old)
        r = Request(desk + "/new-link", data=b"", headers={"X-DropBridge-Desk": "1", "Origin": desk})
        with self.open(r) as response:
            self.assertEqual(response.status, 200)
        self.assertNotEqual(state.token, old)
        with self.open(desk + "/status") as response:
            self.assertIn(state.token, json.load(response)["url"])

    def test_session_limit(self):
        self.lan.state.session_limit = 10
        self.assertEqual(self.upload(b"12345678")[0], 201)
        with self.assertRaises(HTTPError) as seen:
            self.upload(b"12345")
        self.assertEqual(seen.exception.code, 413)

    def test_low_disk_space(self):
        usage = db.shutil.disk_usage(self.folder)._replace(free=db.RESERVE)
        with patch.object(db.shutil, "disk_usage", return_value=usage):
            with self.assertRaises(HTTPError) as seen:
                self.upload(b"x")
        self.assertEqual(seen.exception.code, 507)
        self.assertFalse(list(self.folder.iterdir()))

    def test_slow_sender_is_stopped(self):
        import socket
        # Start the fake clock at the link's last use, so only the slow transfer can trip a limit.
        clock = [self.lan.state.last_used]
        with patch.object(db.time, "monotonic", lambda: clock[0]):
            ip, port = self.lan.host.split(":")
            s = socket.create_connection((ip, int(port)), timeout=5)
            self.addCleanup(s.close)
            s.sendall(("POST /upload HTTP/1.1\r\nHost: %s\r\nAuthorization: Bearer %s\r\n"
                       "X-DropBridge-Client: android-v1\r\nX-File-Name: slow.bin\r\n"
                       "Content-Length: 100000\r\n\r\n" % (self.lan.host, self.lan.state.token)).encode())
            s.sendall(b"x")
            db.time.sleep(0.3)
            clock[0] += 60
            s.sendall(b"x")
            reply = b""
            while True:
                chunk = s.recv(4096)
                if not chunk:
                    break
                reply += chunk
        self.assertIn(b" 408 ", reply.split(b"\r\n")[0])
        self.assertFalse(list(self.folder.iterdir()))
        self.assertEqual(self.upload()[0], 201)

    def test_leftovers_removed_on_start(self):
        (self.folder / ".receiving-abc").write_bytes(b"partial")
        (self.folder / "keep.txt").write_bytes(b"mine")
        db.remove_leftovers(self.folder)
        self.assertEqual([p.name for p in self.folder.iterdir()], ["keep.txt"])

    def test_size_limit(self):
        with patch.object(db, "MAX", 3):
            with self.assertRaises(HTTPError) as seen:
                self.upload(b"too long")
        self.assertEqual(seen.exception.code, 413)
        self.assertFalse(list(self.folder.iterdir()))

    def test_phone_browser_can_send(self):
        page = "http://" + self.lan.host
        code, info = self.upload(b"from the browser", name="IMG_0001.jpg", client="web-v1",
                                 extra={"Origin": page})
        self.assertEqual(code, 201)
        self.assertEqual((self.folder / "IMG_0001.jpg").read_bytes(), b"from the browser")

    def test_other_clients_and_sites_are_refused(self):
        for client, extra in (("curl", None), ("web-v1", {"Origin": "http://evil.example"})):
            with self.assertRaises(HTTPError) as seen:
                self.upload(client=client, extra=extra)
            self.assertEqual(seen.exception.code, 403)
        self.assertFalse(list(self.folder.iterdir()))

    def test_phone_page_and_script(self):
        lan, desk = "http://" + self.lan.host, "http://" + self.desk.host
        with self.open(lan + "/") as response:
            self.assertIn(b'src="/send.js"', response.read())
        with self.open(lan + "/send.js") as response:
            self.assertIn(b"X-DropBridge-Client", response.read())
        for url in (desk + "/send.js", lan + "/desk.js"):
            with self.assertRaises(HTTPError) as seen:
                self.open(url)
            self.assertEqual(seen.exception.code, 404)
