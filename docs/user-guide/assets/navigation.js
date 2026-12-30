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
      // Mobile search no longer moves the page. Restoring Material's saved
      // offset would undo the browser's link or history navigation.
      if (name === 'search') document.body.style.removeProperty('top')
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

// Material's panel handler misses Unicode IDs because it uses the encoded hash.
window.addEventListener('hashchange', () => {
  if (!document.querySelector('article :target')) return
  for (const panel of document.querySelectorAll('#__drawer:checked, #__search:checked')) panel.click()
})

// Re-selecting the current heading skips hashchange. Let the link take
// effect before closing the drawer and restoring focus.
document.querySelector('.md-nav--primary')?.addEventListener('click', event => {
  if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
  const link = event.target.closest('a[href]')
  if (link?.hash && link.href === location.href) {
    requestAnimationFrame(() => document.querySelector('#__drawer:checked')?.click())
  }
})

// Material shows this button on upward scroll, including jumps to a heading.
for (const button of document.querySelectorAll('.md-top')) {
  const avoidTarget = () => {
    if (button.hidden) return
    const target = document.querySelector('article :target:is(h1,h2,h3,h4,h5,h6)')?.getBoundingClientRect()
    const box = button.getBoundingClientRect()
    const overlaps = target && target.bottom > box.top && target.top < box.bottom
    button.style.visibility = overlaps ? 'hidden' : ''
  }
  window.addEventListener('scroll', avoidTarget)
  window.addEventListener('resize', avoidTarget)
  window.addEventListener('hashchange', avoidTarget)
}
