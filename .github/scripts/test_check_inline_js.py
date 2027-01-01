#!/usr/bin/env python3
"""check-inline-js.py の抽出・分類・検出テスト。

実行: python3 .github/scripts/test_check_inline_js.py
構文エラーを含むテスト用JSが検出されること等を確認する。
"""

import importlib.util
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "check_inline_js", os.path.join(HERE, "check-inline-js.py")
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def write_html(body):
    fd, path = tempfile.mkstemp(suffix=".html")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(body)
    return path


class TestCollectAndClassify(unittest.TestCase):
    def test_classic_module_external_nonjs(self):
        path = write_html(
            "<html><head>\n"
            "<script>const a = 1;</script>\n"
            '<script type="module">import x from "./x.js";</script>\n'
            '<script src="app.js"></script>\n'
            '<script type="application/json">{"a": 1}</script>\n'
            "</head></html>\n"
        )
        try:
            scripts = mod.collect_scripts(path)
            kinds = [mod.classify(s) for s in scripts]
            self.assertEqual(kinds, ["classic", "module", "external", "non-js"])
            self.assertEqual(scripts[0]["start_line"], 2)
        finally:
            os.unlink(path)

    def test_script_end_inside_string_follows_html_rules(self):
        # HTMLでは文字列内でも </script> でscript要素が終わる（ブラウザと同じ）
        path = write_html(
            '<script>const s = "</scr' + 'ipt>";</script>\n'
            "<script>const b = 2;</script>\n"
        )
        try:
            scripts = mod.collect_scripts(path)
            self.assertEqual(len(scripts), 2)
            self.assertIn("const s", "".join(scripts[0]["parts"]))
        finally:
            os.unlink(path)


class TestSyntaxCheck(unittest.TestCase):
    def check(self, html):
        path = write_html(html)
        try:
            scripts = mod.collect_scripts(path)
            results = []
            for i, s in enumerate(scripts):
                if mod.classify(s) in ("classic", "module"):
                    results.append(mod.check_script(s, i, path))
            return results
        finally:
            os.unlink(path)

    def test_valid_classic_passes(self):
        results = self.check("<script>function f(){ return 1; } f();</script>")
        self.assertTrue(results[0][0], results[0][1])

    def test_syntax_error_is_detected(self):
        results = self.check("<script>const x = ;</script>")
        self.assertFalse(results[0][0])

    def test_module_syntax_passes_as_module(self):
        results = self.check(
            '<script type="module">import x from "./x.js"; export const y = x;</script>'
        )
        self.assertTrue(results[0][0], results[0][1])

    def test_module_error_is_detected(self):
        results = self.check('<script type="module">export const = 1;</script>')
        self.assertFalse(results[0][0])

    def test_main_exit_code_on_error_html(self):
        path = write_html("<script>if ( {</script>")
        try:
            self.assertEqual(mod.main(["check-inline-js.py", path]), 1)
        finally:
            os.unlink(path)

    def test_main_exit_code_on_valid_html(self):
        path = write_html("<script>const ok = true;</script>")
        try:
            self.assertEqual(mod.main(["check-inline-js.py", path]), 0)
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
