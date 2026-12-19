<script setup>
// On the Train page: one day I'm getting ready for. Only I can see it.
import { ref } from 'vue'
import { api } from '../api'
import { chime } from '../fun'
import MatchFace from './MatchFace.vue'
import MatchForm from './MatchForm.vue'

const data = ref(null)
const error = ref('')
const busy = ref(false)
const form = ref(false)
api('/me/matches').then((r) => (data.value = r)).catch((e) => (error.value = e.message))

async function change(method, body) {
  busy.value = true
  error.value = ''
  try {
    data.value = await api('/me/big-day', { method, body })
    if (body) chime()
    form.value = false
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <v-card class="chunky pa-5" elevation="0">
    <template v-if="data?.big_day">
      <MatchFace :m="data.big_day" sub="🔒 My big day" :paused="data.paused" />
      <div class="d-flex flex-wrap ga-2 mt-3">
        <v-btn variant="tonal" size="small" prepend-icon="mdi-pencil" @click="form = true">Change</v-btn>
        <v-btn variant="text" size="small" :loading="busy" @click="change('DELETE')">Remove</v-btn>
      </div>
    </template>
    <template v-else>
      <h2 class="fun-title">My big day</h2>
      <p class="text-body-2 mb-3">Got a race, a trial or a day of your own to train for? Set it and count down. The coach plans around it, and only you can see it.</p>
      <v-btn color="secondary" variant="tonal" prepend-icon="mdi-calendar-star" :disabled="!data" @click="form = true">Set my big day</v-btn>
    </template>
    <v-alert v-if="error && !form" type="error" variant="tonal" density="compact" rounded="lg" class="mt-3">{{ error }}</v-alert>
    <MatchForm v-if="data" v-model="form" :options="data" :value="data.big_day" own :busy="busy" :error="error" @save="(b) => change('PUT', b)" />
  </v-card>
</template>
