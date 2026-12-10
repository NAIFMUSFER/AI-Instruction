"""Audit VB-07 (re-verification 2026-12-09): no text smaller than 12px.

140 rules set text at 9, 10, 10.5, 11 or 11.5 px: chips, badges, captions and
table notes that were hard to read on a phone. All are 12px now, in the
stylesheets and in the build scripts that write the generated app.css blocks.
This gate fails when a stylesheet under public/ (vendor excepted), an inline
style in a page or module, or a tools/build_*.py script sets a font size below
12px, in px, pt, rem or em (16px to the rem). Offline, no network.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SIZE = re.compile(r"font(?:-size)?\s*:\s*[^;}\"'`]*?(?<![\w.-])(\d*\.?\d+)(px|pt|rem|em)\b", re.I)
JS_SIZE = re.compile(r"fontSize\s*[=:]\s*['\"`](\d*\.?\d+)(px|pt|rem|em)", re.I)
PX = {"px": 1.0, "pt": 4 / 3, "rem": 16.0, "em": 16.0}
# Sizes that are not screen text. The visitor's fallback plan draws its labels
# in an SVG whose viewBox is in metres (engine-guard.js), so 0.6 there is 0.6 m
# of plan, which the plan's own scale turns into readable text.
NOT_SCREEN_TEXT = {("public/app/styles/guest-workspace.css", "0.6px")}


def small_sizes(text):
    """(size, unit) pairs under 12px in a stylesheet, page or script text."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    out = []
    for m in list(SIZE.finditer(text)) + list(JS_SIZE.finditer(text)):
        n, unit = float(m.group(1)), m.group(2).lower()
        if n * PX[unit] < 11.995:
            out.append(m.group(1) + unit)
    return out


def files():
    pub = ROOT / "public"
    for p in sorted(pub.rglob("*")):
        rel = p.relative_to(pub).parts
        if p.is_file() and "vendor" not in rel and p.suffix in (".css", ".html", ".js", ".mjs"):
            yield p
    yield from sorted((ROOT / "tools").glob("build_*.py"))


class NoSmallText(unittest.TestCase):
    def test_no_file_sets_text_below_12px(self):
        found = {}
        for p in files():
            rel = p.relative_to(ROOT).as_posix()
            s = [x for x in small_sizes(p.read_text(encoding="utf-8", errors="replace"))
                 if (rel, x) not in NOT_SCREEN_TEXT]
            if s:
                found[rel] = s
        self.assertEqual(found, {})

    def test_each_exception_still_exists(self):
        for rel, size in NOT_SCREEN_TEXT:
            self.assertIn(size, small_sizes((ROOT / rel).read_text(encoding="utf-8")), rel)

    def test_the_generated_blocks_come_from_scripts_that_also_hold_to_12px(self):
        self.assertGreaterEqual(len(list((ROOT / "tools").glob("build_*_browser.py"))), 5)
        self.assertTrue((ROOT / "tools" / "build_workspace_ui.py").exists())


class TheMatcherItself(unittest.TestCase):
    def test_px_pt_rem_and_shorthand_are_read(self):
        self.assertEqual(small_sizes(".a{font-size:11px}.b{font:700 10.5px/1.2 x}"
                                     ".c{font-size:.7rem}.d{font-size:8pt}"), ["11px", "10.5px", ".7rem", "8pt"])

    def test_12px_and_larger_pass(self):
        self.assertEqual(small_sizes(".a{font-size:12px}.b{font:600 13px x}.c{font-size:1rem}"
                                     ".d{font-size:9pt;}"), [])

    def test_line_heights_and_letter_spacing_are_not_sizes(self):
        self.assertEqual(small_sizes(".a{font:600 13px/1.1 x;letter-spacing:.5px}"
                                     ".b{line-height:10px}"), [])

    def test_inline_script_sizes_are_read(self):
        self.assertEqual(small_sizes("el.style.fontSize = '10px'"), ["10px"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
