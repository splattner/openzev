"""MkDocs hooks for the user guide site.

The chapters in docs/user-guide/ and its translations link to a few files
outside docs/user-guide/ — the root README, the Helm chart README, specs. Those
resolve on GitHub but not on the published site, so rewrite them to their GitHub
URL at build time instead of changing the Markdown.

Each translated build drops its language prefix from the page URLs so that
/docs/<language>/<chapter>/ mirrors /docs/<chapter>/.
"""

import posixpath
import re
from pathlib import Path
from xml.sax.saxutils import escape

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


def on_files(files, config):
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
