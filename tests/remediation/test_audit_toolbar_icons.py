"""Audit VB-08 (re-verification 2026-12-09): the 3D toolbar's icons are ours.

The visitor's 3D toolbar (#camBar) drew its buttons with emoji, and the
panel's upload and generate buttons did too. An emoji is drawn by each
system's own font, so the toolbar looked different on every phone and some
glyphs (⬛ ▱) read as nothing. They are now SVG symbols from one sprite in
public/index.html, each used by <use>, drawn in the button's own colour.

This checks the page source, offline: every toolbar button has one icon whose
symbol exists, no emoji is left in the toolbar or on the two panel buttons,
the sprite and the icons are hidden from screen readers (the buttons keep
their aria-label and visible label), and the visitor's rewrite of the upload
label keeps the icon.
"""
from html.parser import HTMLParser
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
INDEX = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
GUEST = (ROOT / "public" / "app" / "ui" / "guest-workspace.js").read_text(encoding="utf-8")
CSS = (ROOT / "public" / "app" / "styles" / "app.css").read_text(encoding="utf-8")
EMOJI = re.compile("[←-⯿■-◿\U0001F000-\U0001FAFF️]")


def section(start, end):
    i = INDEX.index(start)
    return INDEX[i:INDEX.index(end, i)]


class Buttons(HTMLParser):
    """The toolbar's buttons: each one's icon uses and its visible words."""
    def __init__(self):
        super().__init__()
        self.buttons, self.cur, self.depth = [], None, 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "button":
            self.cur = {"attrs": a, "uses": [], "svgs": [], "text": ""}
        elif self.cur is not None and tag == "svg":
            self.cur["svgs"].append(a)
        elif self.cur is not None and tag == "use":
            self.cur["uses"].append(a.get("href", ""))

    def handle_endtag(self, tag):
        if tag == "button" and self.cur is not None:
            self.buttons.append(self.cur)
            self.cur = None

    def handle_data(self, data):
        if self.cur is not None:
            self.cur["text"] += data


class ToolbarIcons(unittest.TestCase):
    BAR = section('<div id="camBar"', '<div id="measHUD">')
    SPRITE = section('<svg class="acs-sprite"', "</svg>")

    def symbols(self):
        return set(re.findall(r'<symbol id="([\w-]+)" viewBox="0 0 24 24">', self.SPRITE))

    def test_every_toolbar_button_has_one_icon_from_the_sprite(self):
        p = Buttons()
        p.feed(self.BAR)
        self.assertEqual(len(p.buttons), 12)       # the cinematic view is the twelfth
        for b in p.buttons:
            self.assertEqual(len(b["uses"]), 1, b["attrs"])
            self.assertIn(b["uses"][0].lstrip("#"), self.symbols())
            svg = b["svgs"][0]
            self.assertEqual((svg.get("class"), svg.get("aria-hidden"), svg.get("focusable")),
                             ("cam-ico", "true", "false"))
            self.assertTrue(b["attrs"].get("aria-label"))
            self.assertTrue(b["text"].strip(), "each button keeps its visible label")

    def test_no_emoji_is_left_on_the_toolbar_or_the_two_panel_buttons(self):
        self.assertEqual(EMOJI.findall(self.BAR), [])
        upload = section('<label class="filebtn" for="impFile">', "<input")
        generate = section('<button class="btn" id="genLLM">', "</button>")
        for part in (upload, generate):
            self.assertEqual(EMOJI.findall(part), [], part)
            self.assertIn('class="btn-ico"', part)

    def test_the_sprite_is_hidden_and_every_icon_used_is_drawn(self):
        self.assertIn('aria-hidden="true"', self.SPRITE[:120])
        used = set(re.findall(r'<use href="#([\w-]+)"/>', INDEX))
        self.assertTrue(used)
        self.assertLessEqual(used, self.symbols())
        self.assertIn(".acs-sprite{position:absolute;width:0;height:0;overflow:hidden}", CSS)
        self.assertRegex(CSS, r"\.cam-ico,\.btn-ico\{[^}]*stroke:currentColor")

    def test_the_visitor_label_rewrite_keeps_the_icon(self):
        self.assertNotIn("uploadLabel.firstChild.textContent", GUEST)
        self.assertIn("n.nodeType === 3 && n.textContent.trim()", GUEST)
        self.assertNotIn("📎", GUEST)


if __name__ == "__main__":
    unittest.main(verbosity=2)
