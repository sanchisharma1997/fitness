// What only the phone app can do (Android and iPhone): Google sign-in on the phone, notifications through
// Firebase, and steps and workouts from Health Connect or Apple Health. On the website `inApp` is false, nothing here runs and the
// plugins are never downloaded.
import { reactive, watch } from 'vue'
import { Capacitor } from '@capacitor/core'
import { api, session } from './api'
import { myZone, todayYmd } from './clock'

export const inApp = Capacitor.isNativePlatform()
export const platform = Capacitor.getPlatform() // android | ios | web
export const healthName = platform === 'ios' ? 'Apple Health' : 'Health Connect'

// ---------- signing in ----------

// A plugin must never be returned from an async function: JavaScript would take it for a promise. So the
// helpers below return the plugin's module, and callers take the plugin out of it.
let google = null

// Google's own account picker on the phone. Gives the same kind of ID token the website's button does.
// An iPhone needs its own client ID as well. The token is still made out to the website's, so the server checks both alike.
export async function phoneGoogleSignIn({ google_client_id: webClientId, google_ios_client_id: iOSClientId }) {
  if (platform === 'ios' && !iOSClientId) throw new Error("Google sign-in isn't set up for iPhones yet.")
  const { SocialLogin } = await import('@capgo/capacitor-social-login')
  if (!google) {
    await SocialLogin.initialize({ google: platform === 'ios'
      ? { iOSClientId, iOSServerClientId: webClientId }
      : { webClientId, skipAuthOnlyAuthorizationAfterSignIn: true } })
    google = { ready: true }
  }
  try {
    const { result } = await SocialLogin.login({ provider: 'google', options: {} })
    if (!result?.idToken) throw new Error('no token')
    return result.idToken
  } catch (e) {
    if (/cancel/i.test(e?.message || '')) return null // they closed the picker
    throw new Error("Google sign-in didn't work on this phone. Try again in a moment.")
  }
}

async function forgetGoogle() {
  if (!google) return
  try {
    const { SocialLogin } = await import('@capgo/capacitor-social-login')
    await SocialLogin.logout({ provider: 'google' })
  } catch { /* not signed in there */ }
}

// ---------- notifications ----------

const TOKEN = 'fs-app-push-token' // this phone's Firebase address, to remove it when someone signs out
const OFF = 'fs-app-push-off' // they switched notifications off in the app

const pushModule = () => import('@capacitor/push-notifications')
const pushReady = platform !== 'android' || / push\b/.test(navigator.userAgent.split('FitnessSquadApp')[1] || '') // see capacitor.config.js
const NOT_READY = "Notifications aren't ready in this version of the app yet."
let listening = false

async function listen(router) {
  if (listening || !pushReady) return
  listening = true
  const { PushNotifications: Push } = await pushModule()
  await Push.addListener('registration', ({ value }) => {
    localStorage.setItem(TOKEN, value)
    if (session.token) api('/push/app', { method: 'POST', body: { token: value, platform } }).catch(() => {})
  })
  await Push.addListener('pushNotificationActionPerformed', ({ notification }) => {
    const url = notification?.data?.url
    if (typeof url === 'string' && url.startsWith('/')) router.push(url) // they tapped one
  })
  if (platform === 'android') {
    await Push.createChannel({ id: 'news', name: 'Messages and reminders', importance: 4, visibility: 1 }).catch(() => {})
  }
}

// Same states as push.js: on, off, blocked
export async function phonePushState() {
  if (!pushReady) return 'off'
  const { PushNotifications: Push } = await pushModule()
  const { receive } = await Push.checkPermissions()
  if (receive === 'denied') return 'blocked'
  return receive === 'granted' && localStorage.getItem(OFF) !== '1' ? 'on' : 'off'
}

function registered() {
  return new Promise((resolve, reject) => {
    pushModule().then(async ({ PushNotifications: Push }) => {
      const ok = await Push.addListener('registration', () => { ok.remove(); bad.remove(); resolve() })
      const bad = await Push.addListener('registrationError', (e) => { ok.remove(); bad.remove(); reject(new Error(e?.error || 'no token')) })
      Push.register().catch(reject)
    })
  })
}

export async function phonePushOn() {
  if (!pushReady) throw new Error(NOT_READY)
  const { PushNotifications: Push } = await pushModule()
  let { receive } = await Push.checkPermissions()
  if (receive !== 'granted') receive = (await Push.requestPermissions()).receive
  if (receive !== 'granted') return receive === 'denied' ? 'blocked' : 'off'
  localStorage.removeItem(OFF)
  try {
    await registered()
  } catch {
    throw new Error(NOT_READY)
  }
  return 'on'
}

export async function phonePushOff() {
  localStorage.setItem(OFF, '1')
  await dropPhone(session.token)
  return 'off'
}

async function dropPhone(token) {
  const value = localStorage.getItem(TOKEN)
  if (!value || !token) return
  await fetch('/api/push/app', {
    method: 'DELETE', keepalive: true, body: JSON.stringify({ token: value }),
    headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
  }).catch(() => {})
}

