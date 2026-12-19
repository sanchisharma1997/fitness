<script setup>
// An open chat, for groups and for two people: messages, ticks, replies, reactions and the typing box.
// The page around it adds its own header and extras through slots.
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api, session } from '../api'
import { REACTIONS, clock, dayLabel, onlyEmoji, pieces } from '../chat'
import { dayOf } from '../clock'
import { bloop } from '../fun'
import { leaveRoom, typingTracker } from '../presence'
import PeopleHere from './PeopleHere.vue'

const props = defineProps({
  base: { type: String, required: true }, // '/groups/3/chat' or '/dm/5'
  leave: { type: String, required: true }, // where to say "I closed the chat"
  back: { type: String, default: '/messages' },
  group: Boolean,
  canDelete: { type: Function, default: () => false }, // someone else's message
  canSend: { type: Boolean, default: true },
  placeholder: { type: String, default: 'Message…' },
  coachTyping: Boolean,
})
const emit = defineEmits(['data', 'arrived', 'sent'])
const router = useRouter()
const myId = computed(() => session.user?.id)

const messages = ref([])
const ready = ref(false)
const error = ref('')
const here = ref([])
const readers = ref([])
const more = ref(false) // there are older ones
const loadingOlder = ref(false)
const newFrom = ref(null) // where "new messages" starts
const photos = reactive({}) // message id -> picture address
const viewing = ref(null)
const picked = ref(null) // the message whose menu is open
const reply = ref(null)
const missed = ref(0) // arrived while reading further up
const stuck = ref(true) // at the bottom, so follow new messages
const listEl = ref(null)
const innerEl = ref(null)
const box = ref(null)
const touchScreen = matchMedia('(pointer: coarse)').matches

const DRAFT = 'chat-draft:' + props.base
const text = ref(sessionStorage.getItem(DRAFT) || '')
watch(text, (v) => (v ? sessionStorage.setItem(DRAFT, v) : sessionStorage.removeItem(DRAFT)))
const isTyping = typingTracker(text, () => refresh())

const sentOnes = computed(() => messages.value.filter((m) => m.id))
const lastId = computed(() => sentOnes.value.reduce((top, m) => Math.max(top, m.id), 0))

// ---------- getting messages ----------

let localKey = 0
function add(list, { arriving = true } = {}) {
  const known = new Set(sentOnes.value.map((m) => m.id))
  const fresh = []
  for (const m of list) {
    if (known.has(m.id)) continue
    // my own message can come back before "send" has answered: it's the same one
    const waiting = m.user_id === myId.value && messages.value.find((x) => x.status === 'sending' && x.text === m.text && x.has_photo === !!m.has_photo)
    if (waiting) Object.assign(waiting, m, { status: null })
    else fresh.push({ reactions: [], ...m, key: 'm' + m.id, pop: arriving && ready.value })
  }
  if (!fresh.length) return []
  messages.value.push(...fresh)
  messages.value.sort((a, b) => (a.id || Infinity) - (b.id || Infinity) || 0)
  fresh.forEach(loadPhoto)
  return fresh
}

function take(r, after = 0) {
  here.value = r.here || []
  readers.value = r.readers
  const fresh = add(r.messages)
  const ids = new Set(r.ids)
  const first = r.whole ? 0 : r.ids[0]
  // gone from the server: someone deleted it
  messages.value = messages.value.filter((m) => !m.id || m.id < first || m.id > Math.max(after, r.ids.at(-1) || 0) || ids.has(m.id) || r.messages.some((x) => x.id === m.id))
  for (const m of sentOnes.value) {
    if (ids.has(m.id) || r.reactions[m.id]) m.reactions = r.reactions[m.id] || []
    if (r.hidden?.includes(m.id) && m.kind !== 'hidden') Object.assign(m, { kind: 'hidden', text: '🚩 Reported. Waiting for the group owner to check it.', quote: null, has_photo: false, reported: true })
  }
  emit('data', r)
  return fresh
}

