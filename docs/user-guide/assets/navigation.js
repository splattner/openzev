// Material uses labels to open its mobile panels. Let a keyboard activate
// the same controls and return to them when the panel closes.
for (const name of ['drawer', 'search']) {
  const toggle = document.getElementById('__' + name)
  const trigger = document.querySelector('.md-header__button[for="__' + name + '"]')
  const target = document.querySelector(name === 'drawer' ? '.md-nav--primary' : '.md-search__input')
  if (!toggle || !trigger || !target) continue

  trigger.setAttribute('role', 'button')
  trigger.setAttribute('aria-label', target.getAttribute('aria-label'))
  trigger.setAttribute('aria-expanded', String(toggle.checked))
  trigger.tabIndex = 0
  trigger.addEventListener('keydown', event => {
    if (event.key !== ' ' && event.key !== 'Enter') return
    event.preventDefault()
    trigger.click()
  })
  toggle.addEventListener('change', () => {
    trigger.setAttribute('aria-expanded', String(toggle.checked))
    if (!trigger.getClientRects().length) return
    if (!toggle.checked) {
      trigger.focus({ preventScroll: true })
    } else if (name === 'drawer') {
      const current = target.querySelector('a[aria-current="page"]')
      const first = current || target.querySelector('a.md-nav__link')
      first?.focus()
    } else {
      target.focus()
    }
  })
}

document.addEventListener('keydown', event => {
  if (event.key === 'Escape') document.querySelector('#__drawer:checked')?.click()
})
