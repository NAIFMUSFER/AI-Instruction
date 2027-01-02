"""The privacy page and the deployment notes say what the code does (review
2026-11-30, #31 and #3).

Each statement below is checked against the behaviour it describes, so the
sentence and the code cannot drift apart again:

- an uploaded original can be deleted from the interface (the page said no tool
  existed: plan-upload.mjs has the button, acs_plan_sources.delete_source the action);
- what the full designer sends to the AI provider: a PDF's chosen page alone,
  never the whole file (the page said only the preview reaches the provider), and
  the files are deleted from the provider when the run ends, with an expiry asked
  for at upload; the start notice in the workspace says the same;
- which AI company is asked first for which kind of building, from the routing itself;
- render.yaml's ACS_DESIGNER_USER_IDS: «*» opens the designer to every account,
  with the limits; a named account is exempt from them;
- what it costs, how to begin and how to reach us (2026-12-29): pricing.html and
  help.html say only what the owner decided and what the code does, and every
  public page links to them.

Offline: no network, no provider, no database.
"""
from __future__ import annotations

import io
import os
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import acs_agent_designer as D  # noqa: E402
import acs_anthropic_text as AT  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_openai as OA  # noqa: E402
import acs_openai_design as OD  # noqa: E402
import acs_plan_sources as PS  # noqa: E402

PRIVACY = (ROOT / "public/privacy.html").read_text(encoding="utf-8")
UPLOAD_UI = (ROOT / "public/app/ui/plan-upload.mjs").read_text(encoding="utf-8")
WORKSPACE_UI = (ROOT / "public/app/ui/connected-workspace.mjs").read_text(encoding="utf-8")
RENDER = (ROOT / "render.yaml").read_text(encoding="utf-8")
ARABIC, ENGLISH = PRIVACY.split('<section class="card en"', 1)


def plain(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html))


class DeletingAnOriginal(unittest.TestCase):
    BUTTON = "حذف الملف من المشروع"

    def test_the_page_names_the_delete_control_the_interface_has(self):
        for gone in ("ولا تتوفر حاليًا أداة لحذفه من الواجهة", "the interface currently has no deletion control"):
            self.assertNotIn(gone, PRIVACY)
        self.assertIn("ويحذفه من رفعه من المشروع بزر «%s»" % self.BUTTON, plain(ARABIC))
        self.assertIn("whoever uploaded it can delete it from the project with “%s”" % self.BUTTON, plain(ENGLISH))

    def test_the_control_and_its_action_exist(self):
        self.assertIn('<button id="cwDeleteSource" type="button" data-mutate disabled>%s</button>' % self.BUTTON, UPLOAD_UI)
        self.assertIn("api({action:'delete',source_id:id})", UPLOAD_UI)
        deleted = []

        class Store:
            def _request(self, method, path, payload=None, prefer=None):
                if method == "DELETE":
                    deleted.append(path)
                    return [{"id": "x"}]
                return []
        row = {"id": "66666666-6666-4666-8666-000000000001", "created_by": "a", "sha256": "a" * 64}
        with patch.object(PS, "source", return_value=row), patch.object(PS, "object_request") as objects:
            PS.delete_source(Store(), "55555555-5555-4555-8555-555555555555", "a", row["id"])
        self.assertTrue(deleted and objects.call_args_list, "the uploader's delete removes the row and its files")