let busy = false
async function refresh() {
  if (busy || !ready.value || document.visibilityState !== 'visible') return
  busy = true
  const after = lastId.value
  try {
    const r = await api(`${props.base}?after=${after}&typing=${isTyping()}`)
    const fresh = take(r, after)
    const others = fresh.filter((m) => m.user_id !== myId.value)
    if (others.length) {
      bloop(1)
      if (!stuck.value) missed.value += others.length
    }
    if (fresh.length) emit('arrived', fresh)
    const have = new Set(sentOnes.value.map((m) => m.id))
    const oldest = sentOnes.value[0]?.id || 0
    if (r.ids.some((id) => id > oldest && !have.has(id))) take(await api(props.base)) // one slipped through: fetch the page again
  } catch { /* try again next time */ } finally {
    busy = false
  }
}

async function older() {
  if (loadingOlder.value || !more.value || !ready.value) return
  loadingOlder.value = true
  try {
    const r = await api(`${props.base}?before=${sentOnes.value[0].id}`)
    const el = listEl.value
    const fromEnd = el.scrollHeight - el.scrollTop
    add(r.messages, { arriving: false }).forEach((m) => { m.pop = false })
    for (const m of sentOnes.value) if (r.reactions[m.id]) m.reactions = r.reactions[m.id]
    more.value = r.more
    await nextTick()
    el.scrollTop = el.scrollHeight - fromEnd // stay on the message they were reading
  } catch { /* scrolling up again retries */ } finally {
    loadingOlder.value = false
  }
}

async function loadPhoto(m) {
  if (!m.has_photo || photos[m.id]) return
  photos[m.id] = 'loading'
  try {
    const res = await fetch('/api/chat/photo/' + m.id, { headers: { Authorization: 'Bearer ' + session.token } })
    photos[m.id] = res.ok ? URL.createObjectURL(await res.blob()) : 'gone'
  } catch {
    photos[m.id] = 'gone'
  }
}
const shown = (m) => photos[m.id || m.key] && !['loading', 'gone'].includes(photos[m.id || m.key]) && photos[m.id || m.key]

// ---------- the list ----------

const rows = computed(() => {
  const out = []
  let prev = null
  for (const m of messages.value) {
    const newDay = !prev || dayOf(new Date(prev.at)) !== dayOf(new Date(m.at))
    if (newDay) out.push({ key: 'd' + m.key, day: dayLabel(m.at) })
    const newLine = m.id && m.id === newFrom.value
    if (newLine) out.push({ key: 'new', fresh: true })
    const together = prev && !newDay && !newLine && prev.user_id === m.user_id && prev.kind !== 'cheer' && m.kind !== 'cheer' && new Date(m.at) - new Date(prev.at) < 300000
    if (together) out.at(-1).last = false
    out.push({ key: m.key, m, mine: m.user_id === myId.value, first: !together, last: true })
    prev = m
  }
  return out
})

function tick(m) {
  if (m.status) return m.status
  if (!readers.value.length) return 'sent'
  if (readers.value.every((r) => r.read >= m.id)) return 'read'
  return readers.value.every((r) => r.got >= m.id) ? 'got' : 'sent'
}
const TICKS = {
  sending: ['mdi-clock-outline', 'Sending'], failed: ['mdi-alert-circle', 'Not sent'], sent: ['mdi-check', 'Sent'],
  got: ['mdi-check-all', 'Delivered'], read: ['mdi-check-all', 'Read'],
}
const readBy = (m) => readers.value.filter((r) => r.read >= m.id).map((r) => r.name)
const who = (id, name) => (id === myId.value ? 'You' : name)

function onScroll() {
  const el = listEl.value
  stuck.value = el.scrollHeight - el.scrollTop - el.clientHeight < 80
  if (stuck.value) missed.value = 0
  if (el.scrollTop < 200) older()
}
function toBottom() {
  stuck.value = true
  missed.value = 0
  nextTick(() => { if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight })
}
function goTo(id) {
  const el = innerEl.value.querySelector(`[data-id="${id}"]`)
  if (!el) return
  el.scrollIntoView({ block: 'center', behavior: 'smooth' })
  el.classList.add('flash')
  setTimeout(() => el.classList.remove('flash'), 1400)
}

