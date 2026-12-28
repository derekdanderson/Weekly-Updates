"""Find new or revised winter weekly updates and Insteps on irondalebands.org."""

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
from collections import namedtuple
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo

SITE = "https://www.irondalebands.org/"
GROUPS = {"guard": "2027 Winter Guard", "drumline": "2027 Winter Drumline"}

PAGES = {"updates": "weekly-updates.html", "insteps": "insteps.html"}
SEASON_END = date(2027, 4, 30)

Link = namedtuple("Link", "group url text")
Response = namedtuple("Response", "status headers body")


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
        self.found_groups = set()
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
            text = _clean(self.heading)
            if text and self.columns:
                self.columns[-1]["headings"].append(text)
            elif text:
                self.group_columns = {}  # a full-width heading starts an unrelated section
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
        self._read_headings(row)
        for index, column in enumerate(row):
            for url, text in column["links"]:
                if len(row) == self.width and index in self.group_columns:
                    self.links.append(Link(self.group_columns[index], url, text))
                else:
                    self._unassigned((url, text))

    def _read_headings(self, row):
        """A row with headings replaces the column mapping; anything unclear leaves it empty."""
        found, unclear = {}, False
        for index, column in enumerate(row):
            for heading in column["headings"]:
                named = [group for group, name in GROUPS.items() if name.lower() in heading.lower()]
                if len(named) != 1 or named[0] in found.values() or index in found:
                    unclear = True
                else:
                    found[index] = named[0]
        if any(column["headings"] for column in row):
            self.group_columns = {} if unclear else found
            self.width = len(row)
            self.found_groups.update(self.group_columns.values())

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
        if group not in parser.found_groups:
            parser.problems.append(f"No clear {name!r} column heading found on the page")
    return parser.links, parser.problems


def source_key(url):
    match = re.search(r"docs\.google\.com/document/d/([\w-]+)", url)
    return match.group(1) if match else url


def link_date(text):
    match = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})\b", text)
    if not match:
        return None
    month, day, year = map(int, match.groups())
    if year < 100:
        year += 2000
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def curl_fetch(url, head=False):
    """Fetch a URL with curl, following redirects. Status 0 means curl itself failed."""
    with tempfile.TemporaryDirectory() as temp:
        header_file, body_file = Path(temp, "headers"), Path(temp, "body")
        command = ["curl", "-sL", "--max-time", "60",
                   "-D", str(header_file), "-o", str(body_file), "-w", "%{http_code}"]
        if head:
            command.append("-I")
        result = subprocess.run(command + [url], capture_output=True, text=True)
        if result.returncode != 0:
            return Response(0, {}, b"")
        headers = {}
        for line in header_file.read_text(errors="replace").splitlines():
            if line.startswith("HTTP/"):
                headers = {}  # keep only the final response after redirects
            elif ":" in line:
                name, value = line.split(":", 1)
                headers[name.strip().lower()] = value.strip()
        body = b"" if head else body_file.read_bytes()
        return Response(int(result.stdout), headers, body)


def _checksum_path(root, group, kind):
    return Path(root, group, kind, ".checksums.json")


def _load(path):
    return json.loads(path.read_text()) if path.exists() else {}


def _save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def _download(link, entry, fetch):
    """Return (body, sha256, etag, suffix). body is None when a PDF's ETag is unchanged."""
    host = urlparse(link.url).netloc
    if host == "docs.google.com":
        key = source_key(link.url)
        if key == link.url:
            raise ValueError("Unsupported Google link (only Google Docs and PDFs can be read)")
        response = fetch(f"https://docs.google.com/document/d/{key}/export?format=md")
        content_type = response.headers.get("content-type", "")
        if response.status != 200 or not content_type.startswith(("text/markdown", "text/x-markdown")):
            raise ValueError(f"Google Doc could not be exported (HTTP {response.status}, {content_type or 'no type'}); "
                             "it may not be shared publicly")
        return response.body, hashlib.sha256(response.body).hexdigest(), None, ".md"
    if host == "drive.google.com":
        raise ValueError("Unsupported Google Drive link (only Google Docs and PDFs can be read)")
    if entry and entry.get("etag"):
        head = fetch(link.url, head=True)
        if head.status == 200 and head.headers.get("etag") == entry["etag"]:
            return None, entry["sha256"], entry["etag"], ".pdf"
    response = fetch(link.url)
    if response.status != 200 or not response.body.startswith(b"%PDF"):
        raise ValueError(f"PDF could not be downloaded (HTTP {response.status})")
    return response.body, hashlib.sha256(response.body).hexdigest(), response.headers.get("etag"), ".pdf"


