<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { api, session } from '../api'
import { bloop } from '../fun'
import { shrink } from '../photo'
import { leaveRoom, typingTracker } from '../presence'
import PeopleHere from '../components/PeopleHere.vue'

const props = defineProps({ id: [String, Number] })
const group = ref(null)
const messages = ref([])
const canModerate = ref(false)
const coachOn = ref(false)
const text = ref('')
const sending = ref(false)
const error = ref('')
const coachTyping = ref(false)
const selected = ref(null)
const nudging = ref(false)
const fileInput = ref(null)
const listEl = ref(null)
const photos = reactive({}) // message id -> blob URL
let typingTimer = null
let poll = null
let streakPoll = null
const here = ref([])
const streak = ref(null)
const fresh = reactive(new Set()) // messages that arrived while the chat is open: they pop in
let loaded = false
const isTyping = typingTracker(text, () => refresh())

async function loadStreak() {
  try { streak.value = await api(`/groups/${props.id}/streak`) } catch { /* not critical */ }
}

const lastId = computed(() => messages.value.at(-1)?.id || 0)
const myId = computed(() => session.user?.id)
const runner = computed(() => ['owner', 'captain'].includes(group.value?.my_role))

async function loadPhoto(m) {
  if (!m.has_photo || photos[m.id]) return
  photos[m.id] = 'loading'
  const res = await fetch('/api/chat/photo/' + m.id, { headers: { Authorization: 'Bearer ' + session.token } })
  photos[m.id] = res.ok ? URL.createObjectURL(await res.blob()) : ''
}

function nearBottom() {
  const el = document.scrollingElement
  return el.scrollHeight - el.scrollTop - el.clientHeight < 160
}
async function toBottom() {
  await nextTick()
  window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' })
}

function add(list) {
  const known = new Set(messages.value.map((m) => m.id))
  const fresh = list.filter((m) => !known.has(m.id))
  if (!fresh.length) return false
  if (loaded) newOnes(fresh)
  messages.value.push(...fresh)
  fresh.forEach(loadPhoto)
  if (fresh.some((m) => !m.user_id)) coachTyping.value = false
  return true
}

async function refresh() {
  try {
    const stick = nearBottom()
    const r = await api(`/groups/${props.id}/chat?after=${lastId.value}&typing=${isTyping()}`)
    here.value = r.here || []
    if (add(r.messages)) {
      if (r.messages.some((m) => m.kind === 'cheer')) loadStreak()
      if (r.messages.some((m) => m.user_id !== myId.value)) bloop(1)
      if (stick) toBottom()
    }
  } catch { /* try again next tick */ }
}

onMounted(async () => {
  try {
    const [g, c] = await Promise.all([api('/groups/' + props.id), api(`/groups/${props.id}/chat`)])
    group.value = g.group
    canModerate.value = c.can_moderate
    coachOn.value = c.coach_on
    add(c.messages)
    here.value = c.here || []
    loaded = true
    toBottom()
    loadStreak()
    poll = setInterval(refresh, 3000)
    streakPoll = setInterval(loadStreak, 20000)
  } catch (e) {
    error.value = e.message
  }
})
onBeforeUnmount(() => {
  clearInterval(poll)
  clearInterval(streakPoll)
  leaveRoom(`/groups/${props.id}/presence`)
  clearTimeout(typingTimer)
  Object.values(photos).forEach((u) => u && u !== 'loading' && URL.revokeObjectURL(u))
})

function expectCoach() {
  if (!coachOn.value) return
  coachTyping.value = true
  clearTimeout(typingTimer)
  typingTimer = setTimeout(() => (coachTyping.value = false), 40000)
}

async function send() {
  const t = text.value.trim()
  if (!t || sending.value) return
  sending.value = true
  error.value = ''
  try {
    const m = await api(`/groups/${props.id}/chat`, { method: 'POST', body: { text: t } })
    text.value = ''
    add([m])
    if (/@coach/i.test(t)) expectCoach()
    toBottom()
  } catch (e) {
    error.value = e.message
  } finally {
    sending.value = false
  }
}

