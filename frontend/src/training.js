// Shared by the Train page, the Health page and Today: the workout library and how a workout reads.
import { computed, reactive } from 'vue'
import { api, session } from './api'

export const training = reactive({ data: null, owner: null })

export async function loadTraining() {
  if (training.owner !== session.token) Object.assign(training, { data: null, owner: session.token }) // someone else signed in
  training.data = await api('/me/train')
}

export const kinds = computed(() =>
  Object.fromEntries((training.data?.library || []).flatMap((g) => g.kinds.map((k) => [k.key, { ...k, emoji: g.emoji }]))))

export const EFFORTS = [
  { v: 3, t: 'Easy', e: '😌', hint: 'I could sing' },
  { v: 5, t: 'Steady', e: '🙂', hint: 'I could chat' },
  { v: 7, t: 'Hard', e: '😤', hint: 'A few words' },
  { v: 9, t: 'All out', e: '🥵', hint: "Couldn't talk" },
]
export const effortOf = (n) => EFFORTS.find((x) => n <= x.v) || EFFORTS[3]

export const time = (m) => (m >= 60 ? `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ''}` : `${m} min`)
const clock = (s) => (s % 60 ? (s > 60 ? `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}` : `${s} s`) : `${s / 60} min`)

export function pace(kind, minutes, km) {
  if (!minutes || !(km > 0)) return ''
  if (['cycle', 'spin'].includes(kind)) return `${(km / (minutes / 60)).toFixed(1)} km/h`
  const [part, unit] = kind === 'swim' ? [10, '100 m'] : kind === 'rowing' ? [2, '500 m'] : [1, 'km']
  const s = Math.round((minutes * 60) / km / part)
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')} /${unit}`
}

// "5 km · 5:30 /km · 6 × 1 min"
export function details(w) {
  const out = (w.exercises || []).map((e) => `${e.name} ${e.sets}×${e.reps}${e.kg ? ` at ${e.kg} kg` : ''}`)
  if (w.distance_km) out.push(`${w.distance_km} km`, pace(w.kind, w.minutes, w.distance_km))
  if (w.intervals) out.push(`${w.intervals.repeats} × ${clock(w.intervals.work_s)}${w.intervals.rest_s ? `, ${clock(w.intervals.rest_s)} rest` : ''}`)
  if (w.count) out.push(`${w.count.toLocaleString()} ${(w.count_label || '').toLowerCase()}`)
  return out.filter(Boolean).join(' · ')
}