class WhatTheDesignerSends(unittest.TestCase):
    def test_the_page_says_the_chosen_page_alone_goes_to_anthropic_and_is_deleted(self):
        arabic, english = plain(ARABIC), plain(ENGLISH)
        self.assertNotIn("تُرسل المعاينة عند بدء قراءة المخطط أو طلب تعديله. الملف الأصلي", arabic,
                         "the page no longer says only the preview reaches the provider")
        for words in ("وعند بدء «التصميم الكامل» من مخططك تُرسل الصفحة المختارة لكل دور إلى Anthropic",
                      "من ملف PDF تُقتطع الصفحة المختارة وحدها على خادم ACS ولا يُرسل الملف كله",
                      "وملف DXF يُرسل كاملًا مع صورة الجزء المختار منه",
                      "تحذف ACS هذه الملفات من Anthropic بعد انتهاء التصميم، اكتمل أو تعثّر، وعند حذف المشروع أو الحساب",
                      "أن تنتهي صلاحيتها بعد يوم واحد"):
            self.assertIn(words, arabic)
        for words in ("from a PDF only the chosen page, cut out on the ACS server, never the whole file",
                      "ACS deletes these files from Anthropic when the design ends, finished or not, and when the "
                      "project or the account is deleted", "expire after one day"):
            self.assertIn(words, english)

    def test_a_pdf_is_cut_to_the_chosen_page_before_it_is_sent(self):
        from test_designer_workspace import pdf_plain, two_page_pdf
        pdf = two_page_pdf()
        rows = {"s1": ({"id": "s1", "media_type": "application/pdf", "page": 2}, pdf)}
        with patch.object(PS, "read_source", lambda store, project, sid, part="original": rows[sid]), \
                patch.object(PS, "check_file_scale", lambda *a: None):
            plan = DW.read_plan(None, "p", {"mode": "preserve", "scale": None, "north": "up",
                                            "floors": [{"source_id": "s1", "level": 0}]})
        [floor] = plan["floors"]
        self.assertNotEqual(floor["data"], pdf)
        self.assertEqual(floor["page"], 1)
        self.assertIn(b"UPPER-FLOOR-PAGE", pdf_plain(floor["data"]))
        self.assertNotIn(b"GROUND-FLOOR-PAGE", pdf_plain(floor["data"]))

    def test_the_files_expire_after_one_day_and_are_deleted_when_the_run_ends(self):
        self.assertEqual(D.PLAN_FILE_EXPIRES_S, 24 * 3600, "«بعد يوم واحد»")
        deleted = []
        with patch.object(D, "delete_files", lambda ids, client=None: (deleted.extend(ids) or (list(ids), []))):
            out = DW.purge_now({"id": "j", "checkpoint": {"kind": DW.KIND, "plan_files": ["file_abcdefgh01"]}})
        self.assertEqual((deleted, out["plan_files_deleted"], out["plan_files"]), (["file_abcdefgh01"],) * 2 + ([],))

    def test_the_workspace_says_the_same_before_the_design_starts(self):
        notice = re.search(r"export const PLAN_TO_PROVIDER='([^']+)';", WORKSPACE_UI).group(1)
        for words in ("نرسل المخطط إلى خدمة خارجية للتصميم", "من ملف PDF الصفحة المختارة وحدها لكل دور",
                      "وملف DXF كاملًا مع صورة الجزء المختار", "نحذف الملفات المرفوعة من هذه الخدمة بعد انتهاء التصميم"):
            self.assertIn(words, notice)
        self.assertNotRegex(notice.lower(), "openai|anthropic|claude")
        self.assertIn("confirmPaid(planUpload.named(source)+' '+designConfirmation(state,BRIEF_TO_PROVIDER,PLAN_TO_PROVIDER),", WORKSPACE_UI, "shown in the confirmation of a design from a drawing")


