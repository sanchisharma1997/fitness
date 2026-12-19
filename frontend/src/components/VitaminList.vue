<script setup>
// The person's own list of vitamins and tablets. We never suggest any, or how much to take.
import { ref, watch } from 'vue'
import { api } from '../api'

const open = defineModel({ type: Boolean })
const emit = defineEmits(['changed'])
const list = ref([])
const form = ref(null)
const error = ref('')
const busy = ref(false)
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const blank = () => ({ id: null, name: '', detail: '', weekdays: [0, 1, 2, 3, 4, 5, 6] })

async function load() {
  list.value = await api('/me/supplements')
  if (!list.value.length) form.value = blank()
}
watch(open, (v) => {
  if (!v) return
  form.value = null
  error.value = ''
  load().catch((e) => (error.value = e.message))
})
async function run(work) {
  busy.value = true
  error.value = ''
  try {
    await work()
    form.value = null
    await load()
    emit('changed')
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
const save = () => run(() => {
  const { id, ...body } = form.value
  return api('/me/supplements' + (id ? '/' + id : ''), { method: id ? 'PUT' : 'POST', body })
})
const remove = (s) => run(() => api('/me/supplements/' + s.id, { method: 'DELETE' }))
function toggle(d) {
  const w = form.value.weekdays
  form.value.weekdays = w.includes(d) ? w.filter((x) => x !== d) : [...w, d].sort()
}
const days = (w) => (w.length === 7 ? 'Every day' : w.map((d) => DAYS[d]).join(', '))
</script>

<template>
  <v-dialog v-model="open" max-width="460" scrollable>
    <v-card class="pa-5">
      <v-card-text class="pa-0">
        <h2 class="fun-title mb-1">💊 My vitamins</h2>
        <p class="text-body-2 text-medium-emphasis mb-3">Add what you already take, so you can tick it off. For what or how much to take, ask your doctor or pharmacist.</p>
        <v-alert v-if="error" type="error" variant="tonal" density="compact" rounded="lg" class="mb-3">{{ error }}</v-alert>

        <div v-for="s in list" :key="s.id" class="d-flex align-center item">
          <div class="flex-grow-1" style="min-width: 0">
            <b>{{ s.name }}</b>
            <div class="text-caption">{{ days(s.weekdays) }}{{ s.detail ? ' · ' + s.detail : '' }}</div>
          </div>
          <v-btn icon="mdi-pencil" size="small" variant="text" :aria-label="`Edit ${s.name}`" @click="form = { ...s }" />
          <v-btn icon="mdi-delete-outline" size="small" variant="text" :disabled="busy" :aria-label="`Remove ${s.name}`" @click="remove(s)" />
        </div>

        <form v-if="form" class="mt-4" @submit.prevent="save">
          <v-text-field v-model="form.name" label="Name" placeholder="Vitamin D" maxlength="60" autofocus />
          <v-text-field v-model="form.detail" label="Note (optional)" placeholder="after breakfast" maxlength="60" hide-details />
          <p class="font-weight-bold mt-4 mb-2">Which days?</p>
          <div class="days">
            <button v-for="(d, i) in DAYS" :key="d" type="button" :class="{ on: form.weekdays.includes(i) }" :aria-pressed="form.weekdays.includes(i)" @click="toggle(i)">{{ d }}</button>
          </div>
          <div class="d-flex mt-4">
            <v-btn v-if="list.length" variant="text" @click="form = null">Cancel</v-btn><v-spacer />
            <v-btn type="submit" color="secondary" :loading="busy" :disabled="!form.name.trim() || !form.weekdays.length">{{ form.id ? 'Save' : 'Add' }}</v-btn>
          </div>
        </form>
        <v-btn v-else block variant="tonal" color="primary" prepend-icon="mdi-plus" class="mt-3" @click="form = blank()">Add another</v-btn>
      </v-card-text>
      <v-btn variant="text" class="mt-2" @click="open = false">Close</v-btn>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.item { padding: 8px 0; border-bottom: 1px dashed rgba(var(--v-theme-primary), .25); }
.days { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 5px; }
.days button { min-height: 44px; border-radius: 12px; border: 2px solid rgba(var(--v-theme-primary), .3); background: transparent; color: inherit; font: 700 13px Nunito, sans-serif; cursor: pointer; }
.days .on { background: rgb(var(--v-theme-primary)); border-color: transparent; color: #06202e; }
</style>
