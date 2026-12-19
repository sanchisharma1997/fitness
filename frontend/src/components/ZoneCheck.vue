<script setup>
// Someone travelled (or their zone was never right): offer to move their day to the phone's time.
import { computed, ref } from 'vue'
import { api, session, setUser } from '../api'
import { keepZone, myZone, phoneZone, shouldAskZone, zoneCity } from '../clock'

const emit = defineEmits(['switched'])
const closed = ref(false)
const busy = ref(false)
const error = ref('')
const ask = computed(() => !closed.value && !!session.user && shouldAskZone())

async function change() {
  busy.value = true
  error.value = ''
  try {
    setUser(await api('/me', { method: 'PATCH', body: { timezone: phoneZone } }))
    emit('switched')
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
function keep() {
  keepZone()
  closed.value = true
}
</script>

<template>
  <div v-if="ask" class="zone" role="status">
    <v-icon icon="mdi-earth" />
    <span class="flex-grow-1">Your phone is on <b>{{ zoneCity(phoneZone) }}</b> time, but your days here run on <b>{{ zoneCity(myZone()) }}</b> time.<template v-if="error"> {{ error }}</template></span>
    <span class="d-flex ga-2">
      <v-btn size="small" color="secondary" variant="flat" :loading="busy" @click="change">Switch to {{ zoneCity(phoneZone) }}</v-btn>
      <v-btn size="small" variant="text" @click="keep">Keep</v-btn>
    </span>
  </div>
</template>

<style scoped>
.zone { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; padding: 10px 16px; background: rgb(var(--v-theme-surface-variant)); color: rgb(var(--v-theme-on-surface-variant)); }
.zone > span:first-of-type { flex: 1 1 220px; }
</style>
