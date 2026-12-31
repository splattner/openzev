/** Shared by guide captures, UI reviews and loading measurements. */
export async function verifyDemoSession(request, { api, email, role }) {
  const profile = await request.get(`${api}/auth/me/`, { maxRedirects: 0 })
  if (!profile.ok()) throw new Error('Demo session expired. Restart with a fresh sign-in.')
  const user = await profile.json()
  if (user.email?.toLowerCase() !== email.toLowerCase() || user.role !== role ||
      user.impersonated_by || user.privileged_mfa || user.must_change_password) {
    throw new Error('Check the demo identity and complete password and MFA setup before capturing.')
  }
}

export async function signInToDemo(request, { base, api, email, password, role, codeVariable }) {
  if (![base, api].every(url => ['localhost', '127.0.0.1', '[::1]'].includes(new URL(url).hostname))) {
    throw new Error('Only sign in to an isolated loopback demo.')
  }
  const bootstrap = await request.get(`${api}/auth/csrf/`, { maxRedirects: 0 })
  if (!bootstrap.ok()) throw new Error(`CSRF bootstrap failed (${bootstrap.status()})`)
  const { csrfToken } = await bootstrap.json()
  const headers = { Origin: new URL(api).origin, 'X-CSRFToken': csrfToken }
  const response = await request.post(`${api}/auth/token/`, {
    data: { email, password }, headers, maxRedirects: 0,
  })
  if (!response.ok()) throw new Error(`Demo login failed (${response.status()})`)
  const login = await response.json()
  if (login.mfa_required) {
    const code = process.env[codeVariable]
    if (!code) throw new Error(`Supply a fresh ${codeVariable} for the enrolled demo account.`)
    const challenge = await request.post(`${api}/auth/token/mfa/`, {
      data: { mfa_token: login.mfa_token, code }, headers, maxRedirects: 0,
    })
    if (!challenge.ok()) throw new Error('Demo MFA failed. Supply a fresh code.')
  }
  await verifyDemoSession(request, { api, email, role })
}
