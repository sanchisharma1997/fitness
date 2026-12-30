// Reads the barcode on packaged food (EAN-13, EAN-8 and UPC-A) from the camera or a photo.
// Android's own reader is used where the browser has it. Everywhere else, like iPhones, the reader below does the
// job, so no extra library is needed. It looks along lines through the picture and measures the bars.

const L = ['3211', '2221', '2122', '1411', '1132', '1231', '1114', '1312', '1213', '3112'].map((p) => [...p].map(Number))
const G = L.map((p) => [...p].reverse())
const FIRST = ['LLLLLL', 'LLGLGG', 'LLGGLG', 'LLGGGL', 'LGLLGG', 'LGGLLG', 'LGGGLL', 'LGLGLG', 'LGLGGL', 'LGGLGL'] // which half-patterns spell the first digit

export function validCode(code) {
  if (!/^(\d{8}|\d{12,14})$/.test(code)) return false
  const d = [...code].map(Number)
  const check = d.pop()
  return (10 - (d.reverse().reduce((sum, n, i) => sum + n * (i % 2 ? 1 : 3), 0) % 10)) % 10 === check
}

// How wide each bar and gap is along one line of brightness values. Starts with a gap.
function widths(line) {
  const n = line.length
  const half = Math.max(6, Math.round(n / 60))
  // The darkest and lightest value near each point; halfway between them is where a bar ends
  const near = (pick) => {
    const parts = Math.ceil(n / half)
    const best = new Float32Array(parts)
    for (let p = 0; p < parts; p++) {
      best[p] = line[p * half]
      for (let i = p * half + 1; i < Math.min(n, (p + 1) * half); i++) best[p] = pick(best[p], line[i])
    }
    return best.map((v, p) => pick(v, best[Math.max(0, p - 1)], best[Math.min(parts - 1, p + 1)]))
  }
  const low = near(Math.min)
  const high = near(Math.max)
  const level = (list, i) => { // smoothly from one part to the next
    const x = Math.max(0, Math.min(list.length - 1, i / half - 0.5))
    const p = Math.floor(x)
    return list[p] + (list[Math.min(list.length - 1, p + 1)] - list[p]) * (x - p)
  }
  const diff = (i) => {
    const lo = level(low, i)
    const hi = level(high, i)
    return hi - lo < 24 ? 1 : line[i] - (lo + hi) / 2 // hardly any difference: plain paper
  }
  const out = []
  let last = 0
  let before = diff(0)
  let dark = false
  for (let i = 1; i < n; i++) {
    const now = diff(i)
    if (now < 0 !== dark) {
      const at = i - 1 + (before === now ? 0.5 : Math.min(1, Math.max(0, before / (before - now)))) // between two pixels
      out.push(at - last)
      last = at
      dark = !dark
    }
    before = now
  }
  out.push(n - last)
  return out
}

function digit(w, at, sets) {
  const total = w[at] + w[at + 1] + w[at + 2] + w[at + 3]
  let best = null
  for (const [name, set] of sets) {
    for (let d = 0; d < 10; d++) {
      let off = 0
      for (let i = 0; i < 4; i++) off += Math.abs((w[at + i] * 7) / total - set[d][i])
      if (!best || off < best.off) best = { d, name, off }
    }
  }
  return best.off < 2 ? best : null
}