async function onPhoto(ev) {
  const file = ev.target.files?.[0]
  ev.target.value = ''
  if (!file) return
  sending.value = true
  error.value = ''
  try {
    const dataUrl = await shrink(file)
    const m = await api(`/groups/${props.id}/chat/photo`, {
      method: 'POST',
      body: { image: dataUrl.split(',')[1], media_type: 'image/jpeg', caption: text.value.trim() || null },
    })
    text.value = ''
    photos[m.id] = dataUrl
    add([m])
    loadStreak()
    expectCoach()
    toBottom()
  } catch (e) {
    error.value = e.message
  } finally {
    sending.value = false
  }
}

function newOnes(list) {
  list.forEach((m) => {
    fresh.add(m.id)
    setTimeout(() => fresh.delete(m.id), 900)
  })
}

async function nudge() {
  nudging.value = true
  error.value = ''
  try {
    add([await api(`/groups/${props.id}/nudge`, { method: 'POST' })])
    toBottom()
  } catch (e) {
    error.value = e.message
  } finally {
    nudging.value = false
  }
}

async function report(m) {
  try {
    const out = await api(`/groups/${props.id}/chat/${m.id}/report`, { method: 'POST' })
    Object.assign(m, out)
    selected.value = null
  } catch (e) {
    error.value = e.message
  }
}
async function keep(m) {
  Object.assign(m, await api(`/groups/${props.id}/chat/${m.id}/keep`, { method: 'POST' }))
  loadPhoto(m)
  selected.value = null
}

async function remove(m) {
  await api(`/groups/${props.id}/chat/${m.id}`, { method: 'DELETE' })
  messages.value = messages.value.filter((x) => x.id !== m.id)
  selected.value = null
}

const canDelete = (m) => m.user_id === myId.value || canModerate.value
const byId = computed(() => Object.fromEntries(messages.value.map((m) => [m.id, m])))
function replyLabel(m) {
  const r = m.reply_to && byId.value[m.reply_to]
  if (!r) return ''
  const photo = r.kind === 'photo'
  if (r.user_id === myId.value) return photo ? '↪ your plate' : '↪ you'
  return `↪ ${r.name.split(' ')[0]}${photo ? "'s plate" : ''}`
}
function time(iso) {
  const d = new Date(iso)
  const today = new Date().toDateString() === d.toDateString()
  return d.toLocaleString(undefined, today ? { hour: 'numeric', minute: '2-digit' } : { weekday: 'short', hour: 'numeric', minute: '2-digit' })
}
const showName = (i) => {
  const m = messages.value[i]
  const prev = messages.value[i - 1]
  return m.user_id !== myId.value && (!prev || prev.user_id !== m.user_id || prev.kind !== m.kind)
}
</script>

