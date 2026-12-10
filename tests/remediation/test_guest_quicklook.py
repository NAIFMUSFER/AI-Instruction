"""Verify the Apple Quick Look launch markup, first-party files and hosting contract."""
from html.parser import HTMLParser
from pathlib import Path
import re
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "public"
MODEL = "/guest-plans/apartment-20x25.usdz"
THUMB = "/guest-plans/apartment-20x25-preview.jpg"
# Audit PERF-08: the studio and the fallback carry the link hidden on every other device;
# its 62×44 picture is a 124×88 thumbnail, fetched lazily, not the 1280×854 preview.
SMALL = "/guest-plans/apartment-20x25-thumb.jpg"


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = None
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a":
            self.active = (attrs, [], [])
            self.links.append(self.active)
        elif self.active:
            self.active[1].append((tag, attrs))

    def handle_endtag(self, tag):
        if tag == "a":
            self.active = None

    def handle_data(self, data):
        if self.active and data.strip():
            self.active[2].append(data.strip())


class QuickLook(unittest.TestCase):
    def check_launch(self, markup, thumb=THUMB):
        parser = Links()
        parser.feed(markup)
        native, = [item for item in parser.links if item[0].get("rel") == "ar"]
        anchor, children, text = native
        self.assertEqual(anchor["href"], MODEL)
        self.assertNotIn("download", anchor)
        self.assertIn("الآيفون", anchor["aria-label"])
        self.assertEqual([tag for tag, _ in children], ["img"])
        self.assertEqual(children[0][1]["src"], thumb)
        if thumb == SMALL:
            self.assertEqual((children[0][1].get("loading"), children[0][1].get("decoding")), ("lazy", "async"))
        self.assertEqual(text, [], "iOS Quick Look requires the image as the sole child")
        return {item[0]["href"] for item in parser.links}

    def test_standalone_page(self):
        page = (PUBLIC / "guest-plans/apartment-iphone.html").read_text()
        routes = self.check_launch(page)
        self.assertIn("/?guest=1&example=apartment-20x25", routes)
        self.assertIn("/guest-plans/apartment-floor-0.svg", routes)
        self.assertNotIn("<script", page)
        self.assertIn("Safari", page)
        self.assertIn("الأصلي", page)
        self.assertTrue((PUBLIC / THUMB[1:]).read_bytes().startswith(b"\xff\xd8\xff"))
        self.assertTrue((PUBLIC / "guest-plans/apartment-floor-0.svg").is_file())

    def test_studio_and_fallback(self):
        for relative, link in [("ui/guest-workspace.js", "guestNativeSample"),
                               ("boot/engine-guard.js", "guestFallbackNative")]:
            source = (PUBLIC / "app" / relative).read_text()
            fragment = re.search(r'<a id="' + link + r'".*?</a>', source).group()
            self.check_launch(fragment, SMALL)
        raw = (PUBLIC / SMALL[1:]).read_bytes()
        self.assertTrue(raw.startswith(b"\xff\xd8\xff"))
        self.assertLess(len(raw), 8000, "a thumbnail, not the 100 KB preview")
        sof = raw.find(b"\xff\xc0")
        self.assertEqual((int.from_bytes(raw[sof + 7:sof + 9], "big"), int.from_bytes(raw[sof + 5:sof + 7], "big")), (124, 88))

    def test_shown_only_where_quick_look_opens(self):
        # Review 2026-12-08 (FM-16): Android showed «فتح مجسّم المثال على الآيفون», which
        # downloaded a .usdz nothing there opens. Both links ask the browser (rel="ar") and iOS.
        studio = (PUBLIC / "app/ui/guest-workspace.js").read_text()
        guard = (PUBLIC / "app/boot/engine-guard.js").read_text()
        self.assertIn("nativeSample.hidden = !quickLook || !matchesNativeSample();", studio)
        shows = [line.strip() for line in studio.splitlines()
                 if "nativeSample.hidden = " in line and "nativeSample.hidden = true;" not in line]
        self.assertEqual(shows, ["nativeSample.hidden = !quickLook || !matchesNativeSample();"],
                         "no other place shows the link")
        for source, probe in [(studio, "document.createElement('a').relList?.supports?.('ar')"),
                              (guard, "probe.relList.supports('ar')")]:
            self.assertIn(probe, source)
            self.assertIn("/iPad|iPhone|iPod/.test(", source)
        self.assertIn("+(appleQuickLook()?'<a id=\"guestFallbackNative\"", guard)

    def test_usdz_served_inline(self):
        with (ROOT / "netlify.toml").open("rb") as stream:
            rules = tomllib.load(stream)["headers"]
        mime, = [rule["values"]
                 for rule in rules if rule["for"] == "/guest-plans/*.usdz"]
        self.assertEqual(mime["Content-Type"], "model/vnd.usdz+zip")
        self.assertEqual(mime["Content-Disposition"], "inline")


if __name__ == "__main__":
    unittest.main()
