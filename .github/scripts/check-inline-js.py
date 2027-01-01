#!/usr/bin/env python3
"""index.html 内のインラインJavaScriptの構文を検査する（CI第2段階）。

- 約85MBの単一HTMLをDOM化せず、html.parser のストリーミング解析で
  script要素だけを拾う。html.parser は script 内容を生テキストとして
  扱い、ブラウザと同様に </script> で終了する。
- src属性のある外部scriptは対象外（実ファイルは別途検査する）。
- type="module" は .mjs として、通常のインラインscriptは .js として
  node --check で構文検査する。JSON等の非JS typeは対象外。
- エラー時は、元HTMLの行番号に合わせるため抽出コードの前に
  開始行ぶんの空行を入れる（列番号は一致しない場合がある）。
- 一時ファイルは検査後に削除する。元HTMLは一切変更しない。
- これは構文検査のみで、実行時の動作・表示・セーブを検証しない。
"""

import os
import subprocess
import sys
import tempfile
from html.parser import HTMLParser

JS_TYPES = {
    "",
    "text/javascript",
    "application/javascript",
    "text/ecmascript",
    "application/ecmascript",
}


class ScriptCollector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.scripts = []  # {attrs, start_line, parts}
        self._current = None

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self._current = {
                "attrs": dict(attrs),
                "start_line": self.getpos()[0],
                "parts": [],
            }

    def handle_data(self, data):
        if self._current is not None:
            self._current["parts"].append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self._current is not None:
            self.scripts.append(self._current)
            self._current = None


def collect_scripts(path):
    """HTMLファイルを読み、script要素の一覧を返す。"""
    parser = ScriptCollector()
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            parser.feed(chunk)
    parser.close()
    if parser._current is not None:
        # 閉じタグのないscriptも検査対象として残す
        parser.scripts.append(parser._current)
        parser._current = None
    return parser.scripts


def classify(script):
    """'external' / 'module' / 'classic' / 'non-js' を返す。"""
    attrs = script["attrs"]
    if attrs.get("src"):
        return "external"
    type_attr = (attrs.get("type") or "").strip().lower()
    if type_attr == "module":
        return "module"
    if type_attr in JS_TYPES:
        return "classic"
    return "non-js"


def check_script(script, index, html_path):
    """1つのインラインscriptを node --check で検査し、(成功, メッセージ) を返す。"""
    kind = classify(script)
    code = "".join(script["parts"])
    suffix = ".mjs" if kind == "module" else ".js"
    # 元HTMLの行番号に合わせるための空行パディング
    padded = "\n" * max(0, script["start_line"] - 1) + code
    fd, tmp_path = tempfile.mkstemp(suffix=suffix, prefix="inline-js-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp:
            tmp.write(padded)
        result = subprocess.run(
            ["node", "--check", tmp_path],
            capture_output=True,
            text=True,
            timeout=120,
        )
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
    label = (
        f"script #{index + 1} ({kind}, HTML {script['start_line']}行目付近, "
        f"{len(code)}文字)"
    )
    if result.returncode == 0:
        return True, f"OK: {label}"
    detail = (result.stderr or result.stdout).strip()
    # 一時ファイル名を元HTML名に置き換えて読みやすくする
    detail = detail.replace(tmp_path, html_path)
    return False, f"::error file={html_path}::{label} に構文エラー\n{detail}"


def main(argv):
    html_path = argv[1] if len(argv) > 1 else "index.html"
    if not os.path.isfile(html_path):
        print(f"::error file={html_path}::ファイルがありません: {html_path}")
        return 1
    scripts = collect_scripts(html_path)
    counts = {"external": 0, "module": 0, "classic": 0, "non-js": 0}
    failures = 0
    checked = 0
    for i, script in enumerate(scripts):
        kind = classify(script)
        counts[kind] += 1
        if kind in ("external", "non-js"):
            print(f"SKIP: script #{i + 1} ({kind})")
            continue
        checked += 1
        ok, message = check_script(script, i, html_path)
        print(message)
        if not ok:
            failures += 1
    print(
        f"script要素 {len(scripts)}件: classic={counts['classic']} "
        f"module={counts['module']} external={counts['external']} "
        f"non-js={counts['non-js']} / 検査 {checked}件 / 失敗 {failures}件"
    )
    if checked == 0:
        print("::error::検査対象のインラインscriptが見つかりませんでした")
        return 1
    if failures:
        print("インラインJavaScriptの構文検査に失敗しました")
        return 1
    print("OK: インラインJavaScriptの構文に問題ありません")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