class WhichCompanyIsAskedFirst(unittest.TestCase):
    """The page said one company designs from text and the other is a backup, while the
    routing (acs_openai_design.services) already sent nine kinds of building to the other
    one first (audit 25 Dec 2026). The sentence is held to the routing itself."""

    def asked_first(self):
        """{program id: the company the live server would ask first} for every open kind."""
        import acs_programs as P
        import acs_type_scopes as TS
        with patch.object(OA, "enabled", lambda: True), patch.object(AT, "enabled", lambda: True):
            return {kind: OD.services("", kind)[0].PROVIDER for kind in P.PROGRAMS if kind not in TS.closed_types()}

    def test_the_page_names_exactly_the_kinds_the_routing_sends_to_the_second_company(self):
        import acs_programs as P
        routed = {P.PROGRAMS[kind]["name_ar"] for kind, to in self.asked_first().items() if to == "anthropic"}
        said = re.search(r"إلى Anthropic أولًا:.*?لهذه الأنواع: ([^.]+)\.", plain(ARABIC)).group(1)
        self.assertEqual({name.strip() for name in said.split("،")}, routed)
        english = re.search(r"Anthropic first:.*?from a description of ([^.]+)\.", plain(ENGLISH)).group(1)
        self.assertEqual(len(re.split(r",| or ", english)), len(routed), "the English line names as many: " + english)

    def test_every_other_kind_and_every_written_request_goes_to_the_first_company(self):
        first = {kind for kind, to in self.asked_first().items() if to == "openai"}
        self.assertIn("villa", first, "the page names the villa on the first company's line")
        arabic = plain(ARABIC)
        self.assertIn("إلى OpenAI أولًا: «قراءة ذكية بالذكاء الاصطناعي»، والتوليد السريع، والتعديل بالكتابة، والتصميم الكامل من الوصف "
                      "للفيلا ولكل نوع مبنى لا يذكره السطر التالي", arabic)
        # One door for a reading, a quick generation and a written edit (acs_understand._llm_text):
        # text asks the first company, a picture never does.
        import acs_understand as U
        with patch.object(OA, "enabled", lambda: True), patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-ant-" + "f" * 40}):
            self.assertIs(U.text_service()[0], OA)
        self.assertIn("to = text_service()[0] if content is None else None",
                      (ROOT / "acs_understand.py").read_text(encoding="utf-8"))
        self.assertIn("المخطط الذي ترفعه، سواء طلبت قراءته أو تصميمًا كاملًا منه", arabic)
        for gone in ("احتياطيًا", "acts as a backup", "is the default for text"):
            self.assertNotIn(gone, PRIVACY)

    def test_the_page_names_the_company_of_the_reading_of_facts(self):
        """That reading asks one company by name (acs_facts_read.SERVICE), and the button «قراءة ذكية» the other one first:
        the switch in render.yaml may be 1 only while the page says so."""
        import acs_facts_read as FR
        import acs_understand as U
        switch = re.search(r"- key: ACS_READING_FACTS\n\s+value: \"(\d)\"", (ROOT / "render.yaml").read_text(encoding="utf-8"))
        first = re.search(r"<strong>إلى Anthropic أولًا:</strong>(.*?)</li>", PRIVACY, re.S).group(1)
        self.assertIs(U.text_service(FR.SERVICE)[0], AT)
        self.assertTrue(switch.group(1) == "0" or "قراءة وصفك قبل التصميم الكامل" in first, "the page sends a reading to another company than the code")

    def test_either_company_may_receive_the_text(self):
        for words, page in (("قد يصل وصفك إلى أيٍّ منهما", ARABIC), ("إن لم تستطع الشركة الأولى أن تبدأ طلبًا مكتوبًا أرسلناه إلى الأخرى", ARABIC),
                            ("Your description may reach either of them", ENGLISH)):
            self.assertIn(words, plain(page))
        with patch.object(OA, "enabled", lambda: True), patch.object(AT, "enabled", lambda: True):
            self.assertEqual([s.PROVIDER for s in OD.services("", "warehouse")], ["anthropic", "openai"])

    def test_only_one_of_them_is_asked_not_to_keep_its_response(self):
        self.assertIs(OA.payload("r", "p", 100)["store"], False)
        self.assertNotIn("store", AT.payload("r", "p", 100))
        self.assertIn("نطلب من OpenAI ألا تحفظ ردّها عندها، ولا نرسل إلى Anthropic طلبًا مثله", plain(ARABIC))
        self.assertIn("We ask OpenAI not to store its response; we send Anthropic no such request", plain(ENGLISH))

    def test_the_design_is_read_again_by_the_company_that_drew_it(self):
        for provider, module in (("anthropic", AT), ("openai", OA)):
            self.assertIs(OD.service({"checkpoint": {"provider": provider}}), module)
        self.assertIn("قد نرسل وصفك والتصميم مرة أخرى إلى الشركة التي صمّمته", plain(ARABIC))


class TheTermsAndTheFiles(unittest.TestCase):
    def test_a_copy_of_the_files_is_not_promised_from_the_account_menu(self):
        terms = plain((ROOT / "public/terms.html").read_text(encoding="utf-8"))
        self.assertIn("احتفظ بنسخة من ملفاتك: نزّل الرسومات والمجسّم والصور والملفات التي رفعتها من صفحة كل مشروع", terms)
        self.assertIn("فيعطيك ملفًا واحدًا فيه بيانات حسابك ومشاريعك، وليست فيه هذه الملفات", terms)
        self.assertNotIn("تنزيل نسخة من بياناتك متاح لك من زر", terms)
        import acs_auth_gateway as GATEWAY
        for parts in GATEWAY._EXPORT_PARTS.values():
            self.assertNotRegex(parts, r"content|bytes_b64|data_url", "the copy lists files, never their contents")


