// Helpers for "who's here / who's typing" in chats.
import { watch } from 'vue'
import { session } from './api'

// Returns a function: am I typing right now? (text in the box, changed in the last 4 seconds)
export function typingTracker(textRef, onStart) {
  let last = 0
  watch(textRef, (v) => {
    const was = last && Date.now() - last < 4000
    last = v.trim() ? Date.now() : 0
    if (last && !was && onStart) onStart()
  })
  return () => Boolean(last && Date.now() - last < 4000)
}

// Tell the server I closed the chat, even while the page is going away.
export function leaveRoom(path) {
  fetch('/api' + path, { method: 'DELETE', keepalive: true, headers: { Authorization: 'Bearer ' + session.token } }).catch(() => {})
}