def _check_link(link, kind, entries, listed, workdir, number, fetch, today):
    """Return an item for a new or revised link, or None when unchanged (refreshing last_checked)."""
    key = source_key(link.url)
    when = link_date(link.text)
    if kind == "updates" and not when:
        raise ValueError("Weekly update link text has no date")
    entry = entries.get(key)
    previous = entry
    if entry is None and kind == "updates":
        # A different file posted in place of one already sent for the same date.
        previous = next((e for k, e in entries.items() if e.get("date") == when and k not in listed), None)
    # A weekly update under a new date is downloaded in full even if the file's ETag is unchanged.
    same_issue = entry is not None and (kind != "updates" or entry.get("date") == when)
    body, sha256, etag, suffix = _download(link, entry if same_issue else None, fetch)
    if previous is None or (kind == "updates" and previous.get("date") != when):
        status, previous = "new", None
    elif entry is not None and entry["sha256"] == sha256:
        entry["last_checked"] = today.isoformat()
        entry["etag"] = etag
        return None
    else:
        status = "revised"
    source_file = Path(workdir, f"{link.group}-{kind}-{number}{suffix}")
    source_file.write_bytes(body)
    return {"group": link.group, "kind": kind, "status": status, "key": key, "url": link.url,
            "text": link.text, "date": when, "sha256": sha256, "etag": etag,
            "source_file": str(source_file), "previous_file": previous["file"] if previous else None}


def _latest_per_file(links):
    """Keep one link per group and file: the one with the latest date in its text."""
    kept = {}
    for link in links:
        key = (link.group, source_key(link.url))
        if key not in kept or (link_date(link.text) or "") > (link_date(kept[key].text) or ""):
            kept[key] = link
    return list(kept.values())


def check(root, workdir, today, fetch=curl_fetch):
    """Compare both listing pages with what has been sent. Only record() marks an item as sent."""
    report = {"season_over": today > SEASON_END, "items": [], "problems": []}
    if report["season_over"]:
        return report
    Path(workdir).mkdir(parents=True, exist_ok=True)

    def problem(group, kind, message):
        report["problems"].append({"group": group, "kind": kind, "message": message})

    for kind, page in PAGES.items():
        response = fetch(SITE + page)
        if response.status != 200:
            for group in GROUPS:
                problem(group, kind, f"{page} could not be loaded (HTTP {response.status})")
            continue
        links, page_problems = parse_page(response.body.decode("utf-8", errors="replace"))
        for message in page_problems:
            problem(None, kind, f"{page}: {message}")
        listed = {source_key(link.url) for link in links}
        tracked = {group: _load(_checksum_path(root, group, kind)) for group in GROUPS}
        for number, link in enumerate(_latest_per_file(links)):
            entries = tracked[link.group]
            before = json.dumps(entries, sort_keys=True)
            try:
                item = _check_link(link, kind, entries, listed, workdir, number, fetch, today)
            except Exception as error:  # one bad link must not stop the other group
                problem(link.group, kind, f"{link.text!r} {link.url}: {error}")
                continue
            if item:
                report["items"].append(item)
            if json.dumps(entries, sort_keys=True) != before:
                _save(_checksum_path(root, link.group, kind), entries)
    return report


def record(root, item, file, today):
    """Mark an item as sent, so later runs only report it again if it changes."""
    path = _checksum_path(root, item["group"], item["kind"])
    entries = _load(path)
    entries[item["key"]] = {"source_url": item["url"], "etag": item["etag"], "sha256": item["sha256"],
                            "date": item["date"], "file": file, "last_checked": today.isoformat()}
    _save(path, entries)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check_command = commands.add_parser("check", help="report new and revised items")
    check_command.add_argument("--workdir", required=True, type=Path)
    record_command = commands.add_parser("record", help="mark one reported item as sent")
    record_command.add_argument("--report", required=True, type=Path)
    record_command.add_argument("--index", required=True, type=int)
    record_command.add_argument("--file", required=True, help="repo-relative path of the archive file")
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parent
    today = datetime.now(ZoneInfo("America/Chicago")).date()
    if args.command == "check":
        report = check(root, args.workdir, today)
        args.workdir.mkdir(parents=True, exist_ok=True)
        output = json.dumps(report, indent=2)
        (args.workdir / "report.json").write_text(output + "\n")
        print(output)
    else:
        item = json.loads(args.report.read_text())["items"][args.index]
        record(root, item, args.file, today)
        print(f"Recorded {item['group']} {item['kind']} {item['key']}")


if __name__ == "__main__":
    main()
