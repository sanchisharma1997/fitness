<script setup>
// Choose which goals count, and change the targets.
import { ref, watch } from 'vue'
import { api } from '../api'

const open = defineModel({ type: Boolean })
const emit = defineEmits(['changed'])
const h = ref(null)
const error = ref('')
const busy = ref(false)
const GOALS = [
  { k: 'protein', t: '💪 Protein' }, { k: 'fiber', t: '🥦 Fibre' }, { k: 'move', t: '👟 Movement' },
  { k: 'sleep', t: '😴 Sleep' }, { k: 'vitamins', t: '💊 Vitamins' },
]
watch(open, async (v) => {
  if (!v) return
  error.value = ''
  try {
    h.value = await api('/me/habits')
  } catch (e) {
    error.value = e.message
  }
})
const toggle = (k, on) => (h.value.hidden = on ? h.value.hidden.filter((x) => x !== k) : [...h.value.hidden, k])
const num = (v) => (v === '' || v === null || v === undefined ? null : Math.round(Number(v)))
async function save() {
  busy.value = true
  error.value = ''
  try {
    const { hidden, sleep_goal_min, alcohol_on, protein_goal_g, fiber_goal_g } = h.value
    await api('/me/habits', {
      method: 'PUT',
      body: { hidden, sleep_goal_min, alcohol_on, protein_goal_g: num(protein_goal_g), fiber_goal_g: num(fiber_goal_g) },
    })
    open.value = false
    emit('changed')
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
const hm = (m) => `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ''}`
</script>

<template>
  <v-dialog v-model="open" max-width="460" scrollable>
    <v-card class="pa-5">
      <v-card-text class="pa-0">
        <h2 class="fun-title mb-1">What I track</h2>
        <p class="text-body-2 text-medium-emphasis mb-2">Switch off anything that isn't for you. Water is always in.</p>
        <template v-if="h">
          <v-switch v-for="g in GOALS" :key="g.k" :label="g.t" :model-value="!h.hidden.includes(g.k)" color="success" inset hide-details density="compact" @update:model-value="(on) => toggle(g.k, on)" />

          <p class="font-weight-bold mt-5 mb-3">My targets <span class="text-medium-emphasis font-weight-regular">(leave empty to use our guide)</span></p>
          <div class="d-flex ga-2">
            <v-text-field v-model="h.protein_goal_g" type="number" inputmode="numeric" label="Protein" suffix="g" :placeholder="String(h.suggested.protein || '')" persistent-placeholder hide-details />
            <v-text-field v-model="h.fiber_goal_g" type="number" inputmode="numeric" label="Fibre" suffix="g" :placeholder="String(h.suggested.fiber)" persistent-placeholder hide-details />
          </div>
          <p v-if="!h.suggested.protein" class="text-caption mt-1 mb-0">Add your height, weight and age in <RouterLink to="/health/setup">My body &amp; habits</RouterLink> and we'll suggest a protein goal.</p>
          <p class="mt-4 mb-0">Sleep: <b>{{ hm(h.sleep_goal_min || h.suggested.sleep) }}</b></p>
          <v-slider :model-value="h.sleep_goal_min || h.suggested.sleep" :min="360" :max="660" :step="15" color="primary" hide-details aria-label="Sleep goal" @update:model-value="(v) => (h.sleep_goal_min = v)" />

          <template v-if="h.can_track_alcohol">
            <v-divider class="my-4" />
            <v-switch v-model="h.alcohol_on" label="🍷 Keep a private note of alcohol" color="success" inset hide-details density="compact" />
            <p class="text-caption text-medium-emphasis mb-0">Only you see it. It never counts towards goals, streaks or badges.</p>
          </template>
          <p v-else-if="!h.knows_age" class="text-caption text-medium-emphasis mt-4 mb-0">Adults can also keep a private note of alcohol. Add your age in <RouterLink to="/health/setup">My body &amp; habits</RouterLink> to switch it on.</p>
        </template>
      </v-card-text>
      <v-alert v-if="error" type="error" variant="tonal" density="compact" rounded="lg" class="mt-3">{{ error }}</v-alert>
      <div class="d-flex mt-4"><v-btn variant="text" @click="open = false">Cancel</v-btn><v-spacer /><v-btn color="secondary" variant="flat" :loading="busy" :disabled="!h" @click="save">Save</v-btn></div>
    </v-card>
  </v-dialog>
</template>
