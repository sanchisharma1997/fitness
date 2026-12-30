// A run, walk or ride measured with the phone's GPS. Only the distance and the time are kept: the places you pass
// are used to add up the distance and then forgotten. They're never saved and never sent anywhere.
//
// The phone only gives the app its position while the app is on the screen, so the screen is kept awake.
import { reactive } from 'vue'

export const SPORTS = {
  run: { name: 'Run', icon: 'mdi-run', most: 12 }, // most: metres a second. Anything quicker is a GPS jump.
  walk: { name: 'Walk', icon: 'mdi-walk', most: 5 },
  cycle: { name: 'Ride', icon: 'mdi-bike', most: 28 },
  hiking: { name: 'Hike', icon: 'mdi-hiking', most: 5 },
}
const GOOD = 35 // metres: a less exact position isn't used
const KEY = 'fs-gps-run'
const TOO_OLD = 6 * 3600 * 1000

const R = 6371000
const rad = (d) => (d * Math.PI) / 180
export function metresBetween(a, b) {
  const x = Math.sin(rad(b.lat - a.lat) / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(rad(b.lon - a.lon) / 2) ** 2
  return 2 * R * Math.asin(Math.sqrt(x))
}

// Adds up a distance from positions. Standing still makes GPS wander, so small moves wait until they're real.
export class Distance {
  constructor(most) {
    this.most = most
    this.metres = 0
    this.at = null
    this.jumps = 0
  }
  lift() { this.at = null } // after a pause: don't count the way to the new spot
  add({ lat, lon, accuracy, speed, time }) {
    if (!(accuracy <= GOOD)) return false
    const p = { lat, lon, accuracy, time }
    if (!this.at) {
      this.at = p
      return true
    }
    const m = metresBetween(this.at, p)
    // The phone says you're standing still. Some phones always say so, so a clear move still counts.
    if (speed !== null && speed !== undefined && speed < 0.4 && m < Math.max(25, accuracy * 3)) return true
    const s = (time - this.at.time) / 1000
    if (s <= 0) return true
    if (m / s > this.most) {
      if (++this.jumps >= 5) { // it keeps saying so: the old position was the wrong one
        this.at = p
        this.jumps = 0
      }
      return true
    }
    this.jumps = 0
    if (m < Math.max(8, ((accuracy + this.at.accuracy) / 2) * 1.5)) return true // may only be wobble
    this.metres += m
    this.at = p
    return true
  }
}

export const track = reactive({ state: 'idle', sport: 'run', metres: 0, ms: 0, signal: 'waiting', error: '', gap: false }) // idle | on | paused | done
let distance = null
let watchId = null
let ticker = null
let awake = null
let since = 0 // when the clock last started
let before = 0 // time on the clock before that
let startedAt = 0
let hiddenAt = 0
let lastFix = 0

const clock = () => before + (track.state === 'on' ? Date.now() - since : 0)
const keep = () => localStorage.setItem(KEY, JSON.stringify({ sport: track.sport, metres: Math.round(distance.metres), ms: clock(), startedAt, at: Date.now() })) // no places in here

async function stayAwake() {
  try {
    awake = await navigator.wakeLock?.request('screen')
  } catch { /* the screen may switch off: the time still counts */ }
}
function seen() {
  if (document.visibilityState === 'hidden') {
    hiddenAt = Date.now()
    return
  }
  if (track.state === 'on') {
    stayAwake() // the phone drops it when the app leaves the screen
    if (hiddenAt && Date.now() - hiddenAt > 15000) track.gap = true
  }
}

function listen() {
  watchId = navigator.geolocation.watchPosition(({ coords, timestamp }) => {
    const ok = distance.add({ lat: coords.latitude, lon: coords.longitude, accuracy: coords.accuracy, speed: coords.speed, time: timestamp })
    if (ok) lastFix = Date.now()
    track.signal = ok ? 'good' : 'weak'
    track.error = ''
    track.metres = distance.metres
  }, (e) => {
    if (e.code !== 1) return void (track.signal = 'weak')
    halt()
    if (!track.metres) reset()
    else track.state = 'paused'
    track.error = 'Location is off for this app. Allow it in your phone\'s settings ("while using the app", and precise), then try again. In the phone app, also check you have the newest version.'
  }, { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 })
  ticker = setInterval(() => {
    track.ms = clock()
    if (Date.now() - lastFix > 20000) track.signal = 'weak'
    keep()
  }, 1000)
  stayAwake()
}
function halt() {
  if (watchId !== null) navigator.geolocation.clearWatch(watchId)
  watchId = null
  clearInterval(ticker)
  awake?.release?.().catch?.(() => {})
  awake = null
}

export const canTrack = 'geolocation' in navigator

export function begin(sport) {
  halt()
  distance = new Distance(SPORTS[sport].most)
  Object.assign(track, { state: 'on', sport, metres: 0, ms: 0, signal: 'waiting', error: '', gap: false })
  before = 0
  since = startedAt = lastFix = Date.now()
  document.addEventListener('visibilitychange', seen)
  listen()
}
export function pause() {
  before = clock()
  track.state = 'paused'
  track.ms = before
  halt()
  keep()
}
export function carryOn() {
  distance.lift()
  since = lastFix = Date.now()
  track.state = 'on'
  track.signal = 'waiting'
  listen()
}
export function finish() {
  if (track.state === 'on') pause()
  track.state = 'done'
}
export function reset() {
  halt()
  document.removeEventListener('visibilitychange', seen)
  localStorage.removeItem(KEY)
  Object.assign(track, { state: 'idle', metres: 0, ms: 0, signal: 'waiting', error: '', gap: false })
}

// The app was closed in the middle of a run: offer it again, paused where it stopped.
export function pickUp() {
  if (track.state !== 'idle') return
  try {
    const old = JSON.parse(localStorage.getItem(KEY))
    if (!old || !SPORTS[old.sport] || Date.now() - old.at > TOO_OLD) return localStorage.removeItem(KEY)
    distance = new Distance(SPORTS[old.sport].most)
    distance.metres = old.metres
    before = old.ms
    startedAt = old.startedAt
    document.addEventListener('visibilitychange', seen)
    Object.assign(track, { state: 'paused', sport: old.sport, metres: old.metres, ms: old.ms })
  } catch {
    localStorage.removeItem(KEY)
  }
}
export const startTime = () => new Date(startedAt)
