# User-guide screenshots

Regenerate only outdated [guide screenshots](../../docs/user-guide/screenshots/).
[CONTRIBUTING](../../CONTRIBUTING.md#user-guide-screenshots)
explains when to select captures with `--grep` and when to run the full set.
Use an isolated demo stack. The images are published unblurred, and the run
changes the admin's preferred community and can generate a missing invoice PDF.

## Capture the set

1. [Start the dev stack](../../CONTRIBUTING.md#with-containers-recommended).
   Run `seed_demo` with default dates on a fresh stack or when periods are
   stale. Keep the Celery worker running for the credit note PDF (`08g`).
2. On the host, select the [pinned Node version](../../.node-version) with
   your Node version manager. From the repository root, check the version
   and install dependencies and Chromium on first use.

   ```sh
   node --version
   cd frontend
   npm ci
   npx playwright install --no-shell chromium
   ```

3. From `frontend/`, capture the container dev stack. For other stacks,
   use the settings below instead.

   ```sh
   SCREENSHOT_BASE_URL=http://localhost:5173 \
   SCREENSHOT_API_URL=http://localhost:8001/api/v1 \
   npm run screenshots
   ```

4. Review the PNGs for missing data, clipping and blank PDFs.

Use the same hostname in both URLs so the browser shares session cookies.
Mixing `localhost` and `127.0.0.1` breaks sign-in.

| Stack | Settings |
|---|---|
| Seeded nginx stack | Unset `SCREENSHOT_BASE_URL` and `SCREENSHOT_API_URL`, then run `npm run screenshots`. Both default to port 8080. |
| Vite and Django on the host | Start Vite with `VITE_DEV_PROXY_TARGET=http://127.0.0.1:8000 npm run dev`. Keep port 5173 for Vite in step 3 and set `SCREENSHOT_API_URL=http://localhost:8000/api/v1`. |

## How capture works

[Playwright](../screenshots.config.ts) runs these projects in order.

- [`setup`](auth.setup.ts) signs in once as the demo admin. Override credentials
  with `SCREENSHOT_USER` and `SCREENSHOT_PASSWORD`. On an isolated seeded stack,
  finish first sign-in and MFA enrolment in the browser first. Supply a fresh
  authenticator or one-time recovery code through `SCREENSHOT_MFA_CODE` for
  setup. Both URLs must be loopback addresses. Never commit or log the code.
  Setup checks the unrestricted administrator profile before saving a session. Keep the saved cookies in
  `.auth/admin.json` private. On HTTP 429, wait for the throttle to expire.
- [`capture-data`](capture.setup.ts) ensures Anna's newest Sonnenhof invoice
  has a PDF. Prepare shared fixtures here before parallel captures start.
- [`capture`](capture.spec.ts) pins ZEV STWEG Sonnenhof, impersonates
  `anna@openzev.local` for participant views and starts signed out for the
  login screen. It saves 256-colour PNGs with `de-CH` and reduced motion.

For a single release-note image, [`npm run shot`](shot.spec.ts) takes
`SHOT_NAME` and `SHOT_URL`, skips `capture-data` and defaults to English.

## Energy data captures

`24-energy-data-*` are not in the set, because the demo seed has no net-metered
participant. To retake them:

1. Mark the meter of the demo participant Robin Muster as bidirectional with
   generation behind it. Sign in as Robin, because impersonation disables
   **Connect**.
2. Capture `/me/metering-points` before connecting a source.
3. Add a Solar Manager source and matching meter readings. Capture the source
   pane and the card on `/my-energy?range=week`.

## Troubleshooting

- **Blank PDFs** — Leave `SCREENSHOT_CHANNEL` unset. The project selects
  full Chromium because the headless shell can leave viewers blank.
  For `08b`, `14` and `23b`, the [helpers](helpers.ts)
  check viewer state and close the thumbnail sidebar. Inspect the pixels in
  each PNG and check the authenticated PDF response if needed.
- **Unexpected height** — [`screenshotFull`](helpers.ts) grows the 1440×900
  viewport to fit the sticky sidebar and PDF viewer. If it reports a slope
  above 0.9, look for elements whose height grows with the viewport. Lift
  their height limits during measurement as the helper does for tables
  and detail panes.
- **Unexpected cropping or hover styles** — Check the [capture](capture.spec.ts)
  before changing the layout. Use `resetHover` to clear hover and
  `screenshotViewport` for dialogs. Captures `08f` and `08g` deliberately stop
  above the PDF. Capture `08j` shows only the period charges.