class PricesHelpAndContact(unittest.TestCase):
    """A new visitor could not tell who we are, what it costs or how to reach us
    (outside check, 2026-12-29)."""

    LINKS = ("/pricing.html", "/help.html", "/privacy.html#contact", "/terms.html", "/privacy.html")
    MAIL = 'href="mailto:whili9070@gmail.com"'

    @staticmethod
    def page(name):
        path = ROOT / "public" / name
        return path.read_text(encoding="utf-8") if path.is_file() else ""

    def test_the_two_pages_are_static_pages_of_the_same_family(self):
        for name in ("pricing.html", "help.html"):
            html = self.page(name)
            self.assertTrue(html, name + " exists")
            self.assertIn('<html lang="ar" dir="rtl">', html)
            self.assertIn('<link rel="stylesheet" href="/privacy.css">', html)
            self.assertIn('<meta name="robots" content="index,follow">', html)
            self.assertNotRegex(html, r"<script|<style|\sstyle=|\son[a-z]+=|https?://", name + ": nothing the CSP would drop")
            self.assertIn('<a href="/?intro=1">الرئيسية</a>', html)
            self.assertIn(self.MAIL, html, name + ": how to reach us, on the page itself")
            toml = (ROOT / "netlify.toml").read_text(encoding="utf-8")
            self.assertIn("for = '/%s'" % name, toml)
            self.assertIn("https://acscube.com/%s<" % name, self.page("sitemap.xml"))

    def test_the_price_page_says_what_the_owner_decided_and_nothing_else(self):
        text = plain(self.page("pricing.html"))
        for words in ("لا يُطلب منك أي دفع في الفترة التجريبية، ولا يستقبل الموقع أي مبلغ",
                      "المسودة المجانية على جهازك بلا حساب",
                      "أول تصميم كامل بالمصمم الذكي مجاني لكل حساب جديد",
                      "يُحتسب التصميم حين تُحفظ نسخته في مشروعك، ولا يُحتسب إن لم يكتمل",
                      "الأمثلة الجاهزة مجانية",
                      "أول عشرة عملاء يدفعون",
                      "99 ريالًا",
                      "مشروع سكني (فيلا أو بيت)",
                      "قبل ضريبة القيمة المضافة",
                      "ننشر أسعار المباني الأخرى في هذه الصفحة قبل أن نطلب أي دفع",
                      "تصميم مبدئي", "مكتب هندسي مرخّص"):
            self.assertIn(words, text)
        self.assertEqual(sorted(set(re.findall(r"\d+", re.sub(r"آخر تحديث: \S+ \S+ \S+|whili9070", "", text)))), ["99"],
                         "one price, and no other number that reads as one")
        # Not decided, or not ours to claim: delivery times, refunds, the code, other companies.
        for words in ("استرداد", "استرجاع", "دقيقة", "ساعة", "خلال أيام", "كود البناء", "منافس", "الأرخص", "ضمان", "199", "49"):
            self.assertNotIn(words, text)

    def test_the_first_full_design_is_free_in_the_code_too(self):
        self.assertGreaterEqual(DW.PER_ACCOUNT, 1)
        self.assertGreaterEqual(DW.per_account_limit(), 1)

    def test_the_help_page_names_the_controls_the_site_has(self):
        html = self.page("help.html")
        text = plain(html)
        for heading in ("كيف تبدأ", "ماذا يضيف الحساب", "إذا تعطّل شيء", "تواصل معنا"):
            self.assertIn(heading, text)
        source = plain(self.page("index.html")) + "".join(
            path.read_text(encoding="utf-8") for path in sorted((ROOT / "public/app").rglob("*.*js"))
            if "generated" not in path.parts)
        named = set(re.findall(r"«([^»]+)»", text))
        self.assertGreaterEqual(len(named), 7, "the page names the buttons to press")
        self.assertEqual([label for label in sorted(named) if label not in source], [], "each is on a control of the site")
        for words in ("بلا حساب", "على جهازك وحده", "مسح بيانات الموقع"):
            self.assertIn(words, text)

    def test_every_public_page_links_to_them(self):
        index = self.page("index.html")
        landing = index[index.index('id="guestIntro"'):index.index("END THE VISITOR'S LANDING")]
        card = index[index.index('class="auth-privacy"'):]
        card = card[:card.index("</nav>")]
        for name, html, links in (("the first page", landing, self.LINKS), ("the sign-in card", card, self.LINKS),
                                  ("terms", self.page("terms.html"), [x for x in self.LINKS if x != "/terms.html"]),
                                  ("privacy", self.page("privacy.html"), ("/pricing.html", "/help.html", "#contact", "/terms.html")),
                                  ("install", self.page("install/index.html"), self.LINKS), ("404", self.page("404.html"), self.LINKS),
                                  ("pricing", self.page("pricing.html"), self.LINKS[1:]), ("help", self.page("help.html"), self.LINKS[:1] + self.LINKS[2:])):
            for link in links:
                self.assertIn('href="%s"' % link, html, "%s links to %s" % (name, link))

    def test_the_sign_up_card_says_what_is_free_and_where_the_terms_are(self):
        index = self.page("index.html")
        line = re.search(r'<p id="acsAuthFree"[^>]*hidden[^>]*>(.*?)</p>', index)
        self.assertIsNotNone(line)
        self.assertIn("أول تصميم كامل بالمصمم الذكي مجاني، ولا يُطلب منك أي دفع في الفترة التجريبية", plain(line.group(1)))
        self.assertIn('href="/terms.html"', line.group(1))


