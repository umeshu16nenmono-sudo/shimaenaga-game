#!/usr/bin/env python3
"""PWA設定・素材の整合性を検査する（CI第3段階）。

- manifest.webmanifest の必須項目（name / short_name / start_url /
  display / icons）の存在と妥当性を確認する。
- icons に書かれた画像パスの実在と、宣言サイズ（sizes）と
  PNG実寸（IHDR）の一致を確認する。
- sw.js の主要イベント（install / activate / fetch）処理の存在と、
  事前キャッシュ対象として書かれたファイルパスの実在を確認する。
  （現行 sw.js は実行時キャッシュのみで事前キャッシュ一覧はない。
    一覧が将来追加された場合に備えて検査する。）
- 外部ライブラリは使わない。対象ファイルは一切変更しない。
- これは設定・素材の整合性検査であり、PWAとしての動作
  （インストール・オフライン・表示・セーブ）を検証しない。

使い方: python3 check-pwa.py [ルートディレクトリ]（既定: .）
"""

import json
import os
import re
import struct
import sys

VALID_DISPLAY = {"fullscreen", "standalone", "minimal-ui", "browser"}


def png_size(path):
    """PNGのIHDRから (幅, 高さ) を返す。PNGでなければ None。"""
    with open(path, "rb") as f:
        head = f.read(24)
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    if head[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", head[16:24])


def check(root):
    errors = []
    notes = []

    def err(msg):
        errors.append(msg)

    # --- manifest ---
    manifest_path = os.path.join(root, "manifest.webmanifest")
    manifest = None
    if not os.path.isfile(manifest_path):
        err("manifest.webmanifest がありません")
    else:
        try:
            with open(manifest_path, encoding="utf-8") as f:
                manifest = json.load(f)
        except (OSError, json.JSONDecodeError) as e:
            err(f"manifest.webmanifest をJSONとして読めません: {e}")

    if isinstance(manifest, dict):
        for key in ("name", "short_name"):
            if not str(manifest.get(key, "")).strip():
                err(f"manifest に {key} がありません（空も不可）")

        start_url = manifest.get("start_url")
        if not start_url:
            err("manifest に start_url がありません")
        elif re.match(r"^[a-z][a-z0-9+.-]*://", str(start_url)):
            err(f"start_url が絶対URLです（相対パス推奨）: {start_url}")
        else:
            target = os.path.normpath(os.path.join(root, str(start_url)))
            # "." やディレクトリ指定は index.html の実在で確認する
            if os.path.isdir(target):
                target = os.path.join(target, "index.html")
            if not os.path.isfile(target):
                err(f"start_url の指す先がありません: {start_url}")

        display = manifest.get("display")
        if display not in VALID_DISPLAY:
            err(f"display が妥当な値ではありません: {display!r}")

        icons = manifest.get("icons")
        if not isinstance(icons, list) or not icons:
            err("manifest に icons がありません")
            icons = []
        declared = set()
        for icon in icons:
            if not isinstance(icon, dict):
                err(f"icons の要素がオブジェクトではありません: {icon!r}")
                continue
            src = icon.get("src")
            sizes = icon.get("sizes", "")
            if not src:
                err("icons に src のない要素があります")
                continue
            path = os.path.normpath(os.path.join(root, str(src)))
            if not os.path.isfile(path):
                err(f"アイコン実ファイルがありません: {src}")
                continue
            actual = png_size(path)
            if actual is None:
                err(f"アイコンがPNGとして読めません: {src}")
                continue
            for token in str(sizes).split():
                m = re.fullmatch(r"(\d+)x(\d+)", token)
                if not m:
                    err(f"icons の sizes 形式が不正です: {src} {token!r}")
                    continue
                declared.add((int(m.group(1)), int(m.group(2))))
                if (int(m.group(1)), int(m.group(2))) != actual:
                    err(
                        f"アイコン宣言サイズと実寸が不一致: {src} "
                        f"宣言 {token} / 実寸 {actual[0]}x{actual[1]}"
                    )
            notes.append(f"アイコンOK: {src} 実寸 {actual[0]}x{actual[1]}")
        # インストール要件の目安として 192 / 512 の宣言を確認する
        for need in ((192, 192), (512, 512)):
            if icons and need not in declared:
                err(f"icons に {need[0]}x{need[1]} の宣言がありません")

    # --- Service Worker ---
    sw_path = os.path.join(root, "sw.js")
    if not os.path.isfile(sw_path):
        err("sw.js がありません")
    else:
        with open(sw_path, encoding="utf-8", errors="replace") as f:
            sw = f.read()
        for event in ("install", "activate", "fetch"):
            if not re.search(
                r"addEventListener\(\s*['\"]" + event + r"['\"]", sw
            ):
                err(f"sw.js に {event} イベント処理がありません")
        # 事前キャッシュ対象らしい文字列（addAll の配列内パス等）を拾う
        precache = set()
        for m in re.finditer(r"addAll\(\s*\[([^\]]*)\]", sw, re.S):
            for q in re.finditer(r"['\"]([^'\"]+)['\"]", m.group(1)):
                precache.add(q.group(1))
        if not precache:
            notes.append("sw.js に事前キャッシュ一覧はありません（実行時キャッシュのみ）")
        for entry in sorted(precache):
            if re.match(r"^[a-z][a-z0-9+.-]*://", entry):
                continue
            target = os.path.normpath(os.path.join(root, entry.lstrip("./") or "."))
            if os.path.isdir(target):
                target = os.path.join(target, "index.html")
            if not os.path.isfile(target):
                err(f"sw.js のキャッシュ対象ファイルがありません: {entry}")

    return errors, notes


def main(argv):
    root = argv[1] if len(argv) > 1 else "."
    errors, notes = check(root)
    for n in notes:
        print(n)
    if errors:
        for e in errors:
            print(f"::error::PWA整合性検査: {e}")
        print(f"PWA整合性検査に失敗しました（{len(errors)}件）")
        return 1
    print("OK: PWA設定・素材の整合性を確認しました")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
