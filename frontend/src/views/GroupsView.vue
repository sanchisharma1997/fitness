<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import InviteFriends from '../components/InviteFriends.vue'
import { api } from '../api'
import AddedNews from '../components/AddedNews.vue'
import ChallengePicker from '../components/ChallengePicker.vue'
import MyPeople from '../components/MyPeople.vue'
import PeoplePicker from '../components/PeoplePicker.vue'

const router = useRouter()
const groups = ref(null)
const dialog = ref(false)
const name = ref('')
const link = ref('')
const error = ref('')
const kind = ref('water')
const challenge = ref(null)
const unread = ref(0)

const added = ref([])
const people = ref(null)
const bring = ref([]) // who to add to the new group
const creating = ref(false)

async function loadPeople() {
  people.value = await api('/me/people').catch(() => people.value)
}
onMounted(async () => {
  loadPeople()
  try {
    const me = await api('/me')
    groups.value = me.groups
    added.value = me.added_to
    unread.value = (await api('/dm/unread').catch(() => ({ unread: 0 }))).unread
  } catch (e) {
    error.value = e.message
    groups.value = []
  }
})
async function create() {
  if (creating.value) return
  creating.value = true
  try {
    const { id } = await api('/groups', { method: 'POST', body: { name: name.value } })
    if (bring.value.length) await api(`/groups/${id}/members`, { method: 'POST', body: { user_ids: bring.value } }).catch(() => {}) // the group page shows who's in
    if (kind.value === 'challenge' && challenge.value?.program) {
      const body = { ...challenge.value, tasks: (challenge.value.tasks || []).filter((t) => t.label.trim()) }
      await api(`/groups/${id}/challenge`, { method: 'POST', body }).catch((e) => (error.value = e.message))
      await api(`/groups/${id}/challenge/join`, { method: 'POST' }).catch(() => {})
    }
    router.push('/groups/' + id)
  } catch (e) {
    error.value = e.message
  } finally {
    creating.value = false
  }
}
function openLink() {
  const kind = link.value.includes('/invite/') ? 'invite' : 'join' // a friend's own link, or a group's
  const token = link.value.trim().replace(/.*\/(join|invite)\//, '').replace(/[/?#].*$/, '')
  if (token) router.push(`/${kind}/${token}`)
}
const ROLE = { owner: 'Owner', captain: 'Captain', member: 'Member' }
const ROLE_COLOR = { owner: 'accent', captain: 'secondary', member: 'primary' }
</script>

<template>
  <section class="band">
    <v-container class="narrow">
      <h1 class="fun-title">Your groups</h1>
      <p class="text-h6 font-weight-regular mb-0">Log once, splash everywhere: your glasses count in every group you're in.</p>
    </v-container>
  </section>

  <v-container class="lift narrow d-grid">
    <v-alert v-if="error" type="error" variant="tonal" rounded="lg">{{ error }}</v-alert>
    <AddedNews :news="added" @left="(id) => { groups = groups.filter((g) => g.id !== id); loadPeople() }" />
    <v-skeleton-loader v-if="groups === null" type="list-item-avatar-two-line@3" rounded="xl" />

    <v-card v-for="g in groups || []" :key="g.id" :to="'/groups/' + g.id" class="chunky gcard" elevation="0">
      <v-card-item>
        <template #prepend><v-avatar color="primary" size="48"><v-icon icon="mdi-waves" size="28" /></v-avatar></template>
        <v-card-title>{{ g.name }}</v-card-title>
        <v-card-subtitle>{{ g.members }} {{ g.members === 1 ? 'person' : 'people' }}</v-card-subtitle>
        <template #append>
          <v-chip :color="ROLE_COLOR[g.role]" variant="flat" size="small">{{ ROLE[g.role] }}</v-chip>
        </template>
      </v-card-item>
    </v-card>

    <v-btn color="secondary" size="x-large" prepend-icon="mdi-plus" block @click="dialog = true">Start a new group</v-btn>

    <v-card to="/messages" class="chunky gcard" elevation="0">
      <v-card-item>
        <template #prepend>
          <v-badge :model-value="unread > 0" :content="unread" color="error"><v-avatar color="accent" size="48"><v-icon icon="mdi-message-text" size="26" color="black" /></v-avatar></v-badge>
        </template>
        <v-card-title>Messages</v-card-title>
        <v-card-subtitle>{{ unread ? `${unread} new` : 'Private chats with your people' }}</v-card-subtitle>
        <template #append><v-icon icon="mdi-chevron-right" /></template>
      </v-card-item>
    </v-card>

    <v-card class="chunky pa-5" elevation="0">
      <div class="fun-title text-h6 mb-1"><v-icon icon="mdi-link-variant" /> Got a link from someone?</div>
      <p class="text-medium-emphasis text-body-2">Paste it here. (Scanning their QR code with your phone camera works too.)</p>
      <form class="d-flex ga-2 align-start" @submit.prevent="openLink">
        <v-text-field id="paste-link" v-model="link" label="Group or invite link" placeholder="https://…" hide-details class="flex-grow-1" />
        <v-btn type="submit" color="primary" size="large" height="48">Open</v-btn>
      </form>
    </v-card>

    <MyPeople v-if="people" :people="people" @changed="loadPeople" />

    <InviteFriends />
  </v-container>

  <v-dialog v-model="dialog" max-width="520" scrollable>
    <v-card class="pa-2">
      <v-card-title class="fun-title">New group</v-card-title>
      <v-card-text>
        <p class="text-medium-emphasis mb-4">You'll be the owner. You can add more people later, or share a link.</p>
        <form id="new-group" @submit.prevent="create">
          <v-text-field id="group-name" v-model="name" label="Group name" :placeholder="kind === 'challenge' ? '75 Hard Gang' : 'The Sharma Sippers'" autofocus required maxlength="80" />
          <p class="text-body-2 font-weight-bold mb-2">What kind of group?</p>
          <div class="kinds mb-3">
            <button type="button" class="kindb" :class="{ on: kind === 'water' }" @click="kind = 'water'"><span>💧</span><b>Water squad</b><small>Race to the crown</small></button>
            <button type="button" class="kindb" :class="{ on: kind === 'challenge' }" @click="kind = 'challenge'"><span>🏆</span><b>Goal challenge</b><small>75 Hard &amp; more, with a live board</small></button>
          </div>
          <ChallengePicker v-if="kind === 'challenge'" v-model="challenge" />
          <template v-if="people?.length">
            <p class="text-body-2 font-weight-bold mt-2 mb-2">Who's coming?</p>
            <PeoplePicker v-model="bring" :people="people" />
          </template>
        </form>
      </v-card-text>
      <v-card-actions>
        <v-spacer />
        <v-btn variant="text" @click="dialog = false">Not now</v-btn>
        <v-btn type="submit" form="new-group" color="secondary" variant="flat" :loading="creating" :disabled="!name.trim() || (kind === 'challenge' && !challenge?.program)">Create</v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.narrow { max-width: 640px; }
.d-grid { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); }
.gcard { transition: transform .15s; }
.gcard:hover { transform: translateY(-3px); }
.kinds { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.kindb { display: flex; flex-direction: column; align-items: flex-start; gap: 2px; padding: 12px; border-radius: 16px; border: 2px solid rgba(var(--v-theme-primary), .25); background: rgb(var(--v-theme-surface)); color: inherit; text-align: left; }
.kindb span { font-size: 26px; }
.kindb small { opacity: .7; line-height: 1.2; }
.kindb.on { border-color: rgb(var(--v-theme-secondary)); background: rgba(var(--v-theme-secondary), .1); }
</style>
