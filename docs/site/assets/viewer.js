// Keep the original links for browsers without modal dialogs and for new tabs.
const viewer = document.querySelector('dialog')
if (viewer.showModal) {
  const viewport = viewer.querySelector('.viewport')
  const caption = viewer.querySelector('#viewer-caption')
  const zoom = viewer.querySelector('.zoom')
  const image = new Image()
  image.alt = '' // The dialog caption provides the full description.
  viewport.append(image)

  function setZoom(magnified) {
    viewer.classList.toggle('magnified', magnified)
    zoom.setAttribute('aria-label', magnified ? zoom.dataset.fit : zoom.dataset.zoom)
    viewport.tabIndex = magnified ? 0 : -1
    viewport.scrollTo(0, 0)
  }

  function updateZoom() {
    if (!viewer.open) return
    zoom.hidden = !viewer.classList.contains('magnified') &&
      image.naturalWidth <= image.width && image.naturalHeight <= image.height
  }

  image.onload = updateZoom
  window.addEventListener('resize', () => {
    if (viewer.open) {
      setZoom(false)
      updateZoom()
    }
  })

  document.querySelectorAll('.shot').forEach(link => {
    link.setAttribute('aria-haspopup', 'dialog')
    link.addEventListener('click', event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
      event.preventDefault()
      caption.textContent = link.querySelector('img').alt
      image.src = link.href
      setZoom(false)
      viewer.showModal()
      updateZoom()
    })
  })

  zoom.addEventListener('click', () => {
    const magnified = !viewer.classList.contains('magnified')
    setZoom(magnified)
    if (magnified) viewport.focus()
    updateZoom()
  })
  viewer.querySelector('.close').addEventListener('click', () => viewer.close())
  viewer.addEventListener('click', event => {
    if (event.target === viewer) viewer.close()
  })
}
