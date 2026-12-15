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
        self.lan.state.recent.clear()

    def upload(self, body=b"hello\x00world", name="report.pdf", token=None):
        url = "http://" + self.lan.host
        r = Request(url + "/upload", data=body, headers={
            "X-DropBridge-Client": "android-v1",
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

    def test_size_limit(self):
        with patch.object(db, "MAX", 3):
            with self.assertRaises(HTTPError) as seen:
                self.upload(b"too long")
        self.assertEqual(seen.exception.code, 413)
        self.assertFalse(list(self.folder.iterdir()))
