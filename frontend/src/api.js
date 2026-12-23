import { reactive } from 'vue'

const KEY = 'splash-squad-session' // the app's first name; changing it would sign everyone out

function load() {
  try {
    return JSON.parse(localStorage.getItem(KEY)) || {}
  } catch {
    return {}
  }
}

export const session = reactive({ token: null, user: null, ...load() })

export function saveSession(token, user) {
  session.token = token
  session.user = user
  localStorage.setItem(KEY, JSON.stringify({ token, user }))
}

export function setUser(user) {
  saveSession(session.token, user)
}

export function logout() {
  const token = session.token
  forgetDevice(token)
  if (window.Capacitor?.isNativePlatform()) import('./phone').then((p) => p.phoneSignedOut(token)) // the phone app
  sessionStorage.clear() // unsent messages
  session.token = null
  session.user = null
  localStorage.removeItem(KEY)
  window.google?.accounts?.id?.disableAutoSelect?.()
}

// The next person on this phone must not get my notifications.
async function forgetDevice(token) {
  try {
    const sub = await (await navigator.serviceWorker?.getRegistration())?.pushManager.getSubscription()
    if (!sub) return
    fetch('/api/push', { method: 'DELETE', keepalive: true, headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token }, body: JSON.stringify({ endpoint: sub.endpoint }) }).catch(() => {})
    await sub.unsubscribe()
  } catch { /* nothing to forget */ }
}

export async function api(path, { method = 'GET', body } = {}) {
  const res = await fetch('/api' + path, {
    method,
    headers: {
      'Content-Type': 'application/json',
      ...(session.token ? { Authorization: 'Bearer ' + session.token } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (res.status === 401 && session.token) {
    logout()
    location.href = '/login'
  }
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(data.detail || 'Something went wrong — try again')
  return data
}

// Local calendar helpers (never use toISOString for "today")
export function ymd(d) {
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}
export function parseYmd(s) {
  const [y, m, d] = s.split('-').map(Number)
  return new Date(y, m - 1, d)
}
export function addDays(s, n) {
  const d = parseYmd(s)
  d.setDate(d.getDate() + n)
  return ymd(d)
}
export function mondayOf(s) {
  const d = parseYmd(s)
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7))
  return ymd(d)
}
