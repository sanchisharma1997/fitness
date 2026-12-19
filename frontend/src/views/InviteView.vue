<script setup>
// Someone who already uses the app opened a friend's invite link. (New people connect when they sign in.)
import { onMounted, ref } from 'vue'
import { api } from '../api'
import PersonAvatar from '../components/PersonAvatar.vue'

const props = defineProps({ token: String })
const who = ref(null)
const error = ref('')
const busy = ref(false)

onMounted(async () => {
  try {
    who.value = await api('/invite/' + props.token)
  } catch (e) {
    error.value = e.message
  }
})
async function accept() {
  busy.value = true
  error.value = ''
  try {
    await api('/invite/' + props.token, { method: 'POST' })
    who.value.friend = true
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
      <h1 class="fun-title">{{ who ? 'Friend invite' : error ? 'Hmm…' : 'Opening the invite…' }}</h1>
    </v-container>
  </section>
  <v-container class="lift narrow">
    <v-card class="chunky pa-6 text-center" elevation="0">
      <v-alert v-if="error" type="warning" variant="tonal" rounded="lg" class="mb-4">{{ error }}</v-alert>
      <template v-if="who">
        <PersonAvatar :person="who" :size="84" class="mb-3" />
        <template v-if="who.is_me">
          <h2 class="fun-title">This is your own link</h2>
          <p>Send it to friends. When they open it, they become one of your people.</p>
        </template>
        <template v-else-if="who.friend">
          <h2 class="fun-title">You and {{ who.name }} are friends</h2>
          <p>You can message each other, and add each other to groups you run.</p>
        </template>
        <template v-else>
          <h2 class="fun-title">Be friends with {{ who.name }}?</h2>
          <p>You'll be able to message each other, and add each other to groups you run. Your health details stay private.</p>
          <v-btn color="secondary" size="x-large" class="mt-2" :loading="busy" prepend-icon="mdi-account-heart" @click="accept">Be friends</v-btn>
        </template>
      </template>
      <div v-if="error || who" class="mt-4"><v-btn :to="who?.friend ? '/groups' : '/'" variant="tonal">{{ who?.friend ? 'See my people' : 'Back to today' }}</v-btn></div>
    </v-card>
  </v-container>
</template>

<style scoped>
.narrow { max-width: 560px; }
</style>
