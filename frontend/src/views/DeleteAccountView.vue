<script setup>
// Public page (Google Play links to it): anyone can delete their account and everything in it, from the app or a browser.
import { ref } from 'vue'
import { api, logout, session } from '../api'
import { APP_NAME } from '../brand'

const word = ref('')
const busy = ref(false)
const error = ref('')
const done = ref(false)

async function remove() {
  error.value = ''
  busy.value = true
  try {
    await api('/me', { method: 'DELETE', body: { confirm: word.value } })
    logout()
    done.value = true
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="band">
    <v-container class="narrow">
      <v-btn variant="text" prepend-icon="mdi-arrow-left" class="px-0 mb-1" :to="session.token ? '/me' : '/login'" color="white">Back</v-btn>
      <h1 class="fun-title">Delete my account</h1>
      <p class="mb-0">Remove your {{ APP_NAME }} account and everything you've logged.</p>
    </v-container>
  </section>

  <v-container class="lift narrow">
    <v-card class="chunky pa-6" elevation="0">
      <template v-if="done">
        <h2 class="fun-title mb-2">Your account is gone</h2>
        <p class="mb-4">Everything has been deleted. Thanks for being part of the squad. You're welcome back any time with a new invite.</p>
        <v-btn color="primary" to="/login">OK</v-btn>
      </template>

      <template v-else>
        <h2 class="fun-title mb-2">What gets deleted</h2>
        <ul class="list mb-4">
          <li>Your profile, settings and sign-in.</li>
          <li>Everything you logged: water, food, steps, workouts, sleep, vitamins, body details, goals, plans and badges, including what came from Health Connect or Apple Health.</li>
          <li>Your messages and photos in groups and private chats, the coach's replies to them, invites sent to your email address, your friends, and the devices that get your notifications.</li>
        </ul>
        <p class="mb-4">Groups you started pass to a captain or another member, so your squad keeps going. It happens straight away and can't be undone. A message the coach wrote to a whole group may still mention your first name.</p>

        <template v-if="session.token">
          <p class="font-weight-bold mb-2">Signed in as {{ session.user?.email }}. Type <code>delete</code> to confirm.</p>
          <form class="d-flex flex-wrap ga-2 align-start" @submit.prevent="remove">
            <v-text-field id="confirm-delete" v-model="word" label="Type delete" autocomplete="off" hide-details class="flex-grow-1" style="min-width: 200px" />
            <v-btn type="submit" color="error" height="48" :loading="busy" :disabled="word.trim().toLowerCase() !== 'delete'" prepend-icon="mdi-delete-forever">Delete everything</v-btn>
          </form>
          <v-alert v-if="error" type="error" variant="tonal" density="compact" rounded="lg" class="mt-3">{{ error }}</v-alert>
        </template>
        <template v-else>
          <p class="mb-4">Sign in with the Google account you use for {{ APP_NAME }} first, so we know it's you. You'll come straight back here.</p>
          <v-btn color="primary" :to="{ path: '/login', query: { next: '/delete-account' } }" prepend-icon="mdi-google">Sign in to delete</v-btn>
          <p class="text-body-2 text-medium-emphasis mt-4 mb-0">Can't sign in any more? Ask the app's admin, or write to the contact email on the Google sign-in screen, and we'll delete it for you.</p>
        </template>
      </template>
    </v-card>
  </v-container>
</template>

<style scoped>
.narrow { max-width: 720px; }
.list { padding-left: 22px; }
.list li { margin-bottom: 6px; }
</style>