function readFrom(all, at, perSide) {
  const size = 3 + perSide * 4 + 5 + perSide * 4 + 3
  if (at + size > all.length) return null
  let whole = 0
  for (let i = at; i < at + size; i++) whole += all[i]
  const unit = whole / (perSide * 14 + 11)
  if (all[at - 1] < unit * 3 || (at + size < all.length && all[at + size] < unit * 3)) return null // needs clear space on both sides
  const w = all.slice(at, at + size)
  // Blur and ink make every bar a bit too wide and every gap too narrow (or the other way round). The guard bars
  // are all one unit wide, so they show by how much.
  const mid = 3 + perSide * 4
  const guards = [0, 1, 2, mid, mid + 1, mid + 2, mid + 3, mid + 4, size - 3, size - 2, size - 1]
  const mean = (dark) => {
    const list = guards.filter((i) => (i % 2 === 0) === dark)
    return list.reduce((sum, i) => sum + w[i], 0) / list.length
  }
  const spread = (mean(true) - mean(false)) / 2
  if (Math.abs(spread) > unit * 0.7) return null
  for (let i = 0; i < size; i++) w[i] = Math.max(0, w[i] + (i % 2 ? spread : -spread))
  if (guards.some((i) => w[i] < unit * 0.45 || w[i] > unit * 1.7)) return null
  let code = ''
  let halves = ''
  for (let i = 0; i < perSide * 2; i++) {
    const right = i >= perSide
    const start = 3 + i * 4 + (right ? 5 : 0)
    const wide = (w[start] + w[start + 1] + w[start + 2] + w[start + 3]) / unit
    if (wide < 5.5 || wide > 8.5) return null
    const found = digit(w, start, right || perSide === 4 ? [['L', L]] : [['L', L], ['G', G]])
    if (!found) return null
    code += found.d
    if (!right) halves += found.name
  }
  if (perSide === 6) {
    const first = FIRST.indexOf(halves)
    if (first < 0) return null
    code = first + code
  }
  return validCode(code) ? code : null
}

export function readLine(line) {
  const w = widths(line)
  for (const list of [w, w.length % 2 ? [...w].reverse() : null]) { // upside down reads backwards
    if (!list) continue
    for (let at = 1; at + 43 <= list.length; at += 2) {
      const code = readFrom(list, at, 6) || readFrom(list, at, 4)
      if (code) return code
    }
  }
  return null
}

// image: what canvas.getImageData gives. Tries lines across, then lines down for a pack held sideways.
export function readImage({ data, width, height }, lines = 24) {
  const light = (i) => data[i] * 0.3 + data[i + 1] * 0.59 + data[i + 2] * 0.11
  for (const across of [true, false]) {
    const [long, short] = across ? [width, height] : [height, width]
    for (let n = 0; n < lines; n++) {
      const step = (n % 2 ? -1 : 1) * Math.ceil(n / 2) // from the middle outwards
      const at = Math.round(short / 2 + (step * short) / (lines + 1))
      const line = new Float32Array(long)
      for (let i = 0; i < long; i++) {
        let sum = 0
        for (let k = -1; k <= 1; k++) { // three lines together, against noise
          const other = Math.min(short - 1, Math.max(0, at + k))
          sum += light(4 * (across ? other * width + i : i * width + other))
        }
        line[i] = sum / 3
      }
      const code = readLine(line)
      if (code) return code
    }
  }
  return null
}

let own = null
async function builtIn() {
  if (own !== null) return own
  try {
    const formats = (await window.BarcodeDetector.getSupportedFormats()).filter((f) => ['ean_13', 'ean_8', 'upc_a'].includes(f))
    own = formats.length ? new window.BarcodeDetector({ formats }) : false
  } catch {
    own = false // this browser has none
  }
  return own
}

function pixels(source, width, height, most) {
  const scale = Math.min(1, most / Math.max(width, height))
  const c = document.createElement('canvas')
  c.width = Math.round(width * scale)
  c.height = Math.round(height * scale)
  const g = c.getContext('2d', { willReadFrequently: true })
  g.drawImage(source, 0, 0, c.width, c.height)
  return g.getImageData(0, 0, c.width, c.height)
}

async function look(source, width, height, sizes, lines) {
  const reader = await builtIn()
  if (reader) {
    try {
      const code = (await reader.detect(source)).map((x) => x.rawValue).find(validCode)
      if (code) return code
    } catch {
      own = false // it's there but doesn't work on this phone
    }
  }
  for (const size of sizes) {
    const code = readImage(pixels(source, width, height, size), lines)
    if (code) return code
  }
  return null
}

export const readVideo = (video) => (video.videoWidth ? look(video, video.videoWidth, video.videoHeight, [1280], 14) : Promise.resolve(null))

export async function readPhoto(file) {
  const img = new Image()
  img.src = URL.createObjectURL(file)
  try {
    await img.decode()
    return await look(img, img.naturalWidth, img.naturalHeight, [1600, 900, 2600], 60)
  } catch {
    return null
  } finally {
    URL.revokeObjectURL(img.src)
  }
}
