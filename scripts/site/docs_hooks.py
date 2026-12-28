"""MkDocs hooks for the user guide site.

The chapters in docs/user-guide/ and its translations link to a few files
outside docs/user-guide/ — the root README, the Helm chart README, specs. Those
resolve on GitHub but not on the published site, so rewrite them to their GitHub
URL at build time instead of changing the Markdown.

Each translated build drops its language prefix from the page URLs so that
/docs/<language>/<chapter>/ mirrors /docs/<chapter>/.

After rendering, check links from the landing pages against the actual handbook
URLs and heading IDs of each edition.
"""

import logging
import posixpath
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from xml.sax.saxutils import escape

from mkdocs.structure.files import File

from site_header import directory, site_header, translations

log = logging.getLogger("mkdocs.hooks.landing_pages")

GITHUB_BLOB = "https://github.com/splattner/openzev/blob/main/"
DOCS_DIR = "docs/user-guide"

# A Markdown link target that climbs up one or more directories: ](../...)
OUTSIDE_LINK = re.compile(r"\]\((\.\./[^)\s]+)\)")


def _to_github(match: re.Match, page_dir: str) -> str:
    target, _, fragment = match.group(1).partition("#")
    repo_path = posixpath.normpath(posixpath.join(page_dir, target))
    if repo_path == DOCS_DIR or repo_path.startswith(f"{DOCS_DIR}/"):
        # Stays inside docs/user-guide/ (e.g. ../screenshots/ from de/).
        return match.group(0)
    url = GITHUB_BLOB + repo_path + (f"#{fragment}" if fragment else "")
    return f"]({url})"


def on_page_markdown(markdown, page, config, files):
    page_dir = posixpath.join(DOCS_DIR, posixpath.dirname(page.file.src_uri))
    return OUTSIDE_LINK.sub(lambda m: _to_github(m, page_dir), markdown)


def on_config(config):
    code = config.theme["language"]
    config.extra["homepage"] = "/" + directory(code)
    config.extra["site_text"] = translations(code)


def on_files(files, config):
    # Keep standalone handbook previews self-contained with the same licensed
    # fonts and masthead as the overview. Do not copy the product screenshots.
    site = Path(config.docs_dir).parent / "site"
    assets = [site / "assets/brand.css", *sorted((site / "assets/fonts").iterdir())]
    for asset in assets:
        files.append(File(asset.relative_to(site).as_posix(), str(site), config.site_dir, config.use_directory_urls))

    language = config.theme["language"]
    if language == "en":
        return files
    prefix = f"{language}/"
    for file in files:
        if file.is_documentation_page() and file.src_uri.startswith(prefix):
            file.dest_uri = file.dest_uri.removeprefix(prefix)
            file.__dict__.pop("url", None)  # cached; recomputed from dest_uri
    return files


def on_page_context(context, page, config, nav):
    context["site_header"] = site_header(
        config.theme["language"], config.extra["site_text"], root="/", chapter=page.url
    )
    # Link the language selector to this chapter in each edition. The theme does
    # that itself only when no edition's URL contains the other's (/docs/, /docs/de/).
    for alternate in config.extra["alternate"]:
        alternate["link"] = alternate.setdefault("home", alternate["link"]) + page.url

    # Material looks for sitemap.xml relative to each alternate URL. A chapter
    # URL needs its own entry, while MkDocs writes the full sitemap at the root.
    if page.url.endswith("/") and page.canonical_url:
        sitemap = Path(page.file.abs_dest_path).with_name("sitemap.xml")
        sitemap.parent.mkdir(parents=True, exist_ok=True)
        sitemap.write_text(
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            f'<url><loc>{escape(page.canonical_url)}</loc></url></urlset>\n',
            encoding="utf-8",
        )
    return context


class _Page(HTMLParser):
    def __init__(self, path: Path):
        super().__init__()
        self.links = set()
        self.ids = set()
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "a" and attributes.get("href"):
            self.links.add(attributes["href"])
        if attributes.get("id"):
            self.ids.add(attributes["id"])


def on_post_build(config):
    # MkDocs checks links between chapters, but the landing pages are built separately.
    site = Path(config.docs_dir).parent / "site"
    # /docs/ also contains the translations, which their own builds check.
    editions = {
        urljoin(config.site_url, alternate.get("home", alternate["link"]))
        for alternate in config.extra["alternate"]
    }
    nested = tuple(url for url in editions if url != config.site_url and url.startswith(config.site_url))
    targets = set()
    for page in site.rglob("index.html"):
        base = urljoin(config.site_url, "/" + page.relative_to(site).as_posix())
        for href in _Page(page).links:
            url = urljoin(base, href)
            if url.startswith(config.site_url) and not url.startswith(nested):
                targets.add(url.removeprefix(config.site_url))

    chapters = {}
    for target in sorted(targets):
        link = urlsplit(target)
        chapter = Path(config.site_dir) / link.path / "index.html"
        if chapter not in chapters:
            chapters[chapter] = _Page(chapter).ids if chapter.is_file() else None
        ids = chapters[chapter]
        if ids is None or (link.fragment and link.fragment not in ids):
            log.warning("Broken handbook link on the landing pages: %s%s", config.site_url, target)
