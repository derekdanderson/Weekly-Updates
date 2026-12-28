import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import check_sources as cs

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def fixture(name):
    return (FIXTURES / name).read_text()


class ParsePageTests(unittest.TestCase):
    def test_weekly_page_assigns_guard_link(self):
        links, problems = cs.parse_page(fixture("weekly-updates.html"))
        self.assertEqual([(l.group, l.text) for l in links], [("guard", "11/22/2026 - Weekly Update")])
        self.assertEqual(problems, [])

    def test_insteps_page_coming_soon_is_empty(self):
        self.assertEqual(cs.parse_page(fixture("insteps.html")), ([], []))

    def test_insteps_link_in_second_table_uses_column(self):
        head, _, tail = fixture("insteps.html").rpartition('href="javascript:;"')
        links, _ = cs.parse_page(head + 'href="/uploads/x.pdf"' + tail)
        self.assertEqual([(l.group, l.url) for l in links],
                         [("drumline", "https://www.irondalebands.org/uploads/x.pdf")])

    def test_link_outside_columns_is_a_problem(self):
        links, problems = cs.parse_page(fixture("insteps.html") + '<a href="/uploads/y.pdf">Y</a>')
        self.assertEqual(links, [])
        self.assertIn("y.pdf", problems[0])

    def test_link_in_differently_shaped_table_is_a_problem(self):
        extra = ('<table><tr class="wsite-multicol-tr"><td class="wsite-multicol-col">'
                 '<a href="/uploads/z.pdf">Z</a></td></tr></table>')
        links, problems = cs.parse_page(fixture("insteps.html") + extra)
        self.assertEqual(links, [])
        self.assertIn("z.pdf", problems[0])

    def test_missing_headings_is_a_problem(self):
        self.assertTrue(cs.parse_page("<div>redesigned</div>")[1])

    def test_unrelated_heading_ends_the_group_columns(self):
        cell = '<td class="wsite-multicol-col"><h2>{}</h2><a href="/uploads/{}.pdf">F</a></td>'
        extra = ('<table><tr class="wsite-multicol-tr">' + cell.format("Volunteer forms", "a")
                 + cell.format("Medical", "b") + "</tr></table>")
        links, problems = cs.parse_page(fixture("insteps.html") + extra)
        self.assertEqual(links, [])
        self.assertEqual(len(problems), 2)

    def test_full_width_unrelated_heading_ends_the_group_columns(self):
        extra = ('<h2>Volunteer forms</h2><table><tr class="wsite-multicol-tr">'
                 '<td class="wsite-multicol-col"><a href="/uploads/a.pdf">A</a></td>'
                 '<td class="wsite-multicol-col"></td></tr></table>')
        links, problems = cs.parse_page(fixture("insteps.html") + extra)
        self.assertEqual(links, [])
        self.assertIn("a.pdf", problems[0])

    def test_other_season_heading_is_not_a_group(self):
        links, problems = cs.parse_page(fixture("weekly-updates.html").replace("2027 Winter Guard", "2026 Winter Guard"))
        self.assertEqual(links, [])
        self.assertTrue(problems)

    def test_heading_naming_both_groups_is_not_guessed(self):
        html = fixture("weekly-updates.html").replace("2027 Winter Guard", "2027 Winter Guard and 2027 Winter Drumline")
        links, problems = cs.parse_page(html)
        self.assertEqual(links, [])
        self.assertTrue(problems)

    def test_source_key_and_date(self):
        self.assertEqual(cs.source_key("https://docs.google.com/document/d/ABC_1-x/edit?usp=sharing"), "ABC_1-x")
        self.assertEqual(cs.link_date("11/22/2026 - Weekly Update"), "2026-11-22")
        self.assertEqual(cs.link_date("12/27/26 - Weekly Update"), "2026-12-27")
        self.assertIsNone(cs.link_date("12/27/202 - Weekly Update"))
        self.assertIsNone(cs.link_date("Weekly Update"))