<template>
  <div class="chat-head">
    <v-container class="narrow d-flex align-center ga-1 py-2">
      <v-btn icon="mdi-arrow-left" variant="text" :to="`/groups/${id}`" aria-label="Back to the group" />
      <div class="flex-grow-1" style="min-width: 0">
        <div class="fun-title text-h6 text-truncate">{{ group?.name || 'Chat' }}</div>
        <div class="text-caption text-truncate">Group chat · photos checked first</div>
      </div>
      <div v-if="streak" class="flame" :class="{ lit: streak.today.met }" :title="`Group streak: ${streak.group_streak} days`">🔥<b>{{ streak.group_streak }}</b></div>
      <v-btn v-if="runner && coachOn" variant="flat" color="white" class="text-secondary" size="small" prepend-icon="mdi-bell-ring" :loading="nudging" @click="nudge">Nudge</v-btn>
    </v-container>
  <div v-if="streak" class="streak-strip" :class="{ met: streak.today.met }">
      <v-container class="narrow py-1 d-flex align-center ga-3 text-caption">
        <template v-if="streak.today.met"><b>✅ Today's group streak is in! Keep it going tomorrow.</b></template>
        <template v-else>
          <span>{{ streak.today.kind === 'challenge' ? '✅' : '💧' }} <b>{{ streak.today.pct }}%</b>/{{ streak.today.need_pct }}%</span>
          <span>📸 <b>{{ streak.today.photos }}</b>/{{ streak.today.people }} plates</span>
          <span class="flex-grow-1 text-truncate">{{ streak.today.missing.length ? 'Waiting for ' + streak.today.missing.map((p) => (p.id === myId ? 'you' : p.name)).join(', ') : 'All plates in!' }}</span>
        </template>
      </v-container>
    </div>
  </div>

  <v-container ref="listEl" class="narrow list">
    <div v-if="!messages.length && !error" class="empty text-center pa-6">
      <div class="text-h2 mb-2">💧📸</div>
      <div class="fun-title text-h6">Say hi to your squad!</div>
      <p class="text-body-2 text-medium-emphasis"><template v-if="coachOn">Snap your plate with the camera button. Coach Splash will have something to say about it 😄 Ask anything with <b>@coach</b>.</template><template v-else>Chat, cheer each other on, and share your plates 📸</template></p>
    </div>

    <div v-for="(m, i) in messages" :key="m.id" class="row" :class="{ mine: m.user_id === myId, coach: !m.user_id, pop: fresh.has(m.id) }">
      <div v-if="m.user_id !== myId" class="ava">
        <v-avatar v-if="showName(i)" size="32" :color="m.color">
          <v-img v-if="m.picture" :src="m.picture" referrerpolicy="no-referrer" />
          <span v-else-if="!m.user_id">{{ m.kind === 'cheer' ? '🏆' : '💧' }}</span>
          <span v-else class="text-white font-weight-bold">{{ m.name[0]?.toUpperCase() }}</span>
        </v-avatar>
      </div>
      <div class="bubble" :class="[m.kind, { flagged: m.reported }]" @click="selected = selected === m.id ? null : m.id">
        <div v-if="showName(i)" class="who" :style="{ color: m.user_id ? m.color : undefined }">{{ m.name }}<span v-if="m.kind === 'nudge'"> · daily nudge</span></div>
        <div v-if="replyLabel(m)" class="reply text-caption">{{ replyLabel(m) }}</div>
        <img v-if="m.has_photo && photos[m.id] && photos[m.id] !== 'loading'" :src="photos[m.id]" alt="Meal photo" class="pic" />
        <div v-else-if="m.has_photo" class="pic placeholder"><v-progress-circular indeterminate size="24" /></div>
        <div v-if="m.text" class="body">{{ m.text }}</div>
        <div class="meta">{{ time(m.at) }}</div>
        <div v-if="selected === m.id" class="mt-1 d-flex flex-wrap ga-1">
          <v-btn v-if="m.reported && canModerate" size="x-small" variant="tonal" color="success" prepend-icon="mdi-check" @click.stop="keep(m)">It's fine, show it</v-btn>
          <v-btn v-if="m.user_id !== myId && !m.reported" size="x-small" variant="tonal" prepend-icon="mdi-flag" @click.stop="report(m)">Report</v-btn>
          <v-btn v-if="canDelete(m)" size="x-small" variant="tonal" color="error" prepend-icon="mdi-delete" @click.stop="remove(m)">Delete</v-btn>
        </div>
      </div>
    </div>

    <div v-if="coachTyping" class="row coach">
      <div class="ava"><v-avatar size="32" color="accent">💧</v-avatar></div>
      <div class="bubble coach typing"><span /><span /><span /></div>
    </div>
  </v-container>

  <PeopleHere :here="here" />
  <div class="composer">
    <v-container class="narrow py-2">
      <v-alert v-if="error" type="error" variant="tonal" density="compact" rounded="lg" class="mb-2" closable @click:close="error = ''">{{ error }}</v-alert>
      <form class="d-flex ga-2 align-end" @submit.prevent="send">
        <v-btn icon="mdi-camera" color="primary" variant="tonal" height="48" width="48" :disabled="sending" aria-label="Send a meal photo" @click="fileInput.click()" />
        <input ref="fileInput" type="file" accept="image/*" capture="environment" hidden @change="onPhoto" />
        <v-textarea v-model="text" :placeholder="coachOn ? 'Message… try @coach' : 'Message…'" rows="1" max-rows="4" auto-grow hide-details density="compact" maxlength="1000" class="flex-grow-1" bg-color="surface" @keydown.enter.exact.prevent="send" />
        <v-btn type="submit" icon="mdi-send" color="secondary" height="48" width="48" :loading="sending" :disabled="!text.trim()" aria-label="Send" />
      </form>
    </v-container>
  </div>
