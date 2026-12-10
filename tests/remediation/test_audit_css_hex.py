"""Audit VB-03 (re-verification 2026-12-09): colours belong in tokens.

The stylesheets used 485 hard-coded #hex colours outside their :root token
blocks, so a theme change or a contrast fix had to find each one by hand. The
privacy page's six are now tokens. The rest are recorded per file in
tools/css_hex_baseline.json, and this gate holds the count: a file may not use
more #hex colours outside :root than its baseline, a new stylesheet may use
none, and a file that drops below its baseline must lower the baseline too, so
the number only goes down. Offline, no network.
"""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("check_css_hex", ROOT / "tools" / "check_css_hex.py")
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)


class TheStylesheetsHoldTheBaseline(unittest.TestCase):
    def test_no_stylesheet_gains_a_hard_coded_colour(self):
        base = json.loads(H.BASELINE.read_text(encoding="utf-8"))
        self.assertEqual(H.compare(H.counts(), base), [])

    def test_the_baseline_covers_the_stylesheets_we_ship(self):
        base = json.loads(H.BASELINE.read_text(encoding="utf-8"))
        for path in ("public/app/styles/app.css", "public/privacy.css", "public/not-found.css"):
            self.assertIn(path, base)

    def test_the_privacy_page_uses_tokens_only(self):
        self.assertEqual(H.outside_root((ROOT / "public" / "privacy.css").read_text(encoding="utf-8")), [])
        base = json.loads(H.BASELINE.read_text(encoding="utf-8"))
        self.assertEqual(base["public/privacy.css"], 0)

    def test_the_total_never_rises_above_the_first_record(self):
        base = json.loads(H.BASELINE.read_text(encoding="utf-8"))
        self.assertLessEqual(sum(base.values()), 485)


class TheCounterItself(unittest.TestCase):
    CSS = (":root{--bg:#fff;--fg:#111}\n"
           "@media (prefers-color-scheme:dark){:root{--bg:#000;--fg:#eee}}\n"
           "/* a comment #abcdef is not a colour */\n"
           ".a{color:#123;background:var(--bg)}\n"
           "@media (max-width:600px){.b{border:1px solid #12345678}}\n"
           "#main{color:var(--fg)}\n")

    def test_root_blocks_comments_and_id_selectors_do_not_count(self):
        # #main is an id selector, not a colour: the pattern needs a hex digit run
        # of 3-8 that ends at a word boundary, and "main" has no hex digits.
        self.assertEqual(H.outside_root(self.CSS), ["#123", "#12345678"])

    def test_a_rise_a_fall_and_a_new_file_are_each_reported(self):
        problems = H.compare({"a.css": 3, "b.css": 1, "new.css": 2},
                             {"a.css": 2, "b.css": 4, "gone.css": 1})
        text = "\n".join(problems)
        self.assertIn("a.css: 3 hard-coded colours outside :root, 2 allowed", text)
        self.assertIn("b.css: 1 now, baseline 4", text)
        self.assertIn("new.css: 2 hard-coded colours outside :root, 0 allowed", text)
        self.assertIn("gone.css: in the baseline but gone", text)
        self.assertEqual(H.compare({"a.css": 2}, {"a.css": 2}), [])

    def test_vendor_files_are_not_ours(self):
        with tempfile.TemporaryDirectory() as d:
            pub = Path(d) / "public"
            (pub / "vendor").mkdir(parents=True)
            (pub / "vendor" / "lib.css").write_text(".x{color:#fff}", encoding="utf-8")
            (pub / "own.css").write_text(".x{color:#fff}", encoding="utf-8")
            self.assertEqual(H.counts(pub), {"public/own.css": 1})


if __name__ == "__main__":
    unittest.main(verbosity=2)