class OneLookOnThePagesAroundTheSite(unittest.TestCase):
    """Outside check 2026-12-29: the terms and the privacy page were blue beside a green
    site, and one page mixed ١٨ and «القسم ٦» with 24 and 25."""

    PUBLIC = ROOT / "public"
    PAGES = ("terms.html", "privacy.html", "pricing.html", "help.html", "404.html", "install/index.html")

    def test_their_accent_is_the_site_green_in_both_themes(self):
        def values(sheet, name):
            css = (self.PUBLIC / sheet).read_text(encoding="utf-8")
            return re.findall(r"--%s:(#[0-9a-f]{6})" % name, css)
        self.assertEqual(sorted(values("privacy.css", "accent")), sorted(values("not-found.css", "primary")))
        self.assertIn(values("not-found.css", "primary")[0], values("app/styles/app.css", "ui-primary"))

    def test_their_numbers_are_written_in_one_kind_of_digits(self):
        for name in self.PAGES:
            body = (self.PUBLIC / name).read_text(encoding="utf-8").split("<body", 1)[1]
            self.assertEqual(re.findall(r"[^<>\n]{0,20}[٠-٩][^<>\n]{0,20}", re.sub(r"<!--.*?-->", "", body, flags=re.S)), [], name)


class DesignerAccounts(unittest.TestCase):
    def test_render_yaml_describes_the_list_as_the_code_reads_it(self):
        block = RENDER[RENDER.index("# ACS Designer in the workspace (beta)"):RENDER.index("- key: ACS_DESIGNER_USER_IDS")]
        text = " ".join(line.strip().lstrip("#").strip() for line in block.splitlines())
        self.assertNotIn("account ids that may start a full design; empty = nobody", text)
        for words in ("«*» opens the full design to every signed-in account",
                      "held to the per-account daily designs and the shared daily cost cap",
                      "is exempt from both limits", "Empty = nobody"):
            self.assertIn(words, text)
        named = "11111111-1111-4111-8111-111111111111"
        with patch.dict(os.environ, {"ACS_DESIGNER_USER_IDS": "*," + named}):
            self.assertEqual((DW.enabled("anyone"), DW.unlimited("anyone")), (True, False), "«*»: open, with the limits")
            self.assertEqual((DW.enabled(named), DW.unlimited(named)), (True, True), "named: exempt")
        with patch.dict(os.environ, {"ACS_DESIGNER_USER_IDS": ""}):
            self.assertFalse(DW.enabled("anyone"), "empty: nobody")


