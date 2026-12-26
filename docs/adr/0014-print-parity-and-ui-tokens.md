# ADR 0014: Print parity via shared tokens and real-PDF previews

- Status: Accepted (amended by [ADR 0032](0032-one-visual-language-for-screen-and-documents.md) for one typeface and shared document anatomy)
- Date: 2026-08-23
- Related specs: `2026-08-ui-redesign-pdf-style` (baseline), `2026-08-contract-pdf-redesign` (PDF design system), `2026-04-frontend-management-page-design` (CRUD shell)
- Related ADRs: 0001, 0003 (superseded by 0027), 0007 (superseded by 0026), 0015, 0032

## Context

The app and PDFs used different palettes and chart colours. The template
editor showed sample HTML in a browser, which could not reproduce WeasyPrint
pagination, running elements or the 106 mm Swiss QR payment section.
Invoice detail had no preview of the stored PDF.

## Decision

1. **Share the palette and chart colours.** Keep screen controls and type
   sizes independent of print geometry so interactive pages can adapt to
   narrow screens. We chose Inter for the app and Helvetica Neue for print.

2. **Generate tokens from one source.**

   - **Model** — [`design/tokens.json`](../../design/tokens.json) defines
     `primitives` for the palette, `charts` for chart colours and `type` for
     font stacks. Screen components use semantic aliases such as
     `--app-bg: var(--canvas)`. Themes can override the aliases.
   - **Outputs** — [The generator](../../scripts/generate-tokens.mjs) writes
     two stylesheets, a Mantine theme and chart constants for TypeScript
     and Python. The [UI baseline](../specs/2026-08-ui-redesign-pdf-style.md#4-data-model-and-file-model)
     lists the five committed files and their consumers.
   - **Enforcement** — CI runs the generator with `--check`, the
     [token tests](../../design/tokens.test.mjs), Stylelint and the
     [colour sweep](../../scripts/check-frontend-hex.mjs). Reserve `@alpha`
     exceptions for neutral scrims and shadows.

3. **Preview actual PDFs.** The admin editor renders drafts with sample
   data through the production WeasyPrint PDF/A-3b pipeline. Source mode
   shows escaped text. Invoice detail fetches the stored PDF with
   authentication and can generate a missing file. See the
   [API contracts](../specs/2026-08-ui-redesign-pdf-style.md#6-api-contracts).

4. **Keep React and the [shared components](../specs/2026-04-frontend-management-page-design.md#4-frontend-design-primitives).**
   Use Mantine for dates, comboboxes and overlays. Defer replacing the two
   MUI grids and removing MUI and Emotion to a separate decision.

5. **Use one brand for every ZEV.** Defer dark mode. Semantic aliases
   leave room for alternate palettes.

## Consequences

- One palette change reaches screen and print. Regeneration adds a step,
  and CI catches drift between outputs.
- WeasyPrint takes longer than displaying HTML. The editor debounces
  refreshes, retains the last successful preview and reports errors.
  Sample data, timestamps and IDs can differ from issued documents.
- [`default_digest`](../../backend/invoices/views_templates.py) hashes only
  the top-level template. Changes confined to `shared_pdf_base.html` or
  `_tokens.css` leave existing overrides unflagged.
- Gold (`#bfa05a`) has only 2.5:1 contrast on white. Use it for accents,
  behind dark text or on a dark background (UI baseline §5.2).

## Alternatives considered

- **Rewrite in Svelte or move every component to Mantine.** Both require
  broad UI changes and still need shared tokens.
- **Replace WeasyPrint with Typst.** This would require replacing HTML
  overrides and revalidating the QR payment layout. Reconsider if we move
  to code-owned templates.
- **Maintain an HTML invoice view.** A second layout could drift from the PDF.
- **Per-ZEV branding.** Each palette would need contrast testing and theme
  support. Revisit only if a funded theming system replaces free-form overrides.

## Subsequent decisions

- [ADR 0015](0015-retire-mui-tanstack-table.md) replaced the grids with
  TanStack Table. The redesign shipped in one PR without the planned mockup
  gate (see [rollout changes](../specs/2026-08-ui-redesign-pdf-style.md#14-deviations-from-the-phased-plan)).
- [ADR 0032](0032-one-visual-language-for-screen-and-documents.md) extended
  Inter and the shared document layout to screen and print.
- The redesign left time and access rules unchanged. ADRs 0026 and 0027
  later superseded ADRs 0007 and 0003.

## Tooling

Keep the generator dependency-free. Revisit DTCG if design tools need
to consume the tokens.
