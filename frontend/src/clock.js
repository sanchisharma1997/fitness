// What day and time it is for this person. Everything goes by the time zone in their settings,
// so the phone, the server and the reminder emails always agree on when a day starts.
import { session } from './api'

export const phoneZone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
export const myZone = () => session.user?.timezone || phoneZone

const formats = {} // making one is slow, and a chat needs the day of every message
function format(zone) {
  if (!formats[zone]) {
    const o = { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }
    try {
      formats[zone] = new Intl.DateTimeFormat('en-GB', { ...o, timeZone: zone })
    } catch {
      formats[zone] = new Intl.DateTimeFormat('en-GB', o) // a zone this browser doesn't know
    }
  }
  return formats[zone]
}
const parts = (at, zone) => Object.fromEntries(format(zone).formatToParts(at).map((p) => [p.type, p.value]))
export function dayOf(at, zone = myZone()) {
  const p = parts(at, zone)
  return `${p.year}-${p.month}-${p.day}`
}
export const todayYmd = () => dayOf(new Date())
export const hourNow = () => Number(parts(new Date(), myZone()).hour)

// Zones can have two names (Asia/Calcutta, Asia/Kolkata), so compare the clocks: now, in winter and in summer
export function sameClock(a, b) {
  const y = new Date().getUTCFullYear()
  return [new Date(), new Date(Date.UTC(y, 0, 15)), new Date(Date.UTC(y, 6, 15))].every(
    (t) => JSON.stringify(parts(t, a)) === JSON.stringify(parts(t, b))
  )
}
export const zoneCity = (z) => z.split('/').pop().replace(/_/g, ' ')

function say(at, options) {
  try {
    return at.toLocaleString(undefined, { ...options, timeZone: myZone() })
  } catch {
    return at.toLocaleString(undefined, options)
  }
}
export const clockTime = (at) => say(at, { hour: 'numeric', minute: '2-digit' })
export const shortDate = (at) => say(at, { day: 'numeric', month: 'short' })

// "Keep" is remembered for this pair of zones, so people are asked once per trip
const KEPT = 'squad-zone-kept'
const pair = () => `${myZone()}|${phoneZone}`
export const keepZone = () => localStorage.setItem(KEPT, pair())
export const shouldAskZone = () => !sameClock(myZone(), phoneZone) && localStorage.getItem(KEPT) !== pair()
