"""Recapture social previews after a headline or brand change (see CONTRIBUTING.md).

This optional step needs Playwright. Rendering the site and checking the
committed files in CI use only the Python standard library.
"""

from playwright.sync_api import sync_playwright

from build import LANGS, OUT, PREVIEW_SIZE, directory

# Use the actual wordmark, local fonts and translated heading. The preview
# needs to be readable even when a service shows it only a few hundred px wide.
COVER = """
:root { background: #0d3022; }
body { padding: 72px 88px; }
.brand {
  color: #faf9f3;
  font-size: 50px;
  gap: 20px;
  padding-bottom: 34px;
  border-bottom: 2px solid #a0b5a3;
}
.brand img { width: 80px; height: 80px; }
h1 { margin-top: 92px; font-size: 114px; line-height: 1.07; color: #faf9f3; }
h1 span { color: #ffdc63; }
"""


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        width, height = PREVIEW_SIZE
        page = browser.new_page(viewport={"width": width, "height": height})
        for lang in LANGS:
            page.goto((OUT / directory(lang) / "index.html").as_uri())
            page.evaluate("""() => document.body.replaceChildren(
                document.querySelector('.brand'), document.querySelector('h1')
            )""")
            page.add_style_tag(content=COVER)
            page.evaluate("document.fonts.ready")
            page.screenshot(path=OUT / "assets" / f"preview-{lang}.png")
        browser.close()


if __name__ == "__main__":
    main()
