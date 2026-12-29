"""The page a visitor gets for an address that does not exist (review 2026-12-08, FM-13).

Netlify answered a missing address with its own English page. It serves
public/404.html instead, with status 404, for any path it cannot find. The page is
Arabic and right to left, styled by a stylesheet only (the site's CSP is
style-src 'self' and script-src 'self' plus one hash), and leads back: to the home
page and to the studio without an account.

Offline: reads the files.
"""
from __future__ import annotations

import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = (ROOT / "public/404.html").read_text(encoding="utf-8")
SHEET_PATH = ROOT / "public/not-found.css"


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.links, self.anchors, self.attrs, self.handlers = [], [], [], {}, []
        self.title, self._title, self._anchor = "", False, None

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        self.tags.append(tag)
        self.attrs.setdefault(tag, d)
        self.handlers += [(tag, k) for k, _ in attrs if k.startswith("on")]
        if tag == "link":
            self.links.append(d)
        if tag == "a":
            self._anchor = [d.get("href"), ""]
        self._title = tag == "title"

    def handle_endtag(self, tag):
        if tag == "a" and self._anchor:
            self.anchors.append((self._anchor[0], self._anchor[1].strip()))
            self._anchor = None
        self._title = False

    def handle_data(self, data):
        if self._title:
            self.title += data
        if self._anchor:
            self._anchor[1] += data


DOC = Page()
DOC.feed(PAGE)


class NotFound(unittest.TestCase):
    def test_it_is_arabic_and_right_to_left(self):
        self.assertEqual((DOC.attrs["html"].get("lang"), DOC.attrs["html"].get("dir")), ("ar", "rtl"))
        self.assertEqual(DOC.title, "الصفحة غير موجودة · ACS Cube · استوديو البناء")
        self.assertIn("<h1>لم نجد هذه الصفحة</h1>", PAGE)
        text = re.sub(r"<[^>]+>|<!--.*?-->", " ", PAGE.split("<body>", 1)[1], flags=re.S)
        self.assertIn("ACS Cube", text)
        self.assertEqual(re.findall(r"\b(?!ACS\b)[A-Za-z]{3,}\b", text.replace("ACS Cube", "")), [], "only the brand is in English")

    def test_it_leads_home_and_into_the_studio_without_an_account(self):
        self.assertIn(("/?guest=1", "جرّب بدون حساب"), DOC.anchors)
        # «/» opens the studio for whoever closed the first page before (outside check 2026-12-29).
        self.assertIn(("/?intro=1", "الصفحة الرئيسية"), DOC.anchors)
        # It answers at any depth (/a/b/c), so every address it uses is absolute.
        for link in [href for href, _ in DOC.anchors] + [l.get("href") for l in DOC.links]:
            self.assertTrue(link.startswith("/"), link)

    def test_its_look_comes_from_a_stylesheet_the_csp_allows(self):
        self.assertNotIn("style", DOC.tags, "no <style> block")
        self.assertNotRegex(PAGE, r"\sstyle\s*=", "no style= attribute")
        self.assertNotIn("script", DOC.tags, "no script: nothing for the CSP to refuse")
        self.assertEqual(DOC.handlers, [])
        sheets = [l["href"] for l in DOC.links if l.get("rel") == "stylesheet"]
        self.assertEqual(sheets, ["/not-found.css"])
        sheet = SHEET_PATH.read_text(encoding="utf-8")
        self.assertNotRegex(sheet, r"@import|https?://|url\(", "the sheet loads nothing else")
        self.assertIn("prefers-color-scheme:dark", sheet)

    def test_it_shows_the_mark_the_first_page_shows(self):
        # Outside check 2026-12-29: this page drew the phone icon's house, the first page and
        # the sign-in card the cube. The house stays where the phone icon itself is meant (/install/).
        self.assertNotIn("img", DOC.tags)
        def shape(path):
            sheet = path.read_text(encoding="utf-8")
            return re.sub(r"\s+", "", re.search(r"clip-path:\s*(polygon\(50% 0[^)]*\))", sheet).group(1))
        self.assertEqual(shape(SHEET_PATH), shape(ROOT / "public/app/styles/app.css"))

    def test_it_carries_the_tab_icon(self):
        icons = [l.get("href") for l in DOC.links if l.get("rel") == "icon"]
        self.assertEqual(icons, ["/icons/favicon-32.png"])
        self.assertTrue((ROOT / "public/icons/favicon-32.png").is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
