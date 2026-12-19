// Little bits of joy: a water "bloop", a happy chime and a phone buzz.
import { ref } from 'vue'

const KEY = 'splash-squad-sound' // the app's first name; changing it would forget people's choice
export const soundOn = ref(localStorage.getItem(KEY) !== 'off')
export function toggleSound() {
  soundOn.value = !soundOn.value
  localStorage.setItem(KEY, soundOn.value ? 'on' : 'off')
}

let ctx
function audio() {
  if (!ctx) {
    const AC = window.AudioContext || window.webkitAudioContext
    if (!AC) return null
    ctx = new AC()
  }
  if (ctx.state === 'suspended') ctx.resume()
  return ctx
}

function tone(freqFrom, freqTo, start, dur, type = 'sine', vol = 0.25) {
  const a = audio()
  if (!a) return
  const o = a.createOscillator()
  const g = a.createGain()
  const t = a.currentTime + start
  o.type = type
  o.frequency.setValueAtTime(freqFrom, t)
  o.frequency.exponentialRampToValueAtTime(freqTo, t + dur)
  g.gain.setValueAtTime(0.0001, t)
  g.gain.exponentialRampToValueAtTime(vol, t + 0.02)
  g.gain.exponentialRampToValueAtTime(0.0001, t + dur)
  o.connect(g).connect(a.destination)
  o.start(t)
  o.stop(t + dur + 0.05)
}

export function bloop(level = 0) {
  if (soundOn.value) {
    const base = 300 + level * 40 // pitch rises as the glass fills
    tone(base, base * 2.4, 0, 0.14)
  }
  navigator.vibrate?.(12)
}

export function unbloop() {
  if (soundOn.value) tone(500, 200, 0, 0.16, 'triangle', 0.15)
}

export function chime() {
  if (soundOn.value) {
    ;[523, 659, 784, 1047].forEach((f, i) => tone(f, f, i * 0.09, 0.25, 'triangle', 0.18))
  }
  navigator.vibrate?.([30, 40, 60])
}

const CHEERS = ['Goal smashed', 'Hydration hero', 'Glass act', 'Making waves', 'Totally tidal', 'Splash-tastic', 'Happy wiggle']
export const cheer = (name) => `${CHEERS[Math.floor(Math.random() * CHEERS.length)]}, ${name}!`