class SpeakingInsteadOfTyping(unittest.TestCase):
    """Launch goal «الكلام» (2026-12-09): the page names the button the workspace draws,
    says the browser's service turns the voice into text, and the module sends nothing."""

    VOICE = (ROOT / "public/app/ui/voice-input.mjs").read_text(encoding="utf-8")
    NETLIFY = (ROOT / "netlify.toml").read_text(encoding="utf-8")

    def words(self, key):
        found = re.search(key + r": '([^']+)'", self.VOICE)
        self.assertIsNotNone(found, key)
        return found.group(1)

    def test_the_page_names_the_buttons_the_module_draws(self):
        start, stop = self.words("start"), self.words("stop")
        self.assertIn("عند ضغطك «%s»" % start, plain(ARABIC))
        self.assertIn("حين تضغط «%s»" % stop, plain(ARABIC))
        self.assertIn("When you press “%s”" % start, plain(ENGLISH))
        self.assertIn("when you press “%s”" % stop, plain(ENGLISH))

    def test_the_voice_never_reaches_acs(self):
        self.assertIn("لا يصل صوتك إلى ACS", plain(ARABIC))
        self.assertIn("Your voice never reaches ACS", plain(ENGLISH))
        for call in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket"):
            self.assertNotIn(call, self.VOICE)

    def test_the_microphone_is_allowed_to_this_site_only(self):
        policy = re.search(r'Permissions-Policy\s*=\s*"([^"]+)"', self.NETLIFY).group(1)
        self.assertIn("microphone=(self)", policy)
        self.assertIn("attachVoiceInput($('cwBrief'),{after:$('cwBriefCount')});attachVoiceInput($('cwChat'));", WORKSPACE_UI)


class WhoRunsAcsAndHowToReachIt(unittest.TestCase):
    """Owner 2026-12-11: the studio is «استوديو البناء» and the contact address is the
    owner's own. The page, security.txt and every link to the contact section agree."""

    MAIL = "whili9070@gmail.com"
    SECURITY = (ROOT / "public/.well-known/security.txt").read_text(encoding="utf-8")

    def test_the_page_names_the_studio_and_its_address_in_both_languages(self):
        section = re.search(r'<section class="card" id="contact">(.*?)</section>', ARABIC, re.S)
        self.assertIsNotNone(section, "section 7 carries the id the links point at")
        text = plain(section.group(1))
        self.assertIn("يدير منصّة ACS استوديو البناء", text)
        self.assertIn(self.MAIL, text)
        self.assertIn('href="mailto:%s"' % self.MAIL, section.group(1))
        self.assertIn("ACS is run by استوديو البناء", plain(ENGLISH))
        self.assertIn(self.MAIL, plain(ENGLISH))

    def test_security_txt_points_at_the_same_address_and_has_not_expired(self):
        fields = dict(line.split(": ", 1) for line in self.SECURITY.splitlines()
                      if line and not line.startswith("#"))
        self.assertEqual(fields["Contact"], "mailto:" + self.MAIL)
        self.assertEqual(fields["Canonical"], "https://acscube.com/.well-known/security.txt")
        self.assertTrue(fields["Policy"].endswith("/privacy.html#contact"))
        from datetime import datetime, timezone
        expires = datetime.strptime(fields["Expires"], "%Y-%m-%dT%H:%M:%S.000Z").replace(tzinfo=timezone.utc)
        self.assertGreater(expires, datetime.now(timezone.utc),
                           "security.txt has expired: set Expires up to a year ahead (RFC 9116)")

    def test_the_contact_links_reach_section_7(self):
        link = '<a href="/privacy.html#contact" target="_blank" rel="noopener">تواصل معنا</a>'
        entry = (ROOT / "public/index.html").read_text(encoding="utf-8")
        self.assertIn('<a id="acsContactOpen" href="/privacy.html#contact">تواصل معنا</a>', entry)
        self.assertIn('href="mailto:%s"' % self.MAIL, entry)
        for page in ("terms.html", "privacy.html", "install/index.html"):
            html = (ROOT / "public" / page).read_text(encoding="utf-8")
            nav = html.split('<nav class="return-nav"', 1)[1].split('</nav>', 1)[0]
            self.assertIn('href="/?signin=1"', nav)
            # «/» opens the studio for whoever closed the first page before (outside check 2026-12-29).
            self.assertIn('<a href="/?intro=1">الرئيسية</a>', nav)
            self.assertNotRegex(html, r'<a href="/">[^<]*الرئيسية')
            self.assertNotIn('target="_blank"', nav)
        self.assertIn(link, WORKSPACE_UI)
        self.assertIn('<a href="/privacy.html#contact">تواصل معنا</a>',
                      (ROOT / "public/404.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
