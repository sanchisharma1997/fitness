<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'

const router = useRouter()
const data = ref(null)
const error = ref('')
const picking = ref(false)

onMounted(async () => {
  try {
    data.value = await api('/dm')
  } catch (e) {
    error.value = e.message
  }
})
async function open(person) {
  const { id } = await api('/dm', { method: 'POST', body: { user_id: person.id } })
  router.push('/messages/' + id)
}
function when(iso) {
  const d = new Date(iso)
  return new Date().toDateString() === d.toDateString()
    ? d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })
    : d.toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
}
</script>

<template>
  <section class="band">
    <v-container class="narrow">
      <v-btn variant="text" prepend-icon="mdi-arrow-left" class="px-0 mb-1" to="/groups" color="white">Groups</v-btn>
      <h1 class="fun-title">Messages</h1>
      <p class="mb-0">Private chats with your friends and people in your groups. Just you two, no coach.</p>
    </v-container>
  </section>

  <v-container v-if="data" class="lift narrow d-grid">
    <v-alert v-if="error" type="error" variant="tonal" rounded="lg">{{ error }}</v-alert>
    <v-btn color="secondary" size="large" prepend-icon="mdi-message-plus" :disabled="!data.people.length" @click="picking = true">New message</v-btn>

    <v-card v-if="data.chats.length" class="chunky" elevation="0">
      <v-list class="bg-transparent py-0">
        <v-list-item v-for="c in data.chats" :key="c.id" :to="'/messages/' + c.id" class="py-3">
          <template #prepend>
            <v-badge :model-value="c.unread > 0" :content="c.unread" color="error" offset-x="4" offset-y="4">
              <v-avatar :color="c.person.color" size="44">
                <v-img v-if="c.person.picture" :src="c.person.picture" referrerpolicy="no-referrer" />
                <span v-else class="text-white font-weight-bold">{{ c.person.name[0].toUpperCase() }}</span>
              </v-avatar>
            </v-badge>
          </template>
          <v-list-item-title class="font-weight-bold">{{ c.person.name }}</v-list-item-title>
          <v-list-item-subtitle :class="{ 'font-weight-bold text-high-emphasis': c.unread }">{{ c.last.mine ? 'You: ' : '' }}{{ c.last.text }}</v-list-item-subtitle>
          <template #append><span class="text-caption">{{ when(c.last.at) }}</span></template>
        </v-list-item>
      </v-list>
    </v-card>
    <div v-else class="text-center pa-6">
      <div class="text-h2 mb-2">💬</div>
      <div class="fun-title text-h6">No chats yet</div>
      <p class="text-body-2 text-medium-emphasis">{{ data.people.length ? 'Say hi to one of your people!' : 'Invite a friend or join a group first, then you can message them.' }}</p>
    </div>
  </v-container>

  <v-dialog v-model="picking" max-width="420" scrollable>
    <v-card class="pa-3">
      <v-card-title class="fun-title">Message someone</v-card-title>
      <v-list class="bg-transparent">
        <v-list-item v-for="p in data?.people || []" :key="p.id" :title="p.name" @click="open(p)">
          <template #prepend>
            <v-avatar :color="p.color" size="36">
              <v-img v-if="p.picture" :src="p.picture" referrerpolicy="no-referrer" />
              <span v-else class="text-white font-weight-bold">{{ p.name[0].toUpperCase() }}</span>
            </v-avatar>
          </template>
        </v-list-item>
      </v-list>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.narrow { max-width: 640px; }
.d-grid { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); }
</style>
