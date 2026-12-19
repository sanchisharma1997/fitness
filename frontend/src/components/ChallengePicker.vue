<script setup>
// Pick which goal a group will do together. Emits the choice; the parent saves it.
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'

const emit = defineEmits(['update:modelValue'])
const props = defineProps({ modelValue: Object })
const CHALLENGES = ['75hard', 'fit', 'strength', 'lose', 'custom']
const programs = ref([])
const coachOn = ref(false)
const goalText = ref('')
const making = ref(false)
const error = ref('')

onMounted(async () => {
  const r = await api('/me/goals')
  programs.value = r.programs.filter((p) => CHALLENGES.includes(p.key)).sort((a, b) => CHALLENGES.indexOf(a.key) - CHALLENGES.indexOf(b.key))
  coachOn.value = r.coach_on
})
const value = computed(() => props.modelValue || { program: '', title: '', tasks: [] })
function set(patch) {
  emit('update:modelValue', { ...value.value, ...patch })
}
function pick(p) {
  set({ program: p.key, tasks: p.key === 'custom' ? value.value.tasks : [] })
}
async function makeList() {
  making.value = true
  error.value = ''
  try {
    const r = await api('/me/goals/suggest', { method: 'POST', body: { goal: goalText.value } })
    set({ title: r.title, tasks: r.tasks })
  } catch (e) {
    error.value = e.message
  } finally {
    making.value = false
  }
}
function editTask(i, label) {
  const tasks = value.value.tasks.map((t, j) => (j === i ? { ...t, label } : t))
  set({ tasks })
}
</script>

<template>
  <div>
    <div class="grid">
      <button v-for="p in programs" :key="p.key" type="button" class="pick" :class="{ on: value.program === p.key }" @click="pick(p)">
        <span class="e">{{ p.emoji }}</span>
        <b>{{ p.key === 'custom' ? 'Our own challenge' : p.title }}</b>
      </button>
    </div>
    <p v-if="value.program && value.program !== 'custom'" class="text-caption text-medium-emphasis mt-2 mb-0">{{ programs.find((p) => p.key === value.program)?.blurb }}</p>

    <template v-if="value.program === 'custom'">
      <v-text-field :model-value="value.title" label="Challenge name" placeholder="No sugar November" maxlength="80" class="mt-3" @update:model-value="(v) => set({ title: v })" />
      <template v-if="coachOn">
        <v-textarea v-model="goalText" label="Describe it and get a checklist" placeholder="e.g. 10,000 steps and no junk food for 30 days" rows="2" auto-grow maxlength="300" hide-details />
        <v-btn block variant="tonal" color="primary" prepend-icon="mdi-auto-fix" class="my-2" :loading="making" :disabled="goalText.trim().length < 3" @click="makeList">Make the checklist</v-btn>
        <v-alert v-if="error" type="error" variant="tonal" density="compact" rounded="lg" class="mb-2">{{ error }}</v-alert>
      </template>
      <p class="text-body-2 font-weight-bold mb-1">Every day, everyone will…</p>
      <div v-for="(t, i) in value.tasks" :key="i" class="d-flex ga-1 align-center mb-1">
        <v-text-field :model-value="t.label" density="compact" hide-details maxlength="120" @update:model-value="(v) => editTask(i, v)" />
        <v-btn icon="mdi-close" size="small" variant="text" :aria-label="`Remove ${t.label}`" @click="set({ tasks: value.tasks.filter((_, j) => j !== i) })" />
      </div>
      <v-btn v-if="value.tasks.length < 12" variant="text" size="small" prepend-icon="mdi-plus" @click="set({ tasks: [...value.tasks, { label: '', hint: '' }] })">Add a task</v-btn>
    </template>
  </div>
</template>

<style scoped>
.grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.pick { display: flex; align-items: center; gap: 8px; padding: 10px 12px; border-radius: 14px; border: 2px solid rgba(var(--v-theme-primary), .25); background: rgb(var(--v-theme-surface)); text-align: left; color: inherit; font-size: 14px; }
.pick.on { border-color: rgb(var(--v-theme-secondary)); background: rgba(var(--v-theme-secondary), .1); }
.pick .e { font-size: 22px; }
</style>
