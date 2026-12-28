#!/usr/bin/env python3
"""Render the landing pages and crawler files into docs/site/.

    python scripts/site/build.py          # write generated files
    python scripts/site/build.py --check  # fail if the committed copies are stale

German lives at the root, the other languages in their own directories.
Translations are plain text. HTML comes only from the template and this module.
"""

import json
import re
import struct
import sys
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent.parent / "docs" / "site"
BASE = "https://www.openzev.ch/"
REPO = "https://github.com/splattner/openzev"
DEFAULT = "de"
LANGS = {"de": "Deutsch", "fr": "Français", "it": "Italiano", "en": "English"}
# Handbook editions. Other page languages link to the English one.
GUIDES = {"en": "docs/", "de": "docs/de/", "it": "docs/it/"}
# Heading IDs per edition, available in the template as {{guide_<name>}}.
GUIDE_ANCHORS = {
    "people": {
        "en": "adding-a-participant",
        "de": "teilnehmer-hinzufügen",
        "it": "aggiunta-di-un-partecipante",
    },
    "assignment": {
        "en": "assignment-validity-periods",
        "de": "gültigkeitszeiträume-von-zuweisungen",
        "it": "periodi-di-validità-delle-assegnazioni",
    },
    "account": {
        "en": "payment-recipient",
        "de": "zahlungsempfänger",
        "it": "beneficiario",
    },
    "format": {
        "en": "file-format",
        "de": "dateiformat",
        "it": "formato-del-file",
    },
    "sdat": {
        "en": "sdat-ch-format",
        "de": "sdat-ch-format",
        "it": "formato-sdat-ch",
    },
    "sdat_inbox": {
        "en": "sdat-inbox",
        "de": "sdat-eingang",
        "it": "ricezione-sdat",
    },
    "quality": {
        "en": "data-quality-view",
        "de": "ansicht-datenqualität",
        "it": "vista-qualità-dei-dati",
    },
    "versions": {
        "en": "tariff-versions",
        "de": "tarifversionen",
        "it": "versioni-di-una-tariffa",
    },
    "vse_import": {
        "en": "importing-tariffs-from-your-grid-operator",
        "de": "tarife-vom-netzbetreiber-importieren",
        "it": "importazione-delle-tariffe-del-gestore-di-rete",
    },
    "dynamic_tariffs": {
        "en": "dynamic-tariffs",
        "de": "dynamische-tarife",
        "it": "tariffe-dinamiche",
    },
    "review": {
        "en": "reviewing-invoices",
        "de": "rechnungen-prüfen",
        "it": "verifica-delle-fatture",
    },
    "pdf": {
        "en": "generating-and-managing-pdfs",
        "de": "pdfs-generieren-und-verwalten",
        "it": "generazione-e-gestione-dei-pdf",
    },
    "email": {
        "en": "sending-invoices-by-email",
        "de": "rechnungen-per-e-mail-versenden",
        "it": "invio-delle-fatture-per-e-mail",
    },
    "payment": {
        "en": "recording-payments",
        "de": "zahlungen-erfassen",
        "it": "registrazione-dei-pagamenti",
    },
    "bank_import": {
        "en": "importing-payments-from-the-bank",
        "de": "zahlungen-von-der-bank-importieren",
    },
    "invite": {
        "en": "participant-account-access",
        "de": "kontozugang-für-teilnehmer",
        "it": "accesso-del-partecipante-allaccount",
    },
    "documents": {
        "en": "participant-view-my-documents",
        "de": "ansicht-für-teilnehmer-meine-dokumente",
        "it": "vista-del-partecipante-in-i-miei-documenti",
    },
    "statements": {
        "en": "delivered-documents",
        "de": "zugestellte-dokumente",
        "it": "documenti-consegnati",
    },
    "demo": {
        "en": "demo-and-local-development",
        "de": "demo-und-lokale-entwicklung",
        "it": "demo-e-sviluppo-locale",
    },
    "compose": {
        "en": "production-with-docker-compose",
        "de": "produktivbetrieb-mit-docker-compose",
        "it": "produzione-con-docker-compose",
    },
    "helm": {
        "en": "production-on-kubernetes-helm",
        "de": "produktivbetrieb-auf-kubernetes-helm",
        "it": "produzione-su-kubernetes-helm",
    },
    "admin": {
        "en": "creating-the-first-admin-account",
        "de": "erstes-admin-konto-anlegen",
        "it": "creazione-del-primo-account-amministratore",
    },
}
PREVIEW_SIZE = (1200, 630)
PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


def directory(code: str) -> str:
    return "" if code == DEFAULT else f"{code}/"


def guide_edition(code: str) -> str:
    return code if code in GUIDES else "en"


def switcher(code: str, root: str) -> str:
    items = []
    for lang, name in LANGS.items():
        if code == lang:
            items.append(f'<span lang="{lang}" aria-current="page">{lang.upper()}</span>')
        else:
            href = root + directory(lang)
            items.append(
                f'<a lang="{lang}" hreflang="{lang}" href="{href}" '
                f'aria-label="{name} ({lang.upper()})">{lang.upper()}</a>'
            )
    return "\n      ".join(items)


