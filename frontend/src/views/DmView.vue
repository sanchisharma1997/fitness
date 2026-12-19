<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from '../api'
import { bloop } from '../fun'
import { leaveRoom, typingTracker } from '../presence'
import PeopleHere from '../components/PeopleHere.vue'

const props = defineProps({ id: [String, Number] })
const person = ref(null)
const messages = ref([])
const state = ref({ blocked: false, blocked_by_me: false, can_send: true })
const text = ref('')
const sending = ref(false)
const error = ref('')
const selected = ref(null)
const menu = ref(false)
let poll
const here = ref([])
const fresh = ref(new Set())
let loaded = false
const isTyping = typingTracker(text, () => load(lastId.value).catch(() => {}))

const lastId = computed(() => messages.value.at(-1)?.id || 0)

async function toBottom() {
  await nextTick()
  window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' })
}
function add(list) {
  const known = new Set(messages.value.map((m) => m.id))
  const added = list.filter((m) => !known.has(m.id))
  if (loaded) added.forEach((m) => { fresh.value.add(m.id); setTimeout(() => fresh.value.delete(m.id), 900) })
  messages.value.push(...added)
  return added
}
async function load(after = 0) {
  const r = await api(`/dm/${props.id}?after=${after}&typing=${isTyping()}`)
  person.value = r.person
  state.value = r
  here.value = r.here || []
  const fresh = add(r.messages)
  if (fresh.length) {
    if (after && fresh.some((m) => !m.mine)) bloop(1)
    toBottom()
  }
}
onMounted(async () => {
  try {
    await load()
    loaded = true
    poll = setInterval(() => document.visibilityState === 'visible' && load(lastId.value).catch(() => {}), 3000)
  } catch (e) {
    error.value = e.message
  }
})
onBeforeUnmount(() => {
  clearInterval(poll)
  leaveRoom(`/dm/${props.id}/presence`)
})

async function send() {
  const t = text.value.trim()
  if (!t || sending.value) return
  sending.value = true
  error.value = ''
  try {
    add([await api(`/dm/${props.id}`, { method: 'POST', body: { text: t } })])
    text.value = ''
    toBottom()
  } catch (e) {
    error.value = e.message
  } finally {
    sending.value = false
  }
}
async function remove(m) {
  await api(`/dm/${props.id}/${m.id}`, { method: 'DELETE' })
  messages.value = messages.value.filter((x) => x.id !== m.id)
}
async function setBlock(block) {
  menu.value = false
  const r = await api(`/dm/${props.id}/block`, { method: 'POST', body: { block } })
  state.value = { ...state.value, ...r, can_send: !r.blocked }
}
function time(iso) {
  const d = new Date(iso)
  const today = new Date().toDateString() === d.toDateString()
  return d.toLocaleString(undefined, today ? { hour: 'numeric', minute: '2-digit' } : { weekday: 'short', hour: 'numeric', minute: '2-digit' })
}
</script>

<template>
  <div class="chat-head">
    <v-container class="narrow d-flex align-center ga-2 py-2">
      <v-btn icon="mdi-arrow-left" variant="text" to="/messages" aria-label="Back to messages" />
      <v-avatar v-if="person" :color="person.color" size="36" class="ring">
        <v-img v-if="person.picture" :src="person.picture" referrerpolicy="no-referrer" />
        <span v-else class="text-white font-weight-bold">{{ person.name[0].toUpperCase() }}</span>
      </v-avatar>
      <div class="flex-grow-1" style="min-width: 0">
        <div class="fun-title text-h6 text-truncate">{{ person?.name || 'Chat' }}</div>
        <div class="text-caption">{{ here.length ? (here[0].typing ? 'typing…' : 'here now 👀') : 'Private: just you two' }}</div>
      </div>
      <v-menu v-model="menu">
        <template #activator="{ props: p }"><v-btn v-bind="p" icon="mdi-dots-vertical" variant="text" aria-label="Chat options" /></template>
        <v-list density="compact">
          <v-list-item v-if="!state.blocked" prepend-icon="mdi-block-helper" title="Block messages" @click="setBlock(true)" />
          <v-list-item v-else-if="state.blocked_by_me" prepend-icon="mdi-lock-open-variant" title="Unblock" @click="setBlock(false)" />
        </v-list>
      </v-menu>
    </v-container>
  </div>

  <v-container class="narrow list">
    <div v-if="!messages.length && !error" class="text-center pa-6">
      <div class="text-h2 mb-2">👋</div>
      <div class="fun-title text-h6">Say hi to {{ person?.name.split(' ')[0] }}!</div>
    </div>
    <div v-for="m in messages" :key="m.id" class="row" :class="{ mine: m.mine, pop: fresh.has(m.id) }">
      <div class="bubble" @click="selected = selected === m.id ? null : m.id">
        <div class="body">{{ m.text }}</div>
        <div class="meta">{{ time(m.at) }}</div>
        <v-btn v-if="selected === m.id && m.mine" size="x-small" variant="tonal" color="error" prepend-icon="mdi-delete" class="mt-1" @click.stop="remove(m)">Delete</v-btn>
      </div>
    </div>
  </v-container>

  <PeopleHere :here="here" />
  <div class="composer">
    <v-container class="narrow py-2">
      <v-alert v-if="error" type="error" variant="tonal" density="compact" rounded="lg" class="mb-2" closable @click:close="error = ''">{{ error }}</v-alert>
      <div v-if="!state.can_send" class="text-center text-body-2 text-medium-emphasis py-3">
        {{ state.blocked ? (state.blocked_by_me ? 'You blocked messages in this chat.' : "Messages are switched off in this chat.") : "You're not in a group together any more." }}
      </div>
      <form v-else class="d-flex ga-2 align-end" @submit.prevent="send">
        <v-textarea v-model="text" placeholder="Message…" rows="1" max-rows="4" auto-grow hide-details density="compact" maxlength="1000" class="flex-grow-1" bg-color="surface" @keydown.enter.exact.prevent="send" />
        <v-btn type="submit" icon="mdi-send" color="secondary" height="48" width="48" :loading="sending" :disabled="!text.trim()" aria-label="Send" />
      </form>
    </v-container>
  </div>
</template>

<style scoped>
.narrow { max-width: 640px; }
.chat-head { position: sticky; top: 56px; z-index: 3; background: rgb(var(--v-theme-primary)); color: #fff; }
.ring { border: 2px solid #fff; }
.list { padding-bottom: 130px; min-height: 60vh; }
.row { display: flex; margin: 4px 0; }
.row.mine { justify-content: flex-end; }
.row.pop .bubble { animation: msgpop .45s cubic-bezier(.34, 1.6, .5, 1); }
@keyframes msgpop { 0% { transform: scale(.4); opacity: 0; } 100% { transform: scale(1); opacity: 1; } }
.bubble { max-width: 78%; padding: 8px 12px; border-radius: 18px 18px 18px 6px; background: rgb(var(--v-theme-surface)); border: 2px solid rgba(var(--v-theme-primary), .14); word-wrap: break-word; }
.mine .bubble { background: rgb(var(--v-theme-primary)); color: #fff; border-color: transparent; border-radius: 18px 18px 6px 18px; }
.body { white-space: pre-wrap; }
.meta { font-size: 11px; opacity: .6; text-align: right; margin-top: 2px; }
.composer { position: fixed; left: 0; right: 0; bottom: 0; z-index: 4; background: rgb(var(--v-theme-background)); border-top: 1px solid rgba(var(--v-theme-primary), .18); padding-bottom: env(safe-area-inset-bottom); }
</style>
