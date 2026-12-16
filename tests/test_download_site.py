"""Check the public website without a network connection or a GitHub token."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

import pytest


DOCS = Path(__file__).resolve().parents[1] / "docs"
RELEASES = "https://github.com/Lionelapex/net-switcher/releases"
DOWNLOAD = RELEASES + "/latest/download/"


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.links = set()
        self.ids = set()
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if "id" in attributes:
            self.ids.add(attributes["id"])
        for key in ("src", "href"):
            if key in attributes:
                self.links.add(attributes[key])
        if "data-shot" in attributes:
            self.links.add(f"images/v2-{attributes['data-shot']}.png")


@pytest.mark.parametrize("filename", ["index.html", "guide.html"])
def test_release_links_available_without_javascript(filename):
    links = Page(DOCS / filename).links
    assert RELEASES in links
    for asset in ("NetSwitcher.exe", "NetSwitcher-Windows-x64.zip", "SHA256SUMS.txt"):
        assert DOWNLOAD + asset in links


def test_pages_links_work_under_project_subdirectory():
    for path in DOCS.glob("*.html"):
        page = Page(path)
        for link in page.links:
            url = urlsplit(link)
            if url.scheme:
                continue
            assert not url.path.startswith("/"), link
            target = path.parent / url.path if url.path else path
            if target.is_dir():
                target = target / "index.html"
            assert target.is_file(), link
            if url.fragment:
                assert url.fragment in Page(target).ids, link