def png_size(path: str) -> tuple[int, int]:
    # Use the real dimensions of each translated capture, including phone layouts.
    with (OUT / path).open("rb") as image:
        header = image.read(24)
    if not header.startswith(b"\x89PNG\r\n\x1a\n"):
        raise SystemExit(f"Expected a PNG: {path}")
    return struct.unpack(">II", header[16:24])


def structured_data(code: str, text: dict, image: str) -> str:
    page = {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "url": BASE + directory(code),
        "name": text["title"],
        "inLanguage": f"{code}-CH",
        "description": text["description"],
        "image": image,
        "isPartOf": {
            "@type": "WebSite",
            "@id": BASE + "#website",
            "name": "openZEV",
            "url": BASE,
        },
        "about": {
            "@type": "SoftwareSourceCode",
            "@id": BASE + "#openzev",
            "name": "openZEV",
            "description": text["intro"],
            "codeRepository": REPO,
            "license": REPO + "/blob/main/LICENCE.md",
        },
        "relatedLink": BASE + GUIDES[guide_edition(code)],
    }
    return json.dumps(page, ensure_ascii=False, indent=2).replace("<", "\\u003c")


def render(code: str, template: str, text: dict) -> str:
    root = "" if code == DEFAULT else "../"
    hreflang = [
        f'<link rel="alternate" hreflang="{lang}" href="{BASE}{directory(lang)}">'
        for lang in LANGS
    ]
    hreflang.append(f'<link rel="alternate" hreflang="x-default" href="{BASE}">')
    alternates = [
        f'<meta property="og:locale:alternate" content="{lang}_CH">'
        for lang in LANGS if lang != code
    ]
    values = {key: escape(value) for key, value in text.items()}
    for name in ("flow", "balance", "bills", "sent", "invoice"):
        path = f"assets/screens/{code}-{name}.png"
        width, height = png_size(path)
        values[f"{name}_src"] = root + path
        values[f"{name}_size"] = f'width="{width}" height="{height}"'
    edition = guide_edition(code)
    # The Italian handbook covers manual payments only. Link to the bank
    # import instructions in English until that section is translated.
    bank_lang = edition if edition in GUIDE_ANCHORS["bank_import"] else "en"
    for name, ids in GUIDE_ANCHORS.items():
        values[f"guide_{name}"] = ids[bank_lang if name == "bank_import" else edition]
    values.update(
        guide=root + GUIDES[edition],
        guide_lang=edition,
        bank_lang=bank_lang,
        bank_guide=root + GUIDES[bank_lang],
        lang=code,
        root=root,
        repo=REPO,
        image=BASE + f"assets/preview-{code}.png",
        image_width=str(PREVIEW_SIZE[0]),
        image_height=str(PREVIEW_SIZE[1]),
        canonical=BASE + directory(code),
        hreflang_links="\n".join(hreflang),
        og_alternates="\n".join(alternates),
        lang_switcher=switcher(code, root),
        structured_data=structured_data(code, text, BASE + f"assets/screens/{code}-bills.png"),
    )
    missing = set(PLACEHOLDER.findall(template)) - values.keys()
    if missing:
        raise SystemExit(f"{code}: template keys without a value: {sorted(missing)}")
    return PLACEHOLDER.sub(lambda m: values[m.group(1)], template)


def crawler_files() -> dict[Path, str]:
    # The publish workflow stages the independent MkDocs build under /docs/.
    # Let MkDocs own its chapter URLs rather than duplicating its navigation here.
    urls = "\n".join(f"  <url><loc>{BASE}{directory(c)}</loc></url>" for c in LANGS)
    sitemaps = "".join(f"Sitemap: {BASE}{path}sitemap.xml\n" for path in ("", *GUIDES.values()))
    return {
        OUT / "sitemap.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{urls}\n</urlset>\n"
        ),
        OUT / "robots.txt": (
            f"User-agent: *\nAllow: /\n\n{sitemaps}"
        ),
    }


def main() -> int:
    check = "--check" in sys.argv[1:]
    template = (HERE / "template.html").read_text(encoding="utf-8")
    used = set(PLACEHOLDER.findall(template))
    texts = {
        code: json.loads((HERE / "lang" / f"{code}.json").read_text(encoding="utf-8"))
        for code in LANGS
    }
    reference = set(texts[DEFAULT])
    unused = reference - used
    if unused:
        raise SystemExit(f"keys never used by the template: {sorted(unused)}")

    outputs = crawler_files()
    for code, text in texts.items():
        if set(text) != reference:
            diff = sorted(set(text) ^ reference)
            raise SystemExit(f"{code}.json and {DEFAULT}.json differ in keys: {diff}")
        if check and png_size(f"assets/preview-{code}.png") != PREVIEW_SIZE:
            raise SystemExit(f"Unexpected {code} preview size, run python scripts/site/social.py")
        outputs[OUT / directory(code) / "index.html"] = render(code, template, text)

    stale = []
    for path, content in outputs.items():
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                stale.append(path.relative_to(OUT.parent.parent))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            print(f"wrote {path.relative_to(OUT.parent.parent)}")
    if stale:
        print("Stale files, run `python scripts/site/build.py`:", *stale, sep="\n  ", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
