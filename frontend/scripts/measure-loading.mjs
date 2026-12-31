// Benchmark a production build with demo data. See CONTRIBUTING.md.
import { setTimeout as delay } from 'node:timers/promises'
import { chromium } from '@playwright/test'

const { APP_URL, SITE_URL, CHROMIUM_PATH, RUNS = '3' } = process.env
const runs = Number(RUNS)
if (!Number.isSafeInteger(runs) || runs < 1) throw new Error('RUNS must be a positive integer')
if (!APP_URL && !SITE_URL) throw new Error('Set APP_URL or SITE_URL')
if (APP_URL && !['localhost', '127.0.0.1', '[::1]'].includes(new URL(APP_URL).hostname)) {
  throw new Error('Only sign in to an isolated loopback demo')
}

async function session(browser, user) {
  const context = await browser.newContext()
  try {
    const bootstrap = await context.request.get(new URL('/api/v1/auth/csrf/', APP_URL).href, { maxRedirects: 0 })
    if (!bootstrap.ok()) throw new Error('CSRF bootstrap failed (' + bootstrap.status() + ')')
    const { csrfToken } = await bootstrap.json()
    const response = await context.request.post(new URL('/api/v1/auth/token/', APP_URL).href, {
      data: { email: user + '@openzev.local', password: user + '1234' },
      headers: { Origin: new URL(APP_URL).origin, 'X-CSRFToken': csrfToken },
      maxRedirects: 0,
    })
    if (!response.ok()) throw new Error('Demo sign-in failed (' + response.status() + ')')
    return await context.storageState()
  } finally {
    await context.close()
  }
}

async function measure(browser, run, mobile, entry, storageState) {
  const page = await browser.newPage({
    locale: 'de-CH', timezoneId: 'Europe/Zurich', storageState,
    viewport: mobile ? { width: 400, height: 844 } : { width: 1440, height: 900 },
    isMobile: mobile, hasTouch: mobile, deviceScaleFactor: mobile ? 2 : 1,
  })
  const cdp = await page.context().newCDPSession(page)
  await cdp.send('Network.enable')
  await cdp.send('Network.emulateNetworkConditions', {
    offline: false, latency: mobile ? 80 : 30,
    downloadThroughput: (mobile ? 5 : 20) * 125000,
    uploadThroughput: (mobile ? 2 : 10) * 125000,
  })
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: mobile ? 4 : 1 })

  const pending = new Map()
  let step, failure
  let lastActivity = Date.now()
  cdp.on('Network.requestWillBeSent', ({ requestId, request }) => {
    if (request.url.startsWith('http')) pending.set(requestId, step)
  })
  cdp.on('Network.loadingFinished', ({ requestId, encodedDataLength }) => {
    const owner = pending.get(requestId)
    if (!owner) return
    pending.delete(requestId)
    lastActivity = Date.now()
    owner.bytes += encodedDataLength
    if (encodedDataLength > 0) owner.requests++
  })
  cdp.on('Network.loadingFailed', ({ requestId, canceled, errorText }) => {
    if (pending.delete(requestId) && !canceled) failure ??= new Error(errorText)
  })
  page.on('pageerror', error => { failure ??= error })
  page.on('response', response => {
    const status = response.status()
    if (status < 400) return
    const { origin, pathname } = new URL(response.url())
    if (entry !== 'site' && origin === new URL(APP_URL).origin) {
      if (entry === 'login' && status === 401 && ['/api/v1/auth/me/', '/api/v1/auth/token/refresh/'].includes(pathname)) return
      if (status === 404 && pathname === '/api/v1/metering/supplementary/sources/eligible/') return
    }
    failure ??= new Error(status + ' ' + pathname)
  })
  await page.addInitScript(() => {
    window.paint = {}
    new PerformanceObserver(list => {
      window.paint.lcp = Math.round(list.getEntries().at(-1).startTime)
    }).observe({ type: 'largest-contentful-paint', buffered: true })
    document.addEventListener('click', event => {
      if (event.target.closest('a.nav-link')) window.clicked = performance.now()
    }, true)
  })

  async function visit(view, selector, navigation = false) {
    const path = navigation ? '/' + view : view === 'login' ? '/login' : '/'
    const url = view === 'site' ? new URL(SITE_URL) : new URL(path, APP_URL)
    step = { run, mobile, view, bytes: 0, requests: 0 }
    lastActivity = Date.now()
    if (navigation) {
      if (mobile) await page.locator('.mobile-menu-button').click()
      await page.locator('a.nav-link[href="' + path + '"]').click()
    } else {
      const response = await page.goto(url.href, { waitUntil: 'commit' })
      if (!response?.ok()) throw new Error(view + ' document returned ' + response?.status())
    }
    const ready = await page.waitForFunction(({ selector, navigation, pathname }) => {
      const target = document.querySelector(selector)
      if (location.pathname !== pathname || !target?.checkVisibility() || !target.offsetHeight) return false
      if (selector === '.stat-figure' && !/\d/.test(target.textContent)) return false
      return Math.round(performance.now() - (navigation ? window.clicked : 0))
    }, { selector, navigation, pathname: url.pathname }).catch(cause => {
      throw failure ?? new Error(`${view} never became ready at ${new URL(page.url()).pathname}`, { cause })
    })
    step.ready = await ready.jsonValue()

    // End this step after all its requests finish and the network stays quiet for 500 ms.
    const deadline = Date.now() + 30_000
    while (!failure && (pending.size || Date.now() - lastActivity < 500)) {
      if (Date.now() > deadline) throw new Error(view + ' did not settle')
      await delay(50)
    }
    if (failure) throw failure
    const final = new URL(page.url())
    if (final.origin !== url.origin || final.pathname !== url.pathname) throw new Error('Unexpected destination for ' + view)
    if (!navigation) {
      const paint = await page.evaluate(() => ({
        fcp: Math.round(performance.getEntriesByName('first-contentful-paint')[0]?.startTime),
        ...window.paint,
      }))
      if (!paint.fcp || !paint.lcp) throw new Error('Missing paint timing for ' + view)
      Object.assign(step, paint)
    }
    console.log(JSON.stringify(step))
  }

  const overview = '.overview-period-grid > *'
  const targets = { site: 'main h1', login: '#login-password', admin: overview, participant: '.stat-figure' }
  await visit(entry, targets[entry])
  if (entry === 'admin') {
    await visit('revisit', overview)
    await visit('participants', '.participant-rows tbody tr', true)
    await visit('tariffs', '.tariff-overview tr[data-series-key]', true)
    await visit('dashboard', '.stat-figure', true)
  }
  await page.close()
}

const browser = await chromium.launch({ executablePath: CHROMIUM_PATH })
try {
  const entries = []
  if (SITE_URL) entries.push(['site'])
  if (APP_URL) entries.push(['login'], ['admin', await session(browser, 'admin')], ['participant', await session(browser, 'anna')])
  for (let run = 1; run <= runs; run++) {
    for (const mobile of [false, true]) {
      for (const [entry, state] of entries) await measure(browser, run, mobile, entry, state)
    }
  }
} finally {
  await browser.close()
}
