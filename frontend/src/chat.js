// Small helpers shared by the chat screens.
import { parseYmd } from './api'
import { clockTime, dayOf, todayYmd } from './clock'

// The keys are the words the server stores (REACTIONS in backend/app/rooms.py).
export const REACTIONS = { heart: '❤️', up: '👍', laugh: '😂', strong: '💪', fire: '🔥', splash: '💧' }

export const clock = (iso) => clockTime(new Date(iso))

// The day a message was sent, by the reader's own time zone
const dayIn = (iso) => parseYmd(dayOf(new Date(iso)))
const daysAgo = (d) => Math.round((parseYmd(todayYmd()) - d) / 86400000)

export function dayLabel(iso) {
  const d = dayIn(iso)
  const n = daysAgo(d)
  if (n <= 0) return 'Today'
  if (n === 1) return 'Yesterday'
  if (n < 7) return d.toLocaleDateString(undefined, { weekday: 'long' })
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'long', ...(d.getFullYear() === parseYmd(todayYmd()).getFullYear() ? {} : { year: 'numeric' }) })
}

// For the list of chats: a time today, then "Yesterday", a weekday or a date.
export function when(iso) {
  const d = dayIn(iso)
  const n = daysAgo(d)
  if (n <= 0) return clock(iso)
  if (n === 1) return 'Yesterday'
  return d.toLocaleDateString(undefined, n < 7 ? { weekday: 'short' } : { day: 'numeric', month: 'short' })
}

// Splits text so web addresses can be shown as links: [{ text, href? }]
export function pieces(text) {
  return text.split(/(https?:\/\/[^\s<>"']+[^\s<>"'.,!?;:)\]])/g).filter(Boolean)
    .map((t) => (/^https?:\/\//.test(t) ? { text: t, href: t } : { text: t }))
}

// One to three emoji and nothing else: show them big.
export const onlyEmoji = (text) => text.length < 24 && /^(\p{Extended_Pictographic}[\u{1F3FB}-\u{1F3FF}\uFE0F]*(\u200D\p{Extended_Pictographic}[\u{1F3FB}-\u{1F3FF}\uFE0F]*)*\s*){1,3}$/u.test(text)
