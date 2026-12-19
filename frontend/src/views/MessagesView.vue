<script setup>
// All my chats: groups and private ones, the latest first.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import { when } from '../chat'
import NotifyCard from '../components/NotifyCard.vue'
import PersonAvatar from '../components/PersonAvatar.vue'

const router = useRouter()
const data = ref(null)
const error = ref('')
const picking = ref(false)
const find = ref('')
let poll

async function load() {
  try {
    data.value = await api('/chats')
    error.value = ''
  } catch (e) {
    if (!data.value) error.value = e.message
  }
}
onMounted(() => {
  load()
  poll = setInterval(() => document.visibilityState === 'visible' && load(), 10000)
})
onBeforeUnmount(() => clearInterval(poll))

const people = computed(() => (data.value?.people || []).filter((p) => p.name.toLowerCase().includes((find.value || '').trim().toLowerCase())))
async function open(person) {
  try {
    const { id } = await api('/dm', { method: 'POST', body: { user_id: person.id } })
    router.push('/messages/' + id)
  } catch (e) {
    picking.value = false
    error.value = e.message
  }
}
const link = (c) => (c.kind === 'group' ? `/groups/${c.id}/chat` : '/messages/' + c.id)
function preview(c) {
  if (!c.last) return 'No messages yet. Say hi!'
  const by = c.last.mine ? 'You: ' : c.kind === 'group' ? c.last.by + ': ' : ''
  return by + (c.last.photo ? '📷 ' + (c.last.text || 'Photo') : c.last.text)
}
</script>

<template>
  <section class="band">
    <v-container class="narrow d-flex align-center ga-3">
      <h1 class="fun-title flex-grow-1 mb-0">Chats</h1>
      <v-btn color="secondary" size="large" prepend-icon="mdi-message-plus" :disabled="!data?.people.length" @click="picking = true">New</v-btn>
    </v-container>
  </section>

  <v-container class="lift narrow d-grid">
    <v-alert v-if="error" type="error" variant="tonal" rounded="lg">{{ error }}</v-alert>
    <v-skeleton-loader v-if="!data && !error" type="list-item-avatar-two-line@4" rounded="xl" />

    <v-card v-if="data?.chats.length" class="chunky" elevation="0">
      <v-list class="bg-transparent py-1" lines="two">
        <v-list-item v-for="c in data.chats" :key="c.kind + c.id" :to="link(c)" class="py-2">
          <template #prepend>
            <PersonAvatar v-if="c.person" :person="c.person" :size="50" class="mr-4" />
            <v-avatar v-else color="primary" size="50" class="mr-4"><v-icon icon="mdi-waves" size="28" color="white" /></v-avatar>
          </template>
          <div class="top"><b class="text-truncate">{{ c.name }}</b><span v-if="c.last" class="at" :class="{ hot: c.unread && !c.muted }">{{ when(c.last.at) }}</span></div>
          <div class="top">
            <span class="text-truncate text-body-2" :class="c.unread ? 'font-weight-bold' : 'text-medium-emphasis'">{{ preview(c) }}</span>
            <span class="d-flex align-center ga-1">
              <v-icon v-if="c.muted" icon="mdi-bell-off-outline" size="16" aria-label="Muted" />
              <span v-if="c.unread" class="count" :class="{ quiet: c.muted }" :aria-label="`${c.unread} unread`">{{ c.unread > 99 ? '99+' : c.unread }}</span>
            </span>
          </div>
        </v-list-item>
      </v-list>
    </v-card>
    <v-card v-else-if="data" class="chunky text-center pa-6" elevation="0">
      <div class="text-h2 mb-2">💬</div>
      <h2 class="fun-title">No chats yet</h2>
      <p class="text-body-2 text-medium-emphasis">{{ data.people.length ? 'Say hi to one of your people!' : 'Invite a friend or join a group first, then you can message them.' }}</p>
      <v-btn v-if="!data.people.length" color="secondary" to="/groups">Go to groups</v-btn>
    </v-card>
    <NotifyCard v-if="data" gentle />
  </v-container>

  <v-dialog v-model="picking" max-width="420" scrollable>
    <v-card class="pa-3">
      <v-card-title class="fun-title">Message someone</v-card-title>
      <v-text-field v-if="data?.people.length > 8" v-model="find" label="Find someone" prepend-inner-icon="mdi-magnify" hide-details density="compact" clearable class="mx-4 mb-2 flex-grow-0" />
      <v-list class="bg-transparent overflow-y-auto">
        <v-list-item v-for="p in people" :key="p.id" :title="p.name" @click="open(p)">
          <template #prepend><PersonAvatar :person="p" class="mr-4" /></template>
        </v-list-item>
      </v-list>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.narrow { max-width: 640px; }
.d-grid { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); }
.top { display: flex; align-items: center; justify-content: space-between; gap: 10px; min-width: 0; line-height: 1.5; }
.at { font-size: 12px; opacity: .7; flex-shrink: 0; }
.at.hot { opacity: 1; font-weight: 800; }
.count { background: rgb(var(--v-theme-secondary)); color: #2a0b03; border-radius: 99px; min-width: 22px; height: 22px; padding: 0 7px; display: grid; place-items: center; font-size: 12px; font-weight: 800; }
.count.quiet { background: rgba(128, 128, 128, .4); color: inherit; }
</style>