// ---------- sending ----------

// Shows the message at once; `post` does the real sending and can be tried again.
async function deliver(m, post) {
  m.status = 'sending'
  error.value = ''
  try {
    const r = await post()
    if (m.has_photo && photos[m.key]) photos[r.id] = photos[m.key]
    if (sentOnes.value.some((x) => x !== m && x.id === r.id)) messages.value = messages.value.filter((x) => x !== m)
    else Object.assign(m, r, { status: null })
    emit('sent', r)
  } catch (e) {
    m.status = 'failed'
    m.retry = () => deliver(m, post)
    error.value = e.message
  }
}
function queue(extra) {
  messages.value.push({
    id: null, key: 'l' + ++localKey, user_id: myId.value, kind: 'text', text: '', at: new Date().toISOString(), has_photo: false, reactions: [], pop: true,
    quote: reply.value && { id: reply.value.id, user_id: reply.value.user_id, name: reply.value.name, text: reply.value.text, photo: reply.value.has_photo },
    status: 'sending', ...extra,
  })
  toBottom()
  return messages.value.at(-1)
}
function send() {
  const t = text.value.trim()
  if (!t) return
  const m = queue({ text: t })
  const body = { text: t, reply_to: reply.value?.id || null }
  text.value = ''
  reply.value = null
  deliver(m, () => api(props.base, { method: 'POST', body }))
}
function sendPhoto(dataUrl) {
  const caption = text.value.trim()
  const m = queue({ kind: 'photo', text: caption, has_photo: true })
  photos[m.key] = dataUrl
  const body = { image: dataUrl.split(',')[1], media_type: 'image/jpeg', caption: caption || null, reply_to: reply.value?.id || null }
  text.value = ''
  reply.value = null
  deliver(m, () => api(props.base + '/photo', { method: 'POST', body }))
}
function enter(e) {
  if (touchScreen || e.isComposing) return // on phones, Enter starts a new line
  e.preventDefault()
  send()
}

// ---------- one message ----------

function open(m, e) {
  if (e?.target.closest('a, button, img') || String(getSelection())) return
  if (m.status === 'failed') return m.retry()
  if (m.id) picked.value = m
}
function startReply(m) {
  picked.value = null
  viewing.value = null
  reply.value = m
  nextTick(() => box.value?.focus())
}
async function react(m, key) {
  picked.value = null
  const mine = m.reactions.find((r) => r.mine)?.key
  try {
    m.reactions = await api(`${props.base}/${m.id}/reaction`, { method: 'PUT', body: { emoji: key === mine ? null : key } })
  } catch (e) {
    error.value = e.message
  }
}
async function copy(m) {
  picked.value = null
  await navigator.clipboard.writeText(m.text).catch(() => (error.value = "Couldn't copy that. Try selecting the text."))
}
async function remove(m) {
  picked.value = null
  try {
    if (m.id) await api(`${props.base}/${m.id}`, { method: 'DELETE' })
    messages.value = messages.value.filter((x) => x !== m && x.key !== m.key)
  } catch (e) {
    error.value = e.message
  }
}

// swipe a message to the right to answer it
const swipe = reactive({ key: null, x: 0 })
let from = null
function swipeStart(e, m) {
  const t = e.touches[0]
  from = m.id && m.kind !== 'hidden' && t.clientX > 30 ? { x: t.clientX, y: t.clientY, m } : null
}
function swipeMove(e) {
  if (!from) return
  const dx = e.touches[0].clientX - from.x
  const dy = Math.abs(e.touches[0].clientY - from.y)
  if (swipe.key === null && (dy > 12 || dx < -8)) return (from = null) // scrolling, not swiping
  if (dx > 14) Object.assign(swipe, { key: from.m.key, x: Math.min(dx - 14, 72) })
}
function swipeEnd() {
  if (from && swipe.x > 50) {
    navigator.vibrate?.(10)
    startReply(from.m)
  }
  from = null
  Object.assign(swipe, { key: null, x: 0 })
}

