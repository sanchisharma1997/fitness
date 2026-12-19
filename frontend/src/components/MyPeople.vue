<script setup>
// Friends, and everyone I share a group with. These are the people I can add to a group directly.
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import PersonAvatar from './PersonAvatar.vue'

const props = defineProps({ people: { type: Array, required: true } })
const emit = defineEmits(['changed'])
const router = useRouter()
const all = ref(false)
const error = ref('')
const going = ref(null)
const shown = computed(() => (all.value ? props.people : props.people.slice(0, 5)))
const where = (p) => [p.friend && 'Friend', p.groups.length && `In ${p.groups.map((g) => g.name).join(', ')}`].filter(Boolean).join(' · ')

async function attempt(run) {
  error.value = ''
  try {
    await run()
  } catch (e) {
    error.value = e.message
  }
}
const message = (p) => attempt(async () => router.push('/messages/' + (await api('/dm', { method: 'POST', body: { user_id: p.id } })).id))
const remove = () => attempt(async () => {
  const p = going.value
  going.value = null
  await api('/me/people/' + p.id, { method: 'DELETE' })
  emit('changed')
})
</script>

<template>
  <v-card class="chunky pa-5" elevation="0">
    <h2 class="fun-title mb-1">My people</h2>
    <p class="text-medium-emphasis text-body-2 mb-2">{{ people.length ? 'Your friends, and everyone in your groups. You can add them to a group without sending a link.' : 'Nobody here yet. When a friend signs in with your invite link, they show up here and you can add them to any group you run.' }}</p>
    <v-alert v-if="error" type="error" variant="tonal" density="compact" rounded="lg" class="mb-2">{{ error }}</v-alert>
    <v-list v-if="people.length" class="bg-transparent py-0" lines="two">
      <v-list-item v-for="p in shown" :key="p.id" class="px-0" :title="p.name" :subtitle="where(p)">
        <template #prepend><PersonAvatar :person="p" class="mr-4" /></template>
        <template #append>
          <v-btn icon="mdi-message-text-outline" variant="text" size="small" color="primary" :aria-label="`Message ${p.name}`" @click="message(p)" />
          <v-btn v-if="p.friend" icon="mdi-account-remove-outline" variant="text" size="small" :aria-label="`Remove ${p.name} from my friends`" @click="going = p" />
        </template>
      </v-list-item>
    </v-list>
    <v-btn v-if="people.length > 5" variant="text" size="small" @click="all = !all">{{ all ? 'Show fewer' : `Show all ${people.length}` }}</v-btn>

    <v-dialog :model-value="!!going" max-width="400" @update:model-value="going = null">
      <v-card v-if="going" class="pa-5">
        <h2 class="fun-title mb-2">Remove {{ going.name }}?</h2>
        <p>You'll stop being friends. {{ going.groups.length ? "You both stay in the groups you share, so they'll still be listed here." : "They won't be told." }}</p>
        <div class="d-flex mt-3"><v-btn variant="text" @click="going = null">Cancel</v-btn><v-spacer /><v-btn color="secondary" @click="remove">Remove</v-btn></div>
      </v-card>
    </v-dialog>
  </v-card>
</template>
