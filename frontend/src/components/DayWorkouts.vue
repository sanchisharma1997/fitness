<script setup>
// One day's workouts: log one, repeat one with a tap, change, remove or share them, or plan a rest day.
import { computed, ref, watch } from 'vue'
import { addDays, api } from '../api'
import { chime } from '../fun'
import { details, effortOf, kinds, loadTraining, time, training } from '../training'
import WorkoutLogger from './WorkoutLogger.vue'

const props = defineProps({ day: String, today: String })
const emit = defineEmits(['changed'])
const d = ref(null)
const error = ref('')
const logging = ref(false)
const editing = ref(null)
const busy = ref(false)
const done = ref(null) // the little message after logging: { text, undo }
let request = 0

async function load() {
  const mine = ++request
  try {
    const [r] = await Promise.all([api('/me/train/day/' + props.day), loadTraining()])
    if (mine === request) d.value = r
  } catch (e) {
    if (mine === request) error.value = e.message
  }
}
watch(() => props.day, () => { d.value = null; error.value = ''; load() }, { immediate: true })

const future = computed(() => props.day > props.today)
const canRest = computed(() => props.day >= props.today && training.data && props.day <= addDays(props.today, training.data.plan_ahead))
const again = computed(() => (training.data?.recent || []).filter((r) => kinds.value[r.kind]).slice(0, 3))

async function act(work) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await work()
    await load()
    emit('changed')
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
function saved(r) {
  const best = r.records[0]
  done.value = { text: best ? `New record! ${best.name}: ${best.text}` : `${r.workout.name}, ${time(r.workout.minutes)}. Nice one!` }
  act(async () => {})
}
const repeat = (r) => act(async () => {
  const { workout } = await api('/me/workouts', { method: 'POST', body: { day: props.day, kind: r.kind, workout_minutes: r.minutes, effort: r.effort } })
  chime()
  done.value = { text: `${workout.name}, ${time(workout.minutes)} added`, undo: workout.id }
})
const remove = (id) => act(async () => {
  done.value = null
  await api('/me/workouts/' + id, { method: 'DELETE' })
})
const clearOther = () => act(async () => {
  const t = await api('/me/track/' + props.day)
  await api('/me/activity/' + props.day, { method: 'PUT', body: { steps: t.activity.steps, workout_minutes: 0, workout_type: null } })
})
const rest = (on) => act(() => api('/me/train/rest/' + props.day, { method: 'PUT', body: { on } }))

// ---------- sharing: only when they choose to, one workout at a time ----------
const sharing = ref(null)
const groups = ref([])
const full = ref(false)
const sentTo = ref([])
const shareText = computed(() => {
  const w = sharing.value
  if (!w) return ''
  const extra = full.value ? details(w) : ''
  return `${kinds.value[w.kind]?.emoji || '💪'} ${w.name}, ${time(w.minutes)}${extra ? ` · ${extra}` : ''}`.slice(0, 900)
})
async function share(w) {
  full.value = false
  sentTo.value = []
  try {
    groups.value = (await api('/me')).groups
    sharing.value = w
  } catch (e) {
    error.value = e.message
  }
}
async function send(g) {
  try {
    await api(`/groups/${g.id}/chat`, { method: 'POST', body: { text: shareText.value } })
    sentTo.value.push(g.id)
  } catch (e) {
    sharing.value = null
    error.value = e.message
  }
}
</script>

