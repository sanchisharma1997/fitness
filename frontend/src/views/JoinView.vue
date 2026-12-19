<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import WaterGlass from '../components/WaterGlass.vue'

const props = defineProps({ token: String })
const router = useRouter()
const info = ref(null)
const error = ref('')
const busy = ref(false)

onMounted(async () => {
  try {
    info.value = await api('/join/' + props.token)
    if (info.value.already_member) router.replace('/groups/' + info.value.group.id)
  } catch (e) {
    error.value = e.message
  }
})
async function join() {
  busy.value = true
  try {
    const { id } = await api('/join/' + props.token, { method: 'POST' })
    router.replace('/groups/' + id)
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
      <h1 class="fun-title">{{ info ? `You're invited!` : error ? 'Hmm…' : 'Finding the group…' }}</h1>
    </v-container>
  </section>
  <v-container class="lift narrow">
    <v-card class="chunky pa-6 text-center" elevation="0">
      <v-alert v-if="error" type="warning" variant="tonal" rounded="lg" class="mb-4">{{ error }}</v-alert>
      <template v-if="info">
        <WaterGlass :value="6" :target="10" :size="90" class="mx-auto mb-3" />
        <h2 class="fun-title">{{ info.group.name }}</h2>
        <p class="text-medium-emphasis">
          {{ info.group.owner ? info.group.owner + "'s group" : 'A group' }} ·
          {{ info.group.members }} {{ info.group.members === 1 ? 'person' : 'people' }} wiggling
        </p>
        <p>Your glasses will show up here and in any other groups you're in. Your health details stay private.</p>
        <v-btn color="secondary" size="x-large" :loading="busy" prepend-icon="mdi-swim" @click="join">Jump in</v-btn>
      </template>
      <v-btn v-else-if="error" to="/" variant="tonal" class="mt-2">Back to today</v-btn>
    </v-card>
  </v-container>
</template>

<style scoped>
.narrow { max-width: 560px; }
</style>