</template>

<style scoped>
.narrow { max-width: 640px; }
.chat-head { position: sticky; top: 56px; z-index: 3; background: rgb(var(--v-theme-primary)); color: #fff; }
.list { padding-bottom: 130px; min-height: 60vh; }
.row { display: flex; gap: 8px; margin: 4px 0; align-items: flex-end; }
.row.pop .bubble { animation: msgpop .45s cubic-bezier(.34, 1.6, .5, 1); }
.row.pop.mine .bubble { transform-origin: bottom right; }
.row.pop:not(.mine) .bubble { transform-origin: bottom left; }
@keyframes msgpop { 0% { transform: scale(.4); opacity: 0; } 100% { transform: scale(1); opacity: 1; } }
.flame { display: flex; align-items: center; gap: 2px; background: rgba(255, 255, 255, .18); border-radius: 99px; padding: 2px 10px; font-size: 18px; filter: grayscale(.8); }
.flame.lit { filter: none; background: #fff; color: #e76f51; animation: glow 1.6s ease-in-out infinite; }
@keyframes glow { 50% { box-shadow: 0 0 14px #ffb703; } }
.streak-strip { background: #fff4d6; color: #5a4300; border-bottom: 1px solid #ffd166; }
.streak-strip.met { background: #e3f6f3; color: #134e48; border-color: #8fd3c8; }
.row.mine { justify-content: flex-end; }
.ava { width: 32px; flex-shrink: 0; }
.bubble { max-width: 78%; padding: 8px 12px; border-radius: 18px 18px 18px 6px; background: rgb(var(--v-theme-surface)); border: 2px solid rgba(var(--v-theme-primary), .14); word-wrap: break-word; cursor: default; }
.mine .bubble { background: rgb(var(--v-theme-primary)); color: #fff; border-color: transparent; border-radius: 18px 18px 6px 18px; }
.coach .bubble { background: #fff4d6; color: #3a2a00; border-color: #ffd166; }
.bubble.hidden { background: #f1f1f1; color: #666; font-style: italic; border-color: #ddd; }
.bubble.flagged { outline: 2px dashed #e57373; }
.bubble.cheer { background: #e3f6f3; color: #134e48; border-color: #8fd3c8; font-weight: 700; }
.bubble.nudge { background: linear-gradient(135deg, #fff4d6, #ffe0d6); }
.who { font-weight: 800; font-size: 13px; margin-bottom: 2px; }
.coach .who { color: #b86b00; }
.reply { opacity: .7; margin-bottom: 2px; }
.body { white-space: pre-wrap; }
.meta { font-size: 11px; opacity: .6; text-align: right; margin-top: 2px; }
.pic { display: block; width: 100%; max-width: 240px; border-radius: 12px; margin: 2px 0 4px; }
.pic.placeholder { height: 160px; display: grid; place-items: center; background: rgba(0, 0, 0, .06); }
.typing { display: flex; gap: 4px; padding: 14px 16px; }
.typing span { width: 8px; height: 8px; border-radius: 50%; background: #b86b00; animation: blink 1.2s infinite; }
.typing span:nth-child(2) { animation-delay: .2s; }
.typing span:nth-child(3) { animation-delay: .4s; }
@keyframes blink { 50% { opacity: .2; } }
.composer { position: fixed; left: 0; right: 0; bottom: 0; z-index: 4; background: rgb(var(--v-theme-background)); border-top: 1px solid rgba(var(--v-theme-primary), .18); padding-bottom: env(safe-area-inset-bottom); }
</style>