<template>
  <div>
    <v-alert v-if="error" type="error" variant="tonal" rounded="lg" class="mb-3" closable @click:close="error = ''">{{ error }}</v-alert>
    <template v-if="d">
      <p v-if="d.rest" class="rested"><span aria-hidden="true">🛌</span> <span><b>{{ future ? 'Rest day planned' : 'Rest day' }}</b><br>It counts as your movement goal.</span></p>

      <ul v-if="d.workouts.length || d.other" class="list">
        <li v-for="w in d.workouts" :key="w.id">
          <v-icon :icon="w.icon" size="26" color="secondary" />
          <div class="what">
            <b>{{ w.name }}</b>
            <div class="text-body-2">{{ time(w.minutes) }}<template v-if="w.effort"> · {{ effortOf(w.effort).e }} {{ effortOf(w.effort).t }}</template></div>
            <div v-if="details(w)" class="text-body-2 text-medium-emphasis">{{ details(w) }}</div>
            <div v-if="w.note" class="text-body-2 text-medium-emphasis">"{{ w.note }}"</div>
          </div>
          <v-menu>
            <template #activator="{ props: p }"><v-btn v-bind="p" icon="mdi-dots-vertical" variant="text" size="small" :aria-label="`Change or share ${w.name}`" /></template>
            <v-list density="compact">
              <v-list-item prepend-icon="mdi-pencil" title="Change" @click="editing = w; logging = true" />
              <v-list-item prepend-icon="mdi-share-variant" title="Share to a group" @click="share(w)" />
              <v-list-item prepend-icon="mdi-delete" title="Remove" @click="remove(w.id)" />
            </v-list>
          </v-menu>
        </li>
        <li v-if="d.other">
          <v-icon :icon="kinds[d.other.type]?.icon || 'mdi-timer-outline'" size="26" />
          <div class="what"><b>{{ kinds[d.other.type]?.name || 'Other workout time' }}</b><div class="text-body-2">{{ time(d.other.minutes) }}</div></div>
          <v-btn icon="mdi-close" variant="text" size="small" aria-label="Remove this time" @click="clearOther" />
        </li>
      </ul>
      <p v-else-if="!d.rest" class="text-medium-emphasis mb-3">{{ future ? 'Nothing planned. You can make this a rest day.' : d.paused ? 'Training is paused. Rest is the job right now.' : 'No workouts yet.' }}</p>

      <div class="d-flex flex-wrap ga-2">
        <v-btn v-if="!future" color="secondary" height="48" variant="flat" prepend-icon="mdi-plus" class="flex-grow-1" @click="editing = null; logging = true">Log a workout</v-btn>
        <v-btn v-if="canRest && !d.paused" height="48" variant="tonal" :prepend-icon="d.rest ? 'mdi-close' : 'mdi-bed'" :loading="busy" @click="rest(!d.rest)">{{ d.rest ? 'Not a rest day' : 'Rest day' }}</v-btn>
      </div>
      <div v-if="!future && !d.paused && again.length" class="mt-4">
        <p class="text-body-2 font-weight-bold mb-2">Same again? One tap adds it.</p>
        <div class="d-flex flex-wrap ga-2">
          <v-chip v-for="r in again" :key="r.kind" size="large" variant="outlined" :prepend-icon="kinds[r.kind].icon" :disabled="busy" @click="repeat(r)">{{ kinds[r.kind].name }} · {{ time(r.minutes) }}</v-chip>
        </div>
      </div>
    </template>

    <WorkoutLogger v-model="logging" :day="day" :workout="editing" @saved="saved" />

    <v-dialog :model-value="!!sharing" max-width="420" @update:model-value="sharing = null">
      <v-card v-if="sharing" class="pa-5">
        <h2 class="fun-title mb-2">Share this workout</h2>
        <p class="bubble">{{ shareText }}</p>
        <v-switch v-if="details(sharing)" v-model="full" label="Include the details" color="success" inset hide-details density="compact" />
        <p v-if="!groups.length" class="text-body-2 mb-0">You're not in a group yet.</p>
        <div class="d-grid mt-3">
          <v-btn v-for="g in groups" :key="g.id" :variant="sentTo.includes(g.id) ? 'text' : 'tonal'" color="secondary" block :disabled="sentTo.includes(g.id)" :prepend-icon="sentTo.includes(g.id) ? 'mdi-check' : 'mdi-send'" class="mb-2" @click="send(g)">{{ sentTo.includes(g.id) ? `Sent to ${g.name}` : g.name }}</v-btn>
        </div>
        <div class="d-flex"><v-spacer /><v-btn variant="text" @click="sharing = null">{{ sentTo.length ? 'Done' : 'Cancel' }}</v-btn></div>
      </v-card>
    </v-dialog>

    <v-snackbar :model-value="!!done" timeout="5000" color="success" rounded="pill" location="top" @update:model-value="(v) => !v && (done = null)">
      <b>{{ done?.text }}</b>
      <template v-if="done?.undo" #actions><v-btn variant="text" @click="remove(done.undo)">Undo</v-btn></template>
    </v-snackbar>
  </div>
</template>

<style scoped>
.list { list-style: none; padding: 0; margin: 0 0 16px; display: grid; gap: 8px; }
.list li { display: flex; align-items: center; gap: 12px; padding: 10px 6px 10px 14px; border-radius: 16px; background: rgb(var(--v-theme-surface-variant)); }
.what { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.rested { display: flex; align-items: center; gap: 12px; padding: 12px 14px; border-radius: 16px; background: rgba(var(--v-theme-success), .18); margin: 0 0 16px; }
.rested > span:first-child { font-size: 28px; }
.bubble { background: rgb(var(--v-theme-surface-variant)); border-radius: 16px; padding: 12px 14px; font-weight: 700; overflow-wrap: anywhere; }
</style>