// When someone signs out: this phone must not get their notifications, and the next person picks their own account.
export function phoneSignedOut(token) {
  dropPhone(token)
  forgetGoogle()
  localStorage.removeItem(HEALTH)
  health.state = health.state === 'none' ? 'none' : 'off'
}

// ---------- steps and workouts from Health Connect or Apple Health ----------

const HEALTH = 'fs-health-on' // they connected it in this app
const READ = ['steps', 'workouts'] // only these; the app never writes anything
const healthModule = () => import('@capgo/capacitor-health')

// unknown | none (no health app on this phone) | off | on
export const health = reactive({ state: 'unknown', busy: false, error: '', last: null })

export async function checkHealth() {
  if (!inApp) return (health.state = 'none')
  try {
    const { Health } = await healthModule()
    const { available } = await Health.isAvailable()
    if (!available) return (health.state = 'none')
    const { readAuthorized = [] } = await Health.checkAuthorization({ read: READ })
    health.state = readAuthorized.length && localStorage.getItem(HEALTH) === '1' ? 'on' : 'off'
  } catch {
    health.state = 'none'
  }
  return health.state
}

export async function connectHealth() {
  health.error = ''
  health.busy = true
  try {
    const { Health } = await healthModule()
    const { readAuthorized = [] } = await Health.requestAuthorization({ read: READ })
    if (!readAuthorized.length) {
      health.error = 'Nothing was shared. You can allow steps and exercise any time.'
      return
    }
    localStorage.setItem(HEALTH, '1')
    health.state = 'on'
  } catch {
    health.error = `${healthName} didn't open. Check that it's installed and up to date.`
  } finally {
    health.busy = false
  }
  await syncHealth()
}

export function disconnectHealth() {
  localStorage.removeItem(HEALTH)
  health.state = 'off'
  health.last = null
}

export async function openHealthSettings() {
  try {
    const { Health } = await healthModule()
    await Health.openHealthConnectSettings()
  } catch { /* nothing to open */ }
}

// Midnight a week ago, on this person's own clock, so each hour of steps falls inside one of their days.
function weekAgoMidnight() {
  const now = new Date()
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: myZone(), hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' })
    .formatToParts(now).map((x) => [x.type, Number(x.value)]))
  const sinceMidnight = ((p.hour * 60 + p.minute) * 60 + p.second) * 1000 + now.getMilliseconds()
  return new Date(now - sinceMidnight - 7 * 86400000)
}

let syncing = null
export function syncHealth() {
  if (!inApp || health.state !== 'on' || !session.token) return Promise.resolve(null)
  syncing ??= (async () => {
    health.busy = true
    health.error = ''
    try {
      const { Health } = await healthModule()
      // They can allow one and not the other, and change their mind later: only ask for what's allowed now
      const { readAuthorized: may = [] } = await Health.checkAuthorization({ read: READ })
      if (!may.length) {
        health.state = 'off'
        return null
      }
      const startDate = weekAgoMidnight().toISOString()
      const endDate = new Date().toISOString()
      const { samples } = !may.includes('steps') ? { samples: [] }
        : await Health.queryAggregated({ dataType: 'steps', startDate, endDate, bucket: 'hour', aggregation: 'sum' })
      const hours = samples.filter((s) => s.value > 0).map((s) => ({ start: s.startDate, steps: Math.round(s.value) }))
      const workouts = []
      let anchor
      if (may.includes('workouts')) do {
        const page = await Health.queryWorkouts({ startDate, endDate, limit: 50, ascending: true, anchor })
        workouts.push(...page.workouts)
        anchor = page.anchor
      } while (anchor && workouts.length < 100)
      const out = await api('/me/health-sync', {
        method: 'POST',
        body: {
          source: platform === 'ios' ? 'apple_health' : 'health_connect',
          hours: hours.slice(-240),
          workouts: workouts.slice(0, 100).map((w) => ({
            id: w.platformId || `${w.startDate}/${w.workoutType}`, type: w.workoutType || 'other',
            start: w.startDate, end: w.endDate, ...(w.totalDistance ? { distance_m: w.totalDistance } : {}),
          })),
        },
      })
      health.last = { at: new Date(), workouts: out.workouts.length, steps: out.steps[todayYmd()] ?? null }
      if (out.updated_days.length) window.dispatchEvent(new CustomEvent('health-synced', { detail: out }))
      return out
    } catch (e) {
      health.error = e.message?.includes('Something') ? e.message : `Couldn't read ${healthName} just now.`
      return null
    } finally {
      health.busy = false
      syncing = null
    }
  })()
  return syncing
}

// ---------- starting the app ----------

// Called once from main.js. Android's back button goes back a page, notification taps open the right screen,
// and coming back to the app syncs steps again.
export async function startPhoneApp(router) {
  if (!inApp) return
  document.documentElement.classList.add('in-app')
  const { App } = await import('@capacitor/app')
  App.addListener('backButton', ({ canGoBack }) => (canGoBack ? history.back() : App.minimizeApp()))
  App.addListener('resume', () => syncHealth())
  listen(router).catch(() => {})
  watch(() => session.token, async (signedIn) => signedIn && (await checkHealth()) === 'on' && syncHealth(), { immediate: true })
}
