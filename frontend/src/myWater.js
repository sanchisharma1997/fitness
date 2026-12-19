// "My glasses" store: shared by every screen, so a tap on Today or inside
// any group updates the same numbers everywhere.
import { reactive } from 'vue'
import { api, session } from './api'
import { bloop, unbloop, chime, cheer } from './fun'

export const mine = reactive({
  byDay: {}, // "2026-12-19" -> { glasses, teas }
  loaded: false,
  saved: 0, // bumps when a glass has reached the server, so streaks can be read again
  celebrate: 0, // bumps each time you hit your goal (screens can watch it)
  message: '',
})

export async function loadMine(start) {
  const res = await api('/me/week' + (start ? `?start=${start}` : ''))
  for (const i of res.intake) if (!pending[i.day]) mine.byDay[i.day] = { glasses: i.glasses, teas: i.teas }
  mine.loaded = true
  return res
}

export const entryFor = (day) => mine.byDay[day] || { glasses: 0, teas: 0 }

const timers = {}
const pending = {}
const inflight = {}

export function sip(day, delta, tea = false) {
  const target = session.user?.daily_target || 10
  const cur = entryFor(day)
  const glasses = Math.max(0, Math.min(40, cur.glasses + delta))
  if (glasses === cur.glasses) return
  const teas = Math.max(0, Math.min(cur.teas + (tea ? delta : 0), glasses))
  mine.byDay[day] = { glasses, teas }
  if (delta > 0) {
    if (cur.glasses < target && glasses >= target) {
      chime()
      mine.celebrate++
      mine.message = cheer(session.user?.name || 'you') + ' Gold star earned.'
    } else bloop(glasses)
  } else unbloop()
  pending[day] = true
  clearTimeout(timers[day])
  timers[day] = setTimeout(() => save(day), 450) // wait for a pause in tapping, then save once
}

async function save(day) {
  if (inflight[day]) {
    inflight[day] = 'again'
    return
  }
  inflight[day] = true
  const body = { ...entryFor(day) }
  try {
    await api(`/me/intake/${day}`, { method: 'PUT', body })
    mine.saved++
  } catch (e) {
    mine.message = e.message
  } finally {
    const again = inflight[day] === 'again'
    delete inflight[day]
    if (again) save(day)
    else delete pending[day]
  }
}

export const isSaving = () => Object.keys(pending).length > 0
