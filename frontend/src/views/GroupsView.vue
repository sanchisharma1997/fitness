<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'

const router = useRouter()
const groups = ref(null)
const dialog = ref(false)
const name = ref('')
const link = ref('')
const error = ref('')

onMounted(async () => {
  try {
    groups.value = (await api('/me')).groups
  } catch (e) {
    error.value = e.message
    groups.value = []
  }
})
async function create() {
  try {
    const { id } = await api('/groups', { method: 'POST', body: { name: name.value } })
    router.push('/groups/' + id)
  } catch (e) {
    error.value = e.message
  }
}
function openLink() {
  const token = link.value.trim().replace(/.*\/join\//, '').replace(/[/?#].*$/, '')
  if (token) router.push('/join/' + token)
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

    <v-card class="chunky pa-5" elevation="0">
      <div class="fun-title text-h6 mb-1"><v-icon icon="mdi-link-variant" /> Got a link from someone?</div>
      <p class="text-medium-emphasis text-body-2">Paste it here. (Scanning their QR code with your phone camera works too.)</p>
      <form class="d-flex ga-2 align-start" @submit.prevent="openLink">
        <v-text-field id="paste-link" v-model="link" label="Group link" placeholder="https://…/join/…" hide-details class="flex-grow-1" />
        <v-btn type="submit" color="primary" size="large" height="48">Join</v-btn>
      </form>
    </v-card>
  </v-container>

  <v-dialog v-model="dialog" max-width="440">
    <v-card class="pa-2">
      <v-card-title class="fun-title">New group</v-card-title>
      <v-card-text>
        <p class="text-medium-emphasis mb-4">You'll be the owner. Next you can share a link or QR code, or invite people by email.</p>
        <form id="new-group" @submit.prevent="create">
          <v-text-field id="group-name" v-model="name" label="Group name" placeholder="The Sharma Sippers" autofocus required maxlength="80" />
        </form>
      </v-card-text>
      <v-card-actions>
        <v-spacer />
        <v-btn variant="text" @click="dialog = false">Not now</v-btn>
        <v-btn type="submit" form="new-group" color="secondary" variant="flat">Create</v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.narrow { max-width: 640px; }
.d-grid { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); }
.gcard { transition: transform .15s; }
.gcard:hover { transform: translateY(-3px); }
</style>
