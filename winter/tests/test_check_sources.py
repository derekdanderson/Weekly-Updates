import sys
import unittest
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

    def test_source_key_and_date(self):
        self.assertEqual(cs.source_key("https://docs.google.com/document/d/ABC_1-x/edit?usp=sharing"), "ABC_1-x")
        self.assertEqual(cs.link_date("11/22/2026 - Weekly Update"), "2026-11-22")
        self.assertIsNone(cs.link_date("Weekly Update"))


if __name__ == "__main__":
    unittest.main()
