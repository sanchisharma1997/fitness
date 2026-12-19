<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { APP_NAME } from '../brand'
import { api, session } from '../api'

const users = ref(null)
const q = ref('')
const snack = reactive({ show: false, text: '', color: 'primary' })
const confirm = reactive({ show: false, user: null })

async function load() {
  try {
    users.value = await api('/admin/users')
  } catch (e) {
    toast(e.message, 'error')
  }
}
onMounted(load)
const shown = computed(() =>
  (users.value || []).filter((u) => !q.value || (u.name + u.email).toLowerCase().includes(q.value.toLowerCase()))
)
const lastSeen = (s) => (s ? new Date(s + 'Z').toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : 'never')
async function setRole(u, role) {
  try {
    await api(`/admin/users/${u.id}`, { method: 'PATCH', body: { role } })
    toast(role === 'admin' ? `${u.name} is now an admin` : `${u.name} is a regular user`)
  } catch (e) {
    toast(e.message, 'error')
  }
  load()
}
async function remove() {
  const u = confirm.user
  confirm.show = false
  try {
    await api(`/admin/users/${u.id}`, { method: 'DELETE' })
    toast(`${u.name} can no longer sign in`)
    load()
  } catch (e) {
    toast(e.message, 'error')
  }
}
function toast(text, color = 'primary') {
  Object.assign(snack, { show: true, text, color })
}
</script>

<template>
  <section class="band">
    <v-container class="narrow">
      <h1 class="fun-title">Pool control</h1>
      <p class="text-h6 font-weight-regular mb-0">Everyone who has joined {{ APP_NAME }}, across all groups.</p>
    </v-container>
  </section>

  <v-container class="lift narrow">
    <v-card class="chunky pa-4" elevation="0">
      <div class="d-flex align-center ga-3 mb-2">
        <v-chip color="primary" variant="flat" prepend-icon="mdi-account-group">{{ users?.length ?? '…' }} people</v-chip>
        <v-spacer />
        <v-text-field id="admin-search" v-model="q" label="Search" prepend-inner-icon="mdi-magnify" hide-details density="compact" style="max-width: 220px" />
      </div>
      <v-skeleton-loader v-if="!users" type="list-item-avatar-two-line@4" />
      <v-list v-else lines="three" class="bg-transparent">
        <v-list-item v-for="u in shown" :key="u.id" class="px-0">
          <template #prepend>
            <v-avatar :color="u.color" size="42">
              <v-img v-if="u.picture" :src="u.picture" referrerpolicy="no-referrer" />
              <span v-else class="fun-title text-white">{{ u.name[0].toUpperCase() }}</span>
            </v-avatar>
          </template>
          <v-list-item-title class="font-weight-bold">
            {{ u.name }}
            <v-chip v-if="u.role === 'admin'" size="x-small" color="accent" variant="flat" prepend-icon="mdi-crown">Admin</v-chip>
          </v-list-item-title>
          <v-list-item-subtitle>{{ u.email }} · last seen {{ lastSeen(u.last_seen) }}</v-list-item-subtitle>
          <v-chip v-if="u.blocked_photos" size="x-small" color="error" variant="tonal" prepend-icon="mdi-flag" class="mt-1">{{ u.blocked_photos }} unsafe photo{{ u.blocked_photos > 1 ? 's' : '' }} blocked</v-chip>
          <div class="d-flex flex-wrap ga-1 mt-1">
            <v-chip v-for="g in u.groups" :key="g" size="x-small" variant="tonal" prepend-icon="mdi-waves">{{ g }}</v-chip>
            <span v-if="!u.groups.length" class="text-caption text-medium-emphasis">Not in a group yet</span>
          </div>
          <template #append>
            <v-icon v-if="u.locked" icon="mdi-shield-crown" color="accent" title="Main admin" />
            <v-menu v-else-if="u.id !== session.user?.id">
              <template #activator="{ props }"><v-btn v-bind="props" icon="mdi-dots-vertical" variant="text" :aria-label="`Options for ${u.name}`" /></template>
              <v-list density="compact">
                <v-list-item v-if="u.role !== 'admin'" prepend-icon="mdi-crown-outline" title="Make admin" @click="setRole(u, 'admin')" />
                <v-list-item v-else prepend-icon="mdi-account" title="Make regular user" @click="setRole(u, 'user')" />
                <v-list-item prepend-icon="mdi-account-cancel" title="Remove access" base-color="error" @click="Object.assign(confirm, { show: true, user: u })" />
              </v-list>
            </v-menu>
          </template>
        </v-list-item>
      </v-list>
    </v-card>
  </v-container>

  <v-dialog v-model="confirm.show" max-width="420">
    <v-card v-if="confirm.user" class="pa-2">
      <v-card-title class="fun-title">Remove {{ confirm.user.name }}?</v-card-title>
      <v-card-text>They won't be able to sign in, they leave all their groups, and their logged glasses are deleted. This can't be undone.</v-card-text>
      <v-card-actions><v-spacer /><v-btn variant="text" @click="confirm.show = false">Keep them</v-btn><v-btn color="error" variant="flat" @click="remove">Remove</v-btn></v-card-actions>
    </v-card>
  </v-dialog>
  <v-snackbar v-model="snack.show" :color="snack.color" timeout="2600" rounded="pill" location="top"><b>{{ snack.text }}</b></v-snackbar>
</template>

<style scoped>
.narrow { max-width: 720px; }
</style>