// ---------- fitting the screen, also when the keyboard is open ----------

const fit = ref({})
function measure() {
  const v = window.visualViewport
  if (v && v.scale < 1.05) fit.value = { top: v.offsetTop + 'px', height: v.height + 'px' }
}

let poll
let watcher
const wake = () => document.visibilityState === 'visible' && refresh()
onMounted(async () => {
  document.documentElement.classList.add('in-chat') // only the messages scroll, not the page
  measure()
  window.visualViewport?.addEventListener('resize', measure)
  window.visualViewport?.addEventListener('scroll', measure)
  document.addEventListener('visibilitychange', wake)
  try {
    const r = await api(props.base)
    take(r)
    more.value = r.more
    newFrom.value = r.messages.find((m) => m.id > r.read_to && m.user_id !== myId.value && m.kind !== 'cheer')?.id || null
    ready.value = true
    await nextTick()
    const line = innerEl.value?.querySelector('.newline')
    if (line) {
      line.scrollIntoView({ block: 'center' })
      onScroll()
    } else toBottom()
    // photos, new messages and the keyboard change the height: stay at the bottom if we were there
    watcher = new ResizeObserver(() => { if (stuck.value && listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight })
    watcher.observe(innerEl.value)
    watcher.observe(listEl.value)
    poll = setInterval(refresh, 3000)
  } catch (e) {
    error.value = e.message
    ready.value = true
  }
})
onBeforeUnmount(() => {
  document.documentElement.classList.remove('in-chat')
  clearInterval(poll)
  watcher?.disconnect()
  window.visualViewport?.removeEventListener('resize', measure)
  window.visualViewport?.removeEventListener('scroll', measure)
  document.removeEventListener('visibilitychange', wake)
  leaveRoom(props.leave)
  Object.values(photos).forEach((u) => u.startsWith('blob:') && URL.revokeObjectURL(u))
})
const goBack = () => (window.history.state?.back ? router.back() : router.push(props.back))
defineExpose({ add, sendPhoto, toBottom, fail: (message) => (error.value = message) })
</script>

<template>
  <div class="room" :style="fit">
    <header class="head">
      <div class="narrow d-flex align-center ga-2 px-2 py-2">
        <v-btn icon="mdi-arrow-left" variant="text" aria-label="Back" @click="goBack" />
        <slot name="head" :here="here" />
      </div>
    </header>
    <slot name="strip" />

    <div class="middle">
      <div ref="listEl" class="list" @scroll.passive="onScroll">
        <div ref="innerEl" class="narrow inner">
          <div v-if="!ready || loadingOlder" class="text-center pa-4"><v-progress-circular indeterminate color="primary" size="28" aria-label="Loading messages" /></div>
          <slot v-if="ready && !messages.length" name="empty" />

          <template v-for="r in rows" :key="r.key">
            <div v-if="r.day" class="day"><span>{{ r.day }}</span></div>
            <div v-else-if="r.fresh" class="newline"><span>New messages</span></div>
            <div v-else class="msg" :class="[r.m.kind, { mine: r.mine, coach: !r.m.user_id, first: r.first, pop: r.m.pop }]" :data-id="r.m.id"
              @touchstart.passive="swipeStart($event, r.m)" @touchmove.passive="swipeMove" @touchend="swipeEnd" @touchcancel="swipeEnd">
              <v-icon v-if="swipe.key === r.m.key" icon="mdi-reply" class="hint" :style="{ opacity: swipe.x / 60 }" />
              <div v-if="group && !r.mine" class="ava">
                <v-avatar v-if="r.last" size="30" :color="r.m.color">
                  <v-img v-if="r.m.picture" :src="r.m.picture" referrerpolicy="no-referrer" alt="" />
                  <span v-else-if="!r.m.user_id">{{ r.m.kind === 'cheer' ? '🏆' : '💧' }}</span>
                  <span v-else class="text-white font-weight-bold">{{ r.m.name[0]?.toUpperCase() }}</span>
                </v-avatar>
              </div>
              <div class="side" :style="swipe.key === r.m.key ? { transform: `translateX(${swipe.x}px)` } : null">
                <div class="line">
                  <div class="bubble" :class="{ flagged: r.m.reported, tail: r.last, big: r.m.text && !r.m.has_photo && !r.m.quote && onlyEmoji(r.m.text), failed: r.m.status === 'failed' }" @click="open(r.m, $event)">
                    <div v-if="group && !r.mine && r.first" class="who" :style="{ '--who': r.m.color }">{{ r.m.name }}<span v-if="r.m.kind === 'nudge'"> · daily nudge</span></div>
                    <button v-if="r.m.quote" type="button" class="quote" @click="goTo(r.m.quote.id)">
                      <b>{{ who(r.m.quote.user_id, r.m.quote.name) }}</b>
                      <span>{{ r.m.quote.photo ? '📷 ' : '' }}{{ r.m.quote.text || 'Photo' }}</span>
                    </button>
                    <template v-if="r.m.has_photo">
                      <img v-if="shown(r.m)" :src="shown(r.m)" :alt="`Photo from ${who(r.m.user_id, r.m.name)}`" class="pic" :class="{ dim: r.m.status }" @click="viewing = r.m" />
                      <div v-else class="pic none"><v-progress-circular v-if="photos[r.m.id] !== 'gone'" indeterminate size="24" /><span v-else>Photo not available</span></div>
                    </template>
                    <div v-if="r.m.text" class="body"><template v-for="(p, i) in r.m.user_id ? pieces(r.m.text) : [{ text: r.m.text }]" :key="i"><a v-if="p.href" :href="p.href" target="_blank" rel="noopener noreferrer nofollow">{{ p.text }}</a><template v-else>{{ p.text }}</template></template></div>
                    <div class="meta">
                      <span v-if="r.m.status === 'failed'">Not sent. Tap to try again.</span>
                      <template v-else>{{ clock(r.m.at) }}</template>
                      <v-icon v-if="r.mine" :icon="TICKS[tick(r.m)][0]" size="15" :class="['tick', tick(r.m)]" role="img" :aria-label="TICKS[tick(r.m)][1]" :title="TICKS[tick(r.m)][1]" />
                    </div>
                  </div>
                  <button v-if="r.m.id" type="button" class="dots" aria-label="Message options" @click.stop="picked = r.m"><v-icon icon="mdi-dots-horizontal" size="18" /></button>
                </div>
                <div v-if="r.m.reactions.length" class="reacts">
                  <button v-for="x in r.m.reactions" :key="x.key" type="button" :class="{ on: x.mine }" :title="x.who.join(', ')" :aria-label="`${REACTIONS[x.key]} from ${x.who.join(', ')}`" @click="react(r.m, x.key)">{{ REACTIONS[x.key] }}<b v-if="x.who.length > 1">{{ x.who.length }}</b></button>
                </div>
              </div>
            </div>
          </template>

          <div v-if="coachTyping" class="msg coach first">
            <div class="ava"><v-avatar size="30" color="accent">💧</v-avatar></div>
            <div class="bubble typing" role="status" aria-label="Coach Splash is typing"><span /><span /><span /></div>
          </div>
          <div v-if="here.length" class="room-for-faces"></div>
        </div>
      </div>
      <Transition name="rise">
        <button v-if="!stuck && ready" type="button" class="down" :aria-label="missed ? `${missed} new, go to the latest` : 'Go to the latest message'" @click="toBottom">
          <b v-if="missed">{{ missed }}</b><v-icon icon="mdi-chevron-down" size="28" />
        </button>
      </Transition>
    </div>

    <footer class="foot">
      <PeopleHere :here="here" />
      <div class="narrow px-3 py-2">
        <v-alert v-if="error" type="error" variant="tonal" density="compact" rounded="lg" class="mb-2" closable @click:close="error = ''">{{ error }}</v-alert>
        <slot v-if="!canSend" name="closed" />
        <form v-else @submit.prevent="send">
          <Transition name="rise">
            <div v-if="reply" class="answering">
              <v-icon icon="mdi-reply" color="secondary" />
              <div><b>{{ reply.user_id === myId ? 'Replying to yourself' : `Replying to ${reply.name}` }}</b><span>{{ reply.has_photo ? '📷 ' : '' }}{{ reply.text || 'Photo' }}</span></div>
              <v-btn icon="mdi-close" variant="text" size="small" aria-label="Don't reply" @click="reply = null" />
            </div>
          </Transition>
          <div class="d-flex ga-2 align-end">
            <slot name="tools" />
            <v-textarea ref="box" v-model="text" :placeholder="placeholder" aria-label="Message" rows="1" max-rows="5" auto-grow hide-details density="compact" rounded="xl" maxlength="1000" class="flex-grow-1" bg-color="surface" @keydown.enter.exact="enter" />
            <v-btn type="submit" icon="mdi-send" color="secondary" height="44" width="44" :disabled="!text.trim()" aria-label="Send" @pointerdown.prevent />
          </div>
        </form>
      </div>
    </footer>

    <v-bottom-sheet :model-value="!!picked" max-width="460" @update:model-value="picked = null">
      <v-card v-if="picked" class="pa-3 sheet">
        <div v-if="picked.kind !== 'hidden' && canSend" class="choose" role="group" aria-label="React">
          <button v-for="(e, k) in REACTIONS" :key="k" type="button" :class="{ on: picked.reactions.some((r) => r.mine && r.key === k) }" :aria-label="`React with ${e}`" @click="react(picked, k)">{{ e }}</button>
        </div>
        <v-list class="bg-transparent py-0" density="comfortable">
          <v-list-item v-if="picked.user_id === myId && group" prepend-icon="mdi-check-all" :title="readBy(picked).length ? `Read by ${readBy(picked).join(', ')}` : 'Nobody has read it yet'" />
          <v-list-item v-for="x in picked.reactions" :key="x.key" :title="x.who.join(', ')"><template #prepend><span class="mr-8 text-h6">{{ REACTIONS[x.key] }}</span></template></v-list-item>
          <v-list-item v-if="canSend && picked.kind !== 'hidden'" prepend-icon="mdi-reply" title="Reply" @click="startReply(picked)" />
          <v-list-item v-if="picked.text && picked.kind !== 'hidden'" prepend-icon="mdi-content-copy" title="Copy text" @click="copy(picked)" />
          <slot name="actions" :m="picked" :done="() => (picked = null)" />
          <v-list-item v-if="picked.user_id === myId || canDelete(picked)" prepend-icon="mdi-delete-outline" title="Delete for everyone" class="text-error" @click="remove(picked)" />
        </v-list>
      </v-card>
    </v-bottom-sheet>

    <v-dialog :model-value="!!viewing" fullscreen transition="fade-transition" @update:model-value="viewing = null">
      <div v-if="viewing" class="viewer" @click.self="viewing = null">
        <div class="d-flex pa-2">
          <v-btn icon="mdi-close" variant="text" color="white" aria-label="Close photo" @click="viewing = null" />
          <v-spacer />
          <v-btn v-if="viewing.id && canSend" variant="text" color="white" prepend-icon="mdi-emoticon-happy-outline" @click="picked = viewing; viewing = null">React</v-btn>
          <v-btn v-if="viewing.id && canSend" variant="text" color="white" prepend-icon="mdi-reply" @click="startReply(viewing)">Reply</v-btn>
        </div>
        <img :src="shown(viewing)" :alt="`Photo from ${who(viewing.user_id, viewing.name)}`" @click="viewing = null" />
        <p v-if="viewing.text">{{ viewing.text }}</p>
      </div>
    </v-dialog>
  </div>
</template>

<style scoped>
.room { position: fixed; left: 0; right: 0; top: 0; height: 100dvh; display: flex; flex-direction: column; background: rgb(var(--v-theme-background)); z-index: 5; }
.narrow { width: 100%; max-width: 720px; margin: 0 auto; }
.head { background: rgb(var(--v-theme-primary)); color: #fff; padding-top: env(safe-area-inset-top); }
.middle { flex: 1; min-height: 0; position: relative; }
.list { height: 100%; overflow-y: auto; overflow-x: hidden; overscroll-behavior: contain; }
.inner { padding: 8px 12px 14px; display: flow-root; }
.room-for-faces { height: 84px; }

.day, .newline { text-align: center; margin: 14px 0 8px; }
.day span { background: rgb(var(--v-theme-surface-variant)); color: rgb(var(--v-theme-on-surface-variant)); border-radius: 99px; padding: 3px 12px; font-size: 12px; font-weight: 800; }
.newline { display: flex; align-items: center; gap: 10px; color: rgb(var(--v-theme-secondary)); font-size: 12px; font-weight: 800; }
.newline::before, .newline::after { content: ''; flex: 1; height: 2px; border-radius: 2px; background: currentColor; opacity: .4; }

.msg { display: flex; gap: 6px; margin-top: 2px; align-items: flex-end; position: relative; touch-action: pan-y; border-radius: 14px; }
.msg.first { margin-top: 10px; }
.msg.mine { justify-content: flex-end; }
.msg.flash { animation: flash 1.4s; }
@keyframes flash { 0%, 60% { background: rgba(var(--v-theme-accent), .35); } }
.msg.pop .side { animation: msgpop .35s cubic-bezier(.34, 1.5, .5, 1); transform-origin: bottom left; }
.msg.pop.mine .side { transform-origin: bottom right; }
@keyframes msgpop { from { transform: scale(.5); opacity: 0; } }
.hint { position: absolute; left: 8px; top: 50%; margin-top: -12px; }
.ava { width: 30px; flex-shrink: 0; }
.side { max-width: min(82%, 520px); min-width: 0; display: flex; flex-direction: column; align-items: flex-start; }
.mine .side { align-items: flex-end; }
.line { display: flex; align-items: center; gap: 4px; max-width: 100%; }
.mine .line { flex-direction: row-reverse; }

.bubble { --ink: rgb(var(--v-theme-on-surface)); min-width: 0; padding: 7px 12px 6px; border-radius: 18px; background: rgb(var(--v-theme-surface)); color: var(--ink); box-shadow: 0 1px 2px rgba(0, 40, 70, .16); overflow-wrap: anywhere; cursor: pointer; }
.bubble.tail { border-bottom-left-radius: 5px; }
.mine .bubble { background: #0b72a8; color: #fff; }
.mine .bubble.tail { border-bottom-left-radius: 18px; border-bottom-right-radius: 5px; }
.coach .bubble { background: #fff4d6; color: #3a2a00; }
.cheer .bubble { background: #d9f3ee; color: #134e48; font-weight: 700; }
.nudge .bubble { background: linear-gradient(135deg, #fff4d6, #ffe0d6); }
.hidden .bubble { background: rgba(128, 128, 128, .16); color: rgb(var(--v-theme-on-surface)); font-style: italic; box-shadow: none; }
.bubble.flagged { outline: 2px dashed #e57373; }
.bubble.failed { background: rgb(var(--v-theme-error)); }
.bubble.big { background: none; box-shadow: none; color: rgb(var(--v-theme-on-background)); padding: 2px 4px; }
.bubble.big .body { font-size: 42px; line-height: 1.15; }
.who { font-weight: 800; font-size: 13px; color: color-mix(in srgb, var(--who) 62%, rgb(var(--v-theme-on-surface))); }
.coach .who { color: #8a5000; }
.cheer .who { color: #0f5c50; }
.quote { display: block; width: 100%; text-align: left; border-left: 4px solid rgb(var(--v-theme-secondary)); border-radius: 8px; background: rgba(128, 128, 128, .16); padding: 4px 8px; margin: 2px 0 4px; font-size: 13px; color: inherit; }
.mine .quote { background: rgba(255, 255, 255, .18); border-left-color: #ffd166; }
.quote b, .quote span { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.body { white-space: pre-wrap; }
.body a { color: inherit; text-decoration: underline; }
.meta { font-size: 11px; opacity: .85; text-align: right; display: flex; justify-content: flex-end; align-items: center; gap: 3px; line-height: 1.3; }
.msg:not(.mine) .meta { opacity: .65; }
.tick.read { color: #ffd166; opacity: 1; }
.big .tick.read { color: #0b72a8; }
.pic { display: block; width: 260px; max-width: 100%; max-height: 340px; object-fit: cover; border-radius: 12px; margin: 3px 0 4px; cursor: zoom-in; }
.pic.dim { opacity: .6; }
.pic.none { height: 150px; display: grid; place-items: center; background: rgba(128, 128, 128, .16); font-size: 13px; cursor: default; }

.dots { opacity: 0; color: rgb(var(--v-theme-on-background)); width: 28px; height: 28px; border-radius: 50%; flex-shrink: 0; transition: opacity .15s; }
.line:hover .dots, .dots:focus-visible { opacity: .7; }
@media (pointer: coarse) { .dots:not(:focus-visible) { display: none; } }
.reacts { display: flex; flex-wrap: wrap; gap: 4px; margin: -5px 8px 2px; z-index: 1; }
.reacts button { display: flex; align-items: center; gap: 3px; font-size: 15px; line-height: 1; padding: 4px 7px; border-radius: 99px; background: rgb(var(--v-theme-surface)); color: rgb(var(--v-theme-on-surface)); border: 2px solid rgba(var(--v-theme-primary), .25); animation: msgpop .3s; }
.reacts button.on { border-color: rgb(var(--v-theme-secondary)); }
.reacts b { font-size: 12px; }

.typing { display: flex; gap: 4px; padding: 14px 16px; }
.typing span { width: 8px; height: 8px; border-radius: 50%; background: #b86b00; animation: blink 1.2s infinite; }
.typing span:nth-child(2) { animation-delay: .2s; }
.typing span:nth-child(3) { animation-delay: .4s; }
@keyframes blink { 50% { opacity: .2; } }

.down { position: absolute; right: 14px; bottom: 12px; min-width: 46px; height: 46px; padding: 0 9px; border-radius: 99px; display: flex; align-items: center; gap: 2px; background: rgb(var(--v-theme-surface)); color: rgb(var(--v-theme-on-surface)); box-shadow: 0 3px 12px rgba(0, 30, 50, .3); }
.down b { background: rgb(var(--v-theme-secondary)); color: #2a0b03; border-radius: 99px; padding: 1px 8px; font-size: 13px; }
.rise-enter-active, .rise-leave-active { transition: all .2s; }
.rise-enter-from, .rise-leave-to { opacity: 0; transform: translateY(10px); }
.foot { position: relative; border-top: 1px solid rgba(var(--v-theme-primary), .2); background: rgb(var(--v-theme-background)); padding-bottom: env(safe-area-inset-bottom); }
.answering { display: flex; align-items: center; gap: 8px; background: rgb(var(--v-theme-surface-variant)); color: rgb(var(--v-theme-on-surface-variant)); border-radius: 14px; padding: 4px 4px 4px 12px; margin-bottom: 8px; font-size: 13px; }
.answering div { flex: 1; min-width: 0; }
.answering b, .answering span { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.sheet { border-radius: 24px 24px 0 0 !important; padding-bottom: calc(12px + env(safe-area-inset-bottom)) !important; }
.choose { display: flex; justify-content: space-between; gap: 4px; padding: 4px 4px 10px; }
.choose button { font-size: 28px; width: 50px; height: 50px; border-radius: 50%; transition: transform .15s; }
.choose button:hover { transform: scale(1.2); }
.choose button.on { background: rgba(var(--v-theme-secondary), .25); }
.viewer { height: 100%; background: rgba(0, 10, 18, .95); color: #fff; display: flex; flex-direction: column; }
.viewer img { flex: 1; min-height: 0; width: 100%; object-fit: contain; }
.viewer p { text-align: center; padding: 14px; margin: 0; }
</style>
