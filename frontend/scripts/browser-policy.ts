import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import type { Plugin } from 'vite'

function apiSource(base: string) {
  if (/^\/(?![\\/])/.test(base)) return ''
  const url = new URL(base)
  // Only interpolate a canonical, literal host and port into nginx and CSP.
  const local = url.protocol === 'http:' && ['localhost', '127.0.0.1'].includes(url.hostname)
  if ((!local && url.protocol !== 'https:') || url.username || url.password ||
      !/^[a-z0-9.-]+$/.test(url.hostname)) {
    throw new Error('Expected a root-relative VITE_API_BASE_URL or an HTTPS API origin')
  }
  return ' ' + url.origin
}

export function contentSecurityPolicy(apiBase = '/api/v1') {
  return [
    "default-src 'none'",
    "base-uri 'none'",
    "object-src 'none'",
    "frame-ancestors 'none'",
    "form-action 'self'",
    "script-src 'self'",
    "worker-src 'none'",
    "style-src 'self' 'unsafe-inline'", // Mantine, chart and Leaflet styles
    "font-src 'self'",
    "img-src 'self' data: https:", // includes runtime-configured HTTPS map tiles
    "frame-src blob:", // authenticated PDF previews
    "connect-src 'self'" + apiSource(apiBase),
  ].join('; ')
}

function nginxMaps(policy: string) {
  // Django owns upstream responses, including its opt-in documentation
  // pages. Apply the SPA policy to local files and nginx-generated errors.
  return `map $upstream_http_content_security_policy $spa_csp {
  "" "${policy}";
  default "";
}
map $upstream_http_referrer_policy $spa_referrer {
  "" no-referrer;
  default "";
}
map $upstream_http_x_content_type_options $spa_nosniff {
  "" nosniff;
  default "";
}`
}

// Keep both servers tied to the API origin compiled into the app.
const cspFile = '.vite/csp.txt'
export const browserPolicy: Plugin = {
  name: 'openzev-browser-policy',
  generateBundle() {
    const policy = contentSecurityPolicy(this.environment.config.env.VITE_API_BASE_URL)
    this.emitFile({ type: 'asset', fileName: cspFile, source: policy })
    this.emitFile({ type: 'asset', fileName: '.vite/browser-policy.conf', source: nginxMaps(policy) })
  },
  configurePreviewServer({ config, middlewares }) {
    const policy = readFileSync(resolve(config.root, config.build.outDir, cspFile), 'utf8')
    middlewares.use((_request, response, next) => {
      response.setHeader('Content-Security-Policy', policy)
      response.setHeader('Referrer-Policy', 'no-referrer')
      response.setHeader('X-Content-Type-Options', 'nosniff')
      next()
    })
  },
}
