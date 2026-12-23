// Notifications on this phone or computer.
import { reactive } from 'vue'
import { api, session } from './api'
import { inApp, phonePushOff, phonePushOn, phonePushState } from './phone'

const can = inApp || 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window
const iPhone = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)

// off | on | blocked (they said no in the browser) | install (iPhones need the app on the Home Screen) | none (not possible here)
export const push = reactive({ state: can ? 'off' : iPhone ? 'install' : 'none', busy: false, error: '' })

const bytes = (s) => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0))
const current = async () => (await navigator.serviceWorker.getRegistration())?.pushManager.getSubscription()
const save = (sub) => {
  const { endpoint, keys } = sub.toJSON()
  return api('/push', { method: 'POST', body: { endpoint, keys } })
}

// When the app starts: is it on here? If so, tell the server again in case it forgot this device.
export async function checkPush() {
  if (!can || !session.token) return
  if (inApp) return (push.state = await phonePushState()) === 'on' && phonePushOn().catch(() => {}) // the phone app: Firebase
  if (Notification.permission === 'denied') return (push.state = 'blocked')
  const sub = await current().catch(() => null)
  push.state = sub ? 'on' : 'off'
  if (sub) save(sub).catch(() => {})
}

export async function turnOn() {
  push.busy = true
  push.error = ''
  try {
    if (inApp) return (push.state = await phonePushOn())
    const answer = await Notification.requestPermission()
    if (answer !== 'granted') return (push.state = answer === 'denied' ? 'blocked' : 'off')
    await navigator.serviceWorker.register('/sw.js')
    const { pushManager } = await navigator.serviceWorker.ready
    const { key } = await api('/push')
    const options = { userVisibleOnly: true, applicationServerKey: bytes(key) }
    const sub = await pushManager.subscribe(options).catch(async () => {
      await (await pushManager.getSubscription())?.unsubscribe() // made with an older key
      return pushManager.subscribe(options)
    })
    await save(sub)
    push.state = 'on'
  } catch (e) {
    push.error = e.name === 'Error' ? e.message : "This browser couldn't turn notifications on. Try again, or use another browser."
  } finally {
    push.busy = false
  }
}

export async function turnOff() {
  push.busy = true
  push.error = ''
  try {
    if (inApp) return (push.state = await phonePushOff())
    const sub = await current()
    if (sub) {
      await api('/push', { method: 'DELETE', body: { endpoint: sub.endpoint } })
      await sub.unsubscribe()
    }
    push.state = 'off'
  } catch (e) {
    push.error = e.message
  } finally {
    push.busy = false
  }
}
