"""Shared navigation for the static overview and MkDocs handbook pages."""

import json
from html import escape
from pathlib import Path

REPO = "https://github.com/splattner/openzev"
DEFAULT = "de"
LANGS = {"de": "Deutsch", "fr": "Français", "it": "Italiano", "en": "English"}
GUIDES = {"en": "docs/", "de": "docs/de/", "fr": "docs/fr/", "it": "docs/it/"}
INSTALL = "01-getting-started/"
HEADER_KEYS = {"navigation", "languages", "overview", "handbook", "installation", "source"}


def directory(code: str) -> str:
    return "" if code == DEFAULT else f"{code}/"


def guide_edition(code: str) -> str:
    return code if code in GUIDES else "en"


def translations(code: str) -> dict:
    path = Path(__file__).parent / "lang" / f"{code}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def site_header(code: str, text: dict, *, root: str, chapter: str | None = None) -> str:
    """A None chapter is the overview. An empty chapter is the handbook index."""
    edition = guide_edition(code)
    guide = root + GUIDES[edition]
    home = root + directory(code)
    languages = []
    for lang, name in LANGS.items():
        if chapter is not None and lang not in GUIDES:
            continue
        if code == lang:
            languages.append(f'<span lang="{lang}" aria-current="page">{lang.upper()}</span>')
        else:
            path = directory(lang) if chapter is None else GUIDES[lang] + chapter
            languages.append(
                f'<a lang="{lang}" hreflang="{lang}" href="{escape(root + path)}" '
                f'aria-label="{name} ({lang.upper()})">{lang.upper()}</a>'
            )

    menu = []
    for key, href, current in (
        ("overview", home, chapter is None),
        ("handbook", guide, chapter == ""),
        ("installation", guide + INSTALL, chapter == INSTALL),
    ):
        label = escape(text[key])
        if current:
            menu.append(f'<span aria-current="page">{label}</span>')
        else:
            lang_attr = f' hreflang="{edition}"' if code != edition else ""
            menu.append(f'<a href="{href}"{lang_attr}>{label}</a>')

    icon = (guide if chapter is not None else root) + "assets/favicon.svg"
    brand = f'<img src="{icon}" width="40" height="40" alt="">openZEV'
    if chapter is not None:
        brand = f'<a class="brand" href="{home}">{brand}</a>'
    else:
        brand = f'<span class="brand">{brand}</span>'
    return f"""<header class="bar">
  {brand}
  <nav class="languages" aria-label="{escape(text['languages'])}">
    {" ".join(languages)}
  </nav>
  <nav class="menu" aria-label="{escape(text['navigation'])}">
    {" ".join(menu)}
    <a href="{REPO}" aria-label="{escape(text['source'])}">GitHub<span aria-hidden="true"> ↗</span></a>
  </nav>
</header>"""
