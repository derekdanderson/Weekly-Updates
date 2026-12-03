"""Find new or revised winter weekly updates and Insteps on irondalebands.org."""

import re
from collections import namedtuple
from datetime import date
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

SITE = "https://www.irondalebands.org/"
GROUPS = {"guard": "winter guard", "drumline": "winter drumline"}

Link = namedtuple("Link", "group url text")


def _is_document(href):
    parts = urlparse(href)
    return parts.path.lower().endswith(".pdf") or parts.netloc in ("docs.google.com", "drive.google.com")


def _content_section(html):
    start = html.find('id="wsite-content"')
    if start < 0:
        return html
    start = html.rfind("<", 0, start)
    end = html.find("footer-wrap", start)
    return html[start:html.rfind("<", 0, end)] if end >= 0 else html[start:]


class _ColumnParser(HTMLParser):
    """Collects headings and document links by column of the page's two-column tables."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []      # stack of open rows; each row is a list of columns
        self.columns = []   # stack of open column cells
        self.heading = None
        self.link = None
        self.group_columns = {}  # column index -> group
        self.width = 0           # column count of the heading row
        self.links = []
        self.problems = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if tag == "tr" and "wsite-multicol-tr" in classes:
            self.rows.append([])
        elif tag == "td" and "wsite-multicol-col" in classes and self.rows:
            column = {"headings": [], "links": []}
            self.rows[-1].append(column)
            self.columns.append(column)
        elif tag == "h2":
            self.heading = []
        elif tag == "br" and self.heading is not None:
            self.heading.append(" ")
        elif tag == "a" and _is_document(attrs.get("href") or ""):
            self.link = (urljoin(SITE, attrs["href"]), [])

    def handle_data(self, data):
        if self.heading is not None:
            self.heading.append(data)
        if self.link is not None:
            self.link[1].append(data)

    def handle_endtag(self, tag):
        if tag == "h2" and self.heading is not None:
            if self.columns:
                self.columns[-1]["headings"].append(_clean(self.heading))
            self.heading = None
        elif tag == "a" and self.link is not None:
            self._finish_link()
        elif tag == "td" and self.columns:
            self.columns.pop()
        elif tag == "tr" and self.rows:
            self._finish_row(self.rows.pop())

    def close(self):
        super().close()
        if self.link is not None:
            self._finish_link()

    def _finish_link(self):
        found = (self.link[0], _clean(self.link[1]))
        self.link = None
        if self.columns:
            self.columns[-1]["links"].append(found)
        else:
            self._unassigned(found)

    def _finish_row(self, row):
        for index, column in enumerate(row):
            for heading in column["headings"]:
                for group, name in GROUPS.items():
                    if name in heading.lower():
                        self.group_columns[index] = group
                        self.width = len(row)
        for index, column in enumerate(row):
            for url, text in column["links"]:
                if len(row) == self.width and index in self.group_columns:
                    self.links.append(Link(self.group_columns[index], url, text))
                else:
                    self._unassigned((url, text))

    def _unassigned(self, found):
        self.problems.append(f"Cannot tell which group this link belongs to: {found[1]!r} {found[0]}")


def _clean(pieces):
    return " ".join("".join(pieces).replace("​", "").split())


def parse_page(html):
    """Return (links, problems) for a listing page."""
    parser = _ColumnParser()
    parser.feed(_content_section(html))
    parser.close()
    for group, name in GROUPS.items():
        if group not in parser.group_columns.values():
            parser.problems.append(f"No {name.title()!r} heading found on the page")
    return parser.links, parser.problems


def source_key(url):
    match = re.search(r"docs\.google\.com/document/d/([\w-]+)", url)
    return match.group(1) if match else url


def link_date(text):
    match = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", text)
    if not match:
        return None
    month, day, year = map(int, match.groups())
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None
