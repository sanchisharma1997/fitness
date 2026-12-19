// Makes the blue water at the top of every page (".band") playful: it drifts by itself (style.css),
// rushes when you move over it or scroll, and splashes where you tap.
import { bloop } from './fun'

const calm = matchMedia('(prefers-reduced-motion: reduce)')
const CONTROLS = 'a, button, input, textarea, select, label, [role="button"], .v-chip, .v-alert'
let speed = 1
let frame = 0
let lastRipple = 0
let lastTap = 0

// speed up the drifting waves, then let them settle again
function rush(to) {
  speed = Math.min(6, Math.max(speed, to))
  if (!frame) frame = requestAnimationFrame(settle)
}
function settle() {
  speed += (1 - speed) * 0.035
  if (speed < 1.03) speed = 1
  for (const band of document.querySelectorAll('.band')) {
    for (const a of band.getAnimations({ subtree: true })) {
      if (a.animationName?.startsWith('drift')) a.playbackRate = speed
    }
  }
  frame = speed === 1 ? 0 : requestAnimationFrame(settle)
}

function add(band, cls, x, y, vars = {}) {
  const el = document.createElement('i')
  el.className = cls
  el.setAttribute('aria-hidden', 'true')
  el.style.left = x + 'px'
  el.style.top = y + 'px'
  for (const [k, v] of Object.entries(vars)) el.style.setProperty(k, v)
  el.addEventListener('animationend', () => el.remove())
  band.append(el)
}

const spot = (band, e) => {
  const r = band.getBoundingClientRect()
  return [e.clientX - r.left, e.clientY - r.top]
}

function splash(band, x, y) {
  add(band, 'ripple', x, y, { '--size': '150px' })
  add(band, 'ripple', x, y, { '--size': '90px' })
  for (let i = 0; i < 9; i++) {
    const side = (i - 4) * 15 + (Math.random() - 0.5) * 14
    add(band, 'droplet', x, y, { '--x': side + 'px', '--up': -(35 + Math.random() * 45) + 'px', '--s': 0.6 + Math.random() * 0.7 })
  }
}

export function startWaves() {
  document.addEventListener('pointermove', (e) => {
    if (calm.matches || e.pointerType === 'touch') return
    const band = e.target.closest?.('.band')
    if (!band) return
    rush(2.6)
    if (e.timeStamp - lastRipple < 110) return
    lastRipple = e.timeStamp
    add(band, 'ripple', ...spot(band, e), { '--size': '46px' })
  }, { passive: true })

  document.addEventListener('click', (e) => {
    const band = e.target.closest?.('.band')
    if (!band || e.target.closest(CONTROLS) || e.timeStamp - lastTap < 120) return
    lastTap = e.timeStamp
    bloop(Math.floor(Math.random() * 8))
    if (calm.matches) return
    rush(6)
    splash(band, ...spot(band, e))
  })

  let y = window.scrollY
  window.addEventListener('scroll', () => {
    const moved = Math.abs(window.scrollY - y)
    y = window.scrollY
    if (!calm.matches && y < 500) rush(1 + moved / 12)
  }, { passive: true })
}
