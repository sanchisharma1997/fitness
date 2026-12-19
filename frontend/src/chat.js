// Small helpers shared by the chat screens.

// The keys are the words the server stores (REACTIONS in backend/app/rooms.py).
export const REACTIONS = { heart: '❤️', up: '👍', laugh: '😂', strong: '💪', fire: '🔥', splash: '💧' }

export const clock = (iso) => new Date(iso).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })

const daysAgo = (d) => Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 86400000)

export function dayLabel(iso) {
  const d = new Date(iso)
  const n = daysAgo(d)
  if (n <= 0) return 'Today'
  if (n === 1) return 'Yesterday'
  if (n < 7) return d.toLocaleDateString(undefined, { weekday: 'long' })
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'long', ...(d.getFullYear() === new Date().getFullYear() ? {} : { year: 'numeric' }) })
}

// For the list of chats: a time today, then "Yesterday", a weekday or a date.
export function when(iso) {
  const n = daysAgo(new Date(iso))
  if (n <= 0) return clock(iso)
  if (n === 1) return 'Yesterday'
  return new Date(iso).toLocaleDateString(undefined, n < 7 ? { weekday: 'short' } : { day: 'numeric', month: 'short' })
}

// Splits text so web addresses can be shown as links: [{ text, href? }]
export function pieces(text) {
  return text.split(/(https?:\/\/[^\s<>"']+[^\s<>"'.,!?;:)\]])/g).filter(Boolean)
    .map((t) => (/^https?:\/\//.test(t) ? { text: t, href: t } : { text: t }))
}

// One to three emoji and nothing else: show them big.
export const onlyEmoji = (text) => text.length < 24 && /^(\p{Extended_Pictographic}[\u{1F3FB}-\u{1F3FF}\uFE0F]*(\u200D\p{Extended_Pictographic}[\u{1F3FB}-\u{1F3FF}\uFE0F]*)*\s*){1,3}$/u.test(text)
