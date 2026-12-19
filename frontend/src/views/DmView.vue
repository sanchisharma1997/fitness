<script setup>
import { ref } from 'vue'
import { api } from '../api'
import ChatRoom from '../components/ChatRoom.vue'
import PersonAvatar from '../components/PersonAvatar.vue'

const props = defineProps({ id: [String, Number] })
const base = `/dm/${props.id}`
const person = ref(null)
const state = ref({ blocked: false, blocked_by_me: false, can_send: true })
const muted = ref(false)
const room = ref(null)
const asking = ref(false)

function take(r) {
  person.value = r.person
  state.value = { blocked: r.blocked, blocked_by_me: r.blocked_by_me, can_send: r.can_send }
  muted.value = r.muted
}
async function attempt(run) {
  try {
    await run()
  } catch (e) {
    room.value?.fail(e.message)
  }
}
const setMuted = (v) => attempt(async () => { muted.value = (await api(base + '/mute', { method: 'PUT', body: { muted: v } })).muted })
const setBlock = (block) => attempt(async () => {
  asking.value = false
  const r = await api(base + '/block', { method: 'POST', body: { block } })
  state.value = { ...state.value, ...r, can_send: !r.blocked }
})
</script>

<template>
  <ChatRoom ref="room" :base="base" :leave="base + '/presence'" :can-send="state.can_send" @data="take">
    <template #head="{ here }">
      <PersonAvatar v-if="person" :person="person" :size="38" class="ring" />
      <div class="flex-grow-1" style="min-width: 0">
        <h1 class="name text-truncate">{{ person?.name || 'Chat' }}</h1>
        <div class="text-caption text-truncate">{{ here.length ? (here[0].typing ? 'typing…' : 'here now 👀') : 'Private: just you two' }}</div>
      </div>
      <v-icon v-if="muted" icon="mdi-bell-off-outline" size="20" aria-label="Muted" />
      <v-menu>
        <template #activator="{ props: p }"><v-btn v-bind="p" icon="mdi-dots-vertical" variant="text" aria-label="Chat options" /></template>
        <v-list density="comfortable">
          <v-list-item :prepend-icon="muted ? 'mdi-bell-outline' : 'mdi-bell-off-outline'" :title="muted ? 'Unmute' : 'Mute notifications'" @click="setMuted(!muted)" />
          <v-list-item v-if="!state.blocked" prepend-icon="mdi-block-helper" title="Block messages" @click="asking = true" />
          <v-list-item v-else-if="state.blocked_by_me" prepend-icon="mdi-lock-open-variant" title="Unblock" @click="setBlock(false)" />
        </v-list>
      </v-menu>
    </template>
    <template #empty>
      <div class="text-center pa-6">
        <div class="text-h2 mb-2">👋</div>
        <div class="fun-title text-h6">Say hi to {{ person?.name }}!</div>
        <p class="text-body-2 text-medium-emphasis">Only the two of you can read this chat.</p>
      </div>
    </template>
    <template #closed>
      <p class="text-center text-body-2 text-medium-emphasis py-3 mb-0">{{ state.blocked ? (state.blocked_by_me ? 'You blocked messages in this chat.' : 'Messages are switched off in this chat.') : "You're not friends or in a group together any more." }}</p>
    </template>
  </ChatRoom>

  <v-dialog v-model="asking" max-width="400">
    <v-card class="pa-5">
      <h2 class="fun-title mb-2">Block {{ person?.name }}?</h2>
      <p>Neither of you can send messages here, or add the other to a group. You can unblock at any time.</p>
      <div class="d-flex mt-3"><v-btn variant="text" @click="asking = false">Cancel</v-btn><v-spacer /><v-btn color="secondary" @click="setBlock(true)">Block</v-btn></div>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.ring { border: 2px solid #fff; }
.name { font-size: 20px; line-height: 1.2; font-weight: 600; }
</style>
