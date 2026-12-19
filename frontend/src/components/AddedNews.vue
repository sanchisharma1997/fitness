<script setup>
// "Asha added you to Family": shown until the person opens the group, says OK or leaves.
import { ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'

const props = defineProps({ news: { type: Array, default: () => [] } })
const emit = defineEmits(['left'])
const router = useRouter()
const list = ref([])
const error = ref('')
watch(() => props.news, (n) => (list.value = n || []), { immediate: true })

async function done(g, leave = false) {
  error.value = ''
  try {
    await api(leave ? `/groups/${g.id}/leave` : `/me/added/${g.id}/seen`, { method: leave ? 'DELETE' : 'POST' })
    list.value = list.value.filter((x) => x.id !== g.id)
    if (leave) emit('left', g.id)
    return true
  } catch (e) {
    error.value = e.message
  }
}
async function open(g) {
  if (await done(g)) router.push('/groups/' + g.id)
}
</script>

<template>
  <v-card v-for="g in list" :key="g.id" class="chunky pa-5" elevation="0" role="status">
    <h2 class="fun-title mb-1">👋 {{ g.by ? `${g.by} added you to ${g.name}` : `You were added to ${g.name}` }}</h2>
    <p class="text-body-2 mb-3">People there see your glasses, how many daily goals you met and your streak. Your health details stay private.</p>
    <v-alert v-if="error" type="error" variant="tonal" density="compact" rounded="lg" class="mb-3">{{ error }}</v-alert>
    <div class="d-flex flex-wrap ga-2">
      <v-btn color="secondary" @click="open(g)">See the group</v-btn>
      <v-btn variant="tonal" @click="done(g)">OK</v-btn>
      <v-btn variant="text" @click="done(g, true)">Leave</v-btn>
    </div>
  </v-card>
</template>