GUARD_DOC = "1uIb1KCPSRRJtUJI30BZHnWUIVDQ3RQKEHkRt-m0fPp4"
GUARD_URL = f"https://docs.google.com/document/d/{GUARD_DOC}/edit?usp=sharing"
DRUM_URL = "https://docs.google.com/document/d/DRUMDOC/edit"
TODAY = date(2026, 12, 3)


def markdown(body):
    return cs.Response(200, {"content-type": "text/x-markdown; charset=utf-8"}, body)


class CheckTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "winter"
        self.workdir = Path(temp.name) / "work"
        self.link_url = GUARD_URL
        self.link_text = "11/22/2026 - Weekly Update"
        self.doc_body = b"first week"
        self.doc_response = None
        self.drumline = False
        self.pdf_url = "https://www.irondalebands.org/uploads/instep.pdf"
        self.pdf_etag = None
        self.calls = []

    def fetch(self, url, head=False):
        self.calls.append(("HEAD" if head else "GET", url))
        if url.endswith("weekly-updates.html"):
            page = fixture("weekly-updates.html").replace(GUARD_URL, self.link_url)
            page = page.replace("11/22/2026 - Weekly Update", self.link_text)
            if self.drumline:
                page = page.replace('href="javascript:;" >\n<span class="wsite-button-inner">Coming Soon!',
                                    f'href="{DRUM_URL}" >\n<span class="wsite-button-inner">11/29/2026 - Weekly Update')
            return cs.Response(200, {}, page.encode())
        if url.endswith("insteps.html"):
            page = fixture("insteps.html")
            if self.pdf_etag:
                page = page.replace('href="javascript:;"', f'href="{self.pdf_url}"', 1)
            return cs.Response(200, {}, page.encode())
        if url == self.pdf_url:
            return cs.Response(200, {"etag": self.pdf_etag}, b"" if head else b"%PDF-1.7 instep")
        if "/DRUMDOC/export" in url:
            return markdown(b"drum week")
        if "/export?format=md" in url:
            return self.doc_response or markdown(self.doc_body)
        return cs.Response(404, {}, b"")

    def run_check(self, today=TODAY):
        return cs.check(self.root, self.workdir, today, fetch=self.fetch)

    def checksums(self, group, kind):
        path = self.root / group / kind / ".checksums.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def record_first(self):
        item = self.run_check()["items"][0]
        cs.record(self.root, item, "winter/guard/updates/2026-11-22.md", TODAY)

    def test_first_run_reports_guard_update_as_new_and_records_nothing(self):
        r = self.run_check()
        self.assertEqual([(i["group"], i["kind"], i["status"], i["date"]) for i in r["items"]],
                         [("guard", "updates", "new", "2026-11-22")])
        self.assertEqual(Path(r["items"][0]["source_file"]).read_bytes(), b"first week")
        self.assertEqual(self.checksums("guard", "updates"), {})

    def test_recorded_item_is_unchanged_next_run(self):
        self.record_first()
        self.assertEqual(self.run_check()["items"], [])

    def test_edited_doc_is_revised(self):
        self.record_first()
        self.doc_body = b"edited"
        item = self.run_check()["items"][0]
        self.assertEqual((item["status"], item["previous_file"]), ("revised", "winter/guard/updates/2026-11-22.md"))

    def test_same_doc_with_new_link_date_is_new(self):
        self.record_first()
        self.link_text, self.doc_body = "11/29/2026 - Weekly Update", b"next week"
        item = self.run_check()["items"][0]
        self.assertEqual((item["status"], item["date"], item["previous_file"]), ("new", "2026-11-29", None))

    def test_replacement_doc_for_same_date_is_revised(self):
        self.record_first()
        self.link_url, self.doc_body = "https://docs.google.com/document/d/FIXED/edit", b"corrected"
        item = self.run_check()["items"][0]
        self.assertEqual((item["status"], item["previous_file"]), ("revised", "winter/guard/updates/2026-11-22.md"))

    def test_sign_in_page_is_a_problem(self):
        self.doc_response = cs.Response(200, {"content-type": "text/html"}, b"<html>Sign in</html>")
        r = self.run_check()
        self.assertEqual(r["items"], [])
        self.assertEqual(r["problems"][0]["group"], "guard")

    def test_one_group_failure_keeps_the_other(self):
        self.drumline = True
        self.doc_response = cs.Response(500, {}, b"")
        r = self.run_check()
        self.assertEqual([i["group"] for i in r["items"]], ["drumline"])
        self.assertEqual([p["group"] for p in r["problems"]], ["guard"])

    def test_undated_weekly_link_is_a_problem(self):
        self.link_text = "Weekly Update"
        r = self.run_check()
        self.assertEqual((r["items"], r["problems"][0]["group"]), ([], "guard"))

    def test_unchanged_pdf_etag_skips_download(self):
        self.record_first()
        self.pdf_etag = '"abc"'
        item = self.run_check()["items"][0]
        self.assertEqual((item["kind"], item["status"]), ("insteps", "new"))
        cs.record(self.root, item, "winter/guard/insteps/2027-instep-1-x.md", TODAY)
        self.calls.clear()
        self.assertEqual(self.run_check()["items"], [])
        self.assertNotIn(("GET", self.pdf_url), self.calls)

    def test_failed_listing_page_is_a_problem_for_both_groups(self):
        r = cs.check(self.root, self.workdir, TODAY, fetch=lambda url, head=False: cs.Response(0, {}, b""))
        self.assertEqual({(p["group"], p["kind"]) for p in r["problems"]},
                         {(g, k) for g in ("guard", "drumline") for k in ("updates", "insteps")})

    def test_pdf_with_new_link_date_is_downloaded_again(self):
        self.link_url, self.pdf_etag = self.pdf_url, '"abc"'
        item = [i for i in self.run_check()["items"] if i["kind"] == "updates"][0]
        cs.record(self.root, item, "winter/guard/updates/2026-11-22.md", TODAY)
        self.link_text = "11/29/2026 - Weekly Update"
        item = [i for i in self.run_check()["items"] if i["kind"] == "updates"][0]
        self.assertEqual((item["status"], item["date"]), ("new", "2026-11-29"))
        self.assertEqual(Path(item["source_file"]).read_bytes(), b"%PDF-1.7 instep")

    def test_unexpected_error_on_one_link_keeps_the_other(self):
        self.drumline = True

        def fetch(url, head=False):
            if GUARD_DOC in url and "export" in url:
                raise RuntimeError("boom")
            return self.fetch(url, head)

        r = cs.check(self.root, self.workdir, TODAY, fetch=fetch)
        self.assertEqual([i["group"] for i in r["items"]], ["drumline"])
        self.assertEqual([p["group"] for p in r["problems"]], ["guard"])

    def test_one_doc_listed_under_two_dates_uses_the_latest(self):
        self.record_first()
        self.doc_body = b"next week"
        newer = (f'<a class="x" href="{GUARD_URL}"><span>11/29/2026 - Weekly Update</span></a>'
                 '<div class="wsite-spacer"')

        def fetch(url, head=False):
            response = self.fetch(url, head)
            if url.endswith("weekly-updates.html"):
                page = response.body.decode().replace('<div class="wsite-spacer"', newer, 1)
                return cs.Response(200, {}, page.encode())
            return response

        items = cs.check(self.root, self.workdir, TODAY, fetch=fetch)["items"]
        self.assertEqual([(i["status"], i["date"]) for i in items], [("new", "2026-11-29")])

    def test_after_season_does_nothing(self):
        r = self.run_check(today=date(2027, 5, 1))
        self.assertEqual((r["season_over"], r["items"], self.calls), (True, [], []))


if __name__ == "__main__":
    unittest.main()
