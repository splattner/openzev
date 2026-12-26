"""Check the language menu, sitemaps and screenshots in the built MkDocs editions."""

from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin
from xml.etree import ElementTree


class GuidePage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.languages = {}
        self.screenshots = []
        self.current_language = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and "hreflang" in attrs:
            self.languages[attrs["hreflang"]] = attrs.get("href")
        if tag == "span" and attrs.get("aria-current") == "page" and "lang" in attrs:
            self.current_language = attrs["lang"]
        if tag == "img" and "screenshots/" in attrs.get("src", ""):
            self.screenshots.append(attrs["src"])


def main():
    build = Path("build")
    roots = {"en": "/docs/", "de": "/docs/de/", "fr": "/docs/fr/", "it": "/docs/it/"}
    english = build / "site-docs"
    chapters = {path.relative_to(english) for path in english.rglob("index.html")}
    for lang, root in roots.items():
        site = english if lang == "en" else build / f"site-docs-{lang}"
        pages = {path.relative_to(site) for path in site.rglob("index.html")}
        if Path("index.html") not in pages or pages != chapters:
            raise SystemExit(f"{site}: missing home page or mismatched chapters: {pages ^ chapters}")
        for path in sorted(pages):
            page = GuidePage()
            page.feed((site / path).read_text(encoding="utf-8"))
            chapter = path.as_posix().removesuffix("index.html")
            expected = {code: prefix + chapter for code, prefix in roots.items()}
            if page.current_language != lang:
                raise SystemExit(f"{site / path}: missing current language {lang}")
            if page.languages != {code: url for code, url in expected.items() if code != lang}:
                raise SystemExit(f"{site / path}: expected {expected}, got {page.languages}")
            sitemap = (site / path).with_name("sitemap.xml")
            urls = ElementTree.parse(sitemap).findall("{*}url/{*}loc")
            if not any(loc.text == "https://www.openzev.ch" + expected[lang] for loc in urls):
                raise SystemExit(f"{sitemap}: missing {expected[lang]}")
            for src in page.screenshots:
                url = urljoin(root + chapter, src)
                if not url.startswith(root + "screenshots/") or not (site / url.removeprefix(root)).is_file():
                    raise SystemExit(f"{site / path}: missing screenshot {url}")


if __name__ == "__main__":
    main()
