<script setup>
// On Today: the matches my groups have coming up and my own big day, soonest first. Hidden when there's nothing.
import { computed, ref } from 'vue'
import { api } from '../api'
import { chime } from '../fun'
import MatchFace from './MatchFace.vue'

const data = ref(null)
const error = ref('')
const busy = ref(false)
const load = () => api('/me/matches').then((r) => (data.value = r)).catch(() => {}) // not critical: the page works without it
load()

// Ones I'm not playing stay on the group page, where I can still change my mind.
const list = computed(() => {
  if (!data.value) return []
  const own = data.value.big_day ? [{ ...data.value.big_day, id: 'own', own: true }] : []
  return [...own, ...data.value.matches.filter((m) => m.my_answer !== 'out')].sort((a, b) => a.day.localeCompare(b.day)).slice(0, 3)
})
const first = computed(() => list.value[0])
const where = (m) => (m.own ? '/train' : `/groups/${m.group_id}`)
async function answer(m, a) {
  busy.value = true
  error.value = ''
  try {
    await api(`/groups/${m.group_id}/matches/${m.id}/answer`, { method: 'PUT', body: { answer: a } })
    if (a === 'in') chime()
    await load()
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <v-card v-if="list.length || error" class="chunky pa-5" elevation="0">
    <v-alert v-if="error" type="error" variant="tonal" density="compact" rounded="lg" class="mb-3">{{ error }}</v-alert>
    <template v-if="first">
      <MatchFace :m="first" :sub="first.own ? 'My big day' : first.group" :ask="!first.own" :paused="data.paused" :busy="busy" @answer="(a) => answer(first, a)" />
      <v-btn :to="where(first)" variant="text" size="small" append-icon="mdi-arrow-right" class="mt-2 ml-n2">{{ first.own ? 'My training' : "See who's in" }}</v-btn>
    </template>
    <RouterLink v-for="m in list.slice(1)" :key="m.id" :to="where(m)" class="later">
      <span class="emoji" aria-hidden="true">{{ m.emoji }}</span>
      <span style="min-width: 0"><b>{{ m.title }}</b><br><small>{{ m.own ? 'My big day' : m.group }}<template v-if="!m.own && !m.my_answer"> · Are you in?</template></small></span>
      <b class="when">{{ m.days_left > 1 ? `${m.days_left} days` : m.days_left ? 'Tomorrow' : 'Today' }}</b>
    </RouterLink>
  </v-card>
</template>

<style scoped>
.later { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 12px; align-items: center; padding: 10px 0; min-height: 48px; border-top: 1px solid rgba(var(--v-theme-on-surface), .12); color: inherit; text-decoration: none; overflow-wrap: anywhere; line-height: 1.3; }
.later:last-child { padding-bottom: 0; }
.later:focus-visible { outline: 3px solid #ffb703; outline-offset: 2px; }
.emoji { font-size: 24px; }
.when { white-space: nowrap; }
</style>
