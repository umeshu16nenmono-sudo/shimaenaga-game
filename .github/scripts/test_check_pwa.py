#!/usr/bin/env python3
"""check-pwa.py のテスト（CI第3段階）。

正常系と異常系（アイコン欠落・サイズ不一致・manifest項目欠落・
sw.jsイベント欠落・キャッシュ対象欠落）が検出されることを確認する。
"""

import importlib.util
import json
import os
import struct
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "check_pwa", os.path.join(HERE, "check-pwa.py")
)
check_pwa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_pwa)


def write_png(path, w, h):
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    data = (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", 13)
        + b"IHDR"
        + ihdr
        + b"\x00\x00\x00\x00"
    )
    with open(path, "wb") as f:
        f.write(data)


SW_OK = """
self.addEventListener("install", function (e) {});
self.addEventListener("activate", function (e) {});
self.addEventListener("fetch", function (e) {});
"""

MANIFEST_OK = {
    "name": "テスト",
    "short_name": "テスト",
    "start_url": ".",
    "display": "standalone",
    "icons": [
        {"src": "icon-192.png", "sizes": "192x192", "type": "image/png"},
        {"src": "icon-512.png", "sizes": "512x512", "type": "image/png"},
    ],
}


class CheckPwaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        write_png(os.path.join(self.root, "icon-192.png"), 192, 192)
        write_png(os.path.join(self.root, "icon-512.png"), 512, 512)
        with open(os.path.join(self.root, "index.html"), "w") as f:
            f.write("<!DOCTYPE html><html></html>")
        self.write_manifest(MANIFEST_OK)
        self.write_sw(SW_OK)

    def tearDown(self):
        self.tmp.cleanup()

    def write_manifest(self, obj):
        with open(
            os.path.join(self.root, "manifest.webmanifest"), "w", encoding="utf-8"
        ) as f:
            json.dump(obj, f, ensure_ascii=False)

    def write_sw(self, text):
        with open(os.path.join(self.root, "sw.js"), "w", encoding="utf-8") as f:
            f.write(text)

    def errors(self):
        return check_pwa.check(self.root)[0]

    def test_ok(self):
        self.assertEqual(self.errors(), [])

    def test_missing_icon_file(self):
        os.remove(os.path.join(self.root, "icon-512.png"))
        self.assertTrue(any("icon-512" in e for e in self.errors()))

    def test_icon_size_mismatch(self):
        write_png(os.path.join(self.root, "icon-192.png"), 180, 180)
        self.assertTrue(any("不一致" in e for e in self.errors()))

    def test_manifest_missing_name(self):
        m = dict(MANIFEST_OK)
        del m["name"]
        self.write_manifest(m)
        self.assertTrue(any("name" in e for e in self.errors()))

    def test_manifest_bad_display(self):
        m = dict(MANIFEST_OK, display="window")
        self.write_manifest(m)
        self.assertTrue(any("display" in e for e in self.errors()))

    def test_manifest_missing_512(self):
        m = dict(MANIFEST_OK, icons=MANIFEST_OK["icons"][:1])
        self.write_manifest(m)
        self.assertTrue(any("512" in e for e in self.errors()))

    def test_sw_missing_fetch(self):
        self.write_sw(SW_OK.replace('"fetch"', '"message"'))
        self.assertTrue(any("fetch" in e for e in self.errors()))

    def test_sw_precache_missing_file(self):
        self.write_sw(
            SW_OK
            + '\ncaches.open("x").then(c => c.addAll(["./index.html", "./gone.png"]));\n'
        )
        self.assertTrue(any("gone.png" in e for e in self.errors()))


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], "-v"])
