"""MkDocs hooks for the user guide site (see mkdocs.yml and mkdocs.de.yml).

The chapters in docs/user-guide/ (and docs/user-guide/de/) link to a few files
outside docs/user-guide/ — the root README, the Helm chart README, specs. Those
resolve on GitHub but not on the published site, so rewrite them to their GitHub
URL at build time instead of changing the Markdown.

The German build (mkdocs.de.yml) drops the ``de/`` prefix from its page URLs, so
/docs/de/<chapter>/ mirrors /docs/<chapter>/.
"""

import posixpath
import re

GITHUB_BLOB = "https://github.com/splattner/openzev/blob/main/"
DOCS_DIR = "docs/user-guide"
DE_PREFIX = "de/"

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
    if config.theme["language"] != "de":
        return files
    for file in files:
        if file.is_documentation_page() and file.src_uri.startswith(DE_PREFIX):
            file.dest_uri = file.dest_uri.removeprefix(DE_PREFIX)
            file.__dict__.pop("url", None)  # cached; recomputed from dest_uri
    return files


def on_page_context(context, page, config, nav):
    # Link the language selector to this chapter in the other edition. The theme does
    # that itself only when no edition's URL contains the other's (/docs/, /docs/de/).
    for alternate in config.extra["alternate"]:
        alternate["link"] = alternate.setdefault("home", alternate["link"]) + page.url
    return context
