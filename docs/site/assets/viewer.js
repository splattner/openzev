const viewer = document.querySelector('dialog')
const shots = document.querySelectorAll('.shot')
for (const link of shots) {
  link.addEventListener('blur', () => link.classList.remove('dismissed'))
  link.addEventListener('mouseleave', () => link.classList.remove('dismissed'))
}
document.addEventListener('keydown', event => {
  if (event.key !== 'Escape' || viewer.open) return
  for (const link of shots) {
    if (link.matches(':hover, :focus')) link.classList.add('dismissed')
  }
})

// Keep the original links for browsers without modal dialogs and for new tabs.
if (viewer.showModal) {
  const viewport = viewer.querySelector('.viewport')
  const caption = viewer.querySelector('#viewer-caption')
  const zoom = viewer.querySelector('.zoom')
  const close = viewer.querySelector('.close')
  const status = viewer.querySelector('[role="status"]')
  const retry = viewer.querySelector('.retry')
  const image = new Image()
  viewport.append(image)

  function setZoom(magnified) {
    viewer.classList.toggle('magnified', magnified)
    zoom.setAttribute('aria-label', magnified ? zoom.dataset.fit : zoom.dataset.zoom)
    viewport.tabIndex = magnified ? 0 : -1
    viewport.scrollTo(0, 0)
  }

  function updateZoom() {
    if (!viewer.open || image.hidden) return
    zoom.hidden = !viewer.classList.contains('magnified') &&
      image.naturalWidth <= image.width && image.naturalHeight <= image.height
  }

  function loadImage(src) {
    // Browsers may paint the last successfully loaded image until the new one arrives.
    image.hidden = true
    viewer.style.removeProperty('--fit-width')
    zoom.hidden = true
    retry.hidden = true
    status.textContent = status.dataset.loading
    image.src = src
  }

  image.onload = () => {
    status.textContent = ''
    // Firefox can size the scrollable grid to the toolbar alone. CSS caps this to the viewport.
    // The captures are 2×. Open at the original layout size and keep full pixels for zoom.
    viewer.style.setProperty('--fit-width', image.naturalWidth / 2 + 'px')
    image.hidden = false
    updateZoom()
  }
  image.onerror = () => {
    status.textContent = status.dataset.error
    retry.hidden = false
  }
  retry.addEventListener('click', () => {
    caption.focus()
    loadImage(image.src)
  })
  window.addEventListener('resize', () => {
    if (viewer.open) {
      setZoom(false)
      updateZoom()
    }
  })

  for (const link of shots) {
    link.setAttribute('aria-haspopup', 'dialog')
    link.addEventListener('click', event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
      event.preventDefault()
      caption.textContent = link.dataset.caption
      image.alt = link.querySelector('img').alt
      loadImage(link.href)
      setZoom(false)
      viewer.showModal()
    })
  }

  zoom.addEventListener('click', () => {
    const magnified = !viewer.classList.contains('magnified')
    setZoom(magnified)
    if (magnified) viewport.focus()
    updateZoom()
  })
  close.addEventListener('click', () => viewer.close())
  viewer.addEventListener('click', event => {
    if (event.target === viewer) viewer.close()
  })
}
